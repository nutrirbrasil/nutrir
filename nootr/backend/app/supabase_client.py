"""
Cliente Supabase para o backend do Nootr.

Estratégia de segurança: o backend NÃO usa a service key, com uma única
exceção, a tabela de assinaturas (`service_select`/`service_upsert`, só para
services/billing.py), que a pessoa não pode gravar. Cada request do
frontend traz o `access_token` do usuário (Bearer). O backend repassa esse
token ao GoTrue (para identificar o usuário) e ao PostgREST (para ler/gravar
dados). Assim, todas as operações rodam sob o RLS do Postgres com
`auth.uid() = user_id`, o backend nunca consegue acessar dados de outro
usuário mesmo que houvesse um bug. A `anon key` (pública) entra só como
`apikey`, exigida pelo PostgREST/GoTrue.
"""
import logging
from typing import Any

import httpx

from backend.app.config import get_settings

logger = logging.getLogger(__name__)

# Uma conexão só, mantida aberta entre as chamadas. Cada tela faz várias idas ao
# Supabase, e abrir uma conexão nova (TLS) em cada uma custava ~4x mais tempo.
_http = httpx.Client(
    limits=httpx.Limits(max_keepalive_connections=20, max_connections=100, keepalive_expiry=60.0),
)


class SupabaseError(RuntimeError):
    """Erro vindo do PostgREST/GoTrue (status != 2xx)."""

    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"Supabase {status_code}: {detail}")


def _base_url() -> str:
    settings = get_settings()
    if not settings.supabase_url or not settings.supabase_anon_key:
        logger.error("Supabase não configurado: defina SUPABASE_URL e SUPABASE_ANON_KEY em nootr/.env")
        raise SupabaseError(500, "Serviço indisponível no momento. Tente de novo em instantes.")
    return settings.supabase_url.rstrip("/")


def _headers(user_token: str, extra: dict[str, str] | None = None) -> dict[str, str]:
    settings = get_settings()
    headers = {
        "apikey": settings.supabase_anon_key,
        "Authorization": f"Bearer {user_token}",
        "Content-Type": "application/json",
    }
    if extra:
        headers.update(extra)
    return headers


def get_user(access_token: str) -> dict[str, Any]:
    """Valida o token junto ao GoTrue e devolve o usuário (inclui `id`)."""
    url = f"{_base_url()}/auth/v1/user"
    resp = _http.get(url, headers=_headers(access_token), timeout=10.0)
    if resp.status_code != 200:
        raise SupabaseError(401, "Token inválido ou expirado")
    return resp.json()


def select(table: str, user_token: str, params: dict[str, str]) -> list[dict[str, Any]]:
    url = f"{_base_url()}/rest/v1/{table}"
    resp = _http.get(url, headers=_headers(user_token), params=params, timeout=15.0)
    if resp.status_code >= 300:
        raise SupabaseError(resp.status_code, resp.text)
    return resp.json()


def insert(table: str, user_token: str, row: dict[str, Any], returning: bool = True) -> dict[str, Any]:
    """`returning=False` pra linha que quem grava não tem permissão de ler
    (ex: dieta aguardando revisão). Nesse caso devolve {}."""
    url = f"{_base_url()}/rest/v1/{table}"
    resp = _http.post(
        url,
        headers=_headers(user_token, {"Prefer": f"return={'representation' if returning else 'minimal'}"}),
        json=row,
        timeout=15.0,
    )
    if resp.status_code >= 300:
        raise SupabaseError(resp.status_code, resp.text)
    if not returning:
        return {}
    data = resp.json()
    return data[0] if isinstance(data, list) else data


def upsert(table: str, user_token: str, row: dict[str, Any], on_conflict: str) -> dict[str, Any]:
    """Insert com merge no conflito (PostgREST resolution=merge-duplicates)."""
    url = f"{_base_url()}/rest/v1/{table}"
    resp = _http.post(
        url,
        headers=_headers(
            user_token,
            {"Prefer": "return=representation,resolution=merge-duplicates"},
        ),
        params={"on_conflict": on_conflict},
        json=row,
        timeout=15.0,
    )
    if resp.status_code >= 300:
        raise SupabaseError(resp.status_code, resp.text)
    data = resp.json()
    return data[0] if isinstance(data, list) else data


def delete(table: str, user_token: str, params: dict[str, str]) -> None:
    url = f"{_base_url()}/rest/v1/{table}"
    resp = _http.delete(url, headers=_headers(user_token), params=params, timeout=15.0)
    if resp.status_code >= 300:
        raise SupabaseError(resp.status_code, resp.text)


# ---------- chave de serviço: SÓ para services/billing.py ----------
# Ignora o RLS. Nunca usar em nada que a pessoa controle (tabela, filtro, campos).

def _service_headers(extra: dict[str, str] | None = None) -> dict[str, str]:
    key = get_settings().supabase_service_key
    if not key:
        logger.error("Defina SUPABASE_SERVICE_KEY em nootr/.env (necessária para o pagamento)")
        raise SupabaseError(500, "Serviço indisponível no momento. Tente de novo em instantes.")
    headers = {"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    if extra:
        headers.update(extra)
    return headers


def service_select(table: str, params: dict[str, str]) -> list[dict[str, Any]]:
    url = f"{_base_url()}/rest/v1/{table}"
    resp = _http.get(url, headers=_service_headers(), params=params, timeout=15.0)
    if resp.status_code >= 300:
        raise SupabaseError(resp.status_code, resp.text)
    return resp.json()


def service_upsert(table: str, row: dict[str, Any], on_conflict: str) -> None:
    resp = _http.post(
        f"{_base_url()}/rest/v1/{table}",
        headers=_service_headers({"Prefer": "return=minimal,resolution=merge-duplicates"}),
        params={"on_conflict": on_conflict},
        json=row,
        timeout=15.0,
    )
    if resp.status_code >= 300:
        raise SupabaseError(resp.status_code, resp.text)


def rpc(function_name: str, user_token: str, args: dict[str, Any]) -> Any:
    """
    Chama uma função Postgres exposta via PostgREST (POST /rest/v1/rpc/{fn}).
    Funções que devolvem `void` (ex: delete_own_account) vêm com corpo vazio
    (204), devolve None nesse caso em vez de tentar parsear JSON.
    """
    url = f"{_base_url()}/rest/v1/rpc/{function_name}"
    resp = _http.post(url, headers=_headers(user_token), json=args, timeout=15.0)
    if resp.status_code >= 300:
        raise SupabaseError(resp.status_code, resp.text)
    if not resp.text:
        return None
    return resp.json()


def update(table: str, user_token: str, params: dict[str, str], patch: dict[str, Any]) -> dict[str, Any]:
    url = f"{_base_url()}/rest/v1/{table}"
    resp = _http.patch(
        url,
        headers=_headers(user_token, {"Prefer": "return=representation"}),
        params=params,
        json=patch,
        timeout=15.0,
    )
    if resp.status_code >= 300:
        raise SupabaseError(resp.status_code, resp.text)
    data = resp.json()
    return data[0] if isinstance(data, list) else data
