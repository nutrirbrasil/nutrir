"""
Conversa com a API do Stripe, direto por HTTP (sem SDK): criar sessoes, ler
assinaturas e conferir a assinatura dos webhooks. As regras do Nootr ficam em
services/billing.py.
"""
import hashlib
import hmac
import json
import time
from typing import Any

import httpx

from backend.app.config import get_settings

_API_URL = "https://api.stripe.com/v1"
_SIGNATURE_TOLERANCE_SECONDS = 300
_http = httpx.Client(timeout=20.0)


class StripeError(RuntimeError):
    """Falha ao falar com o Stripe. O detalhe vai para o log, nunca para a tela."""

    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        super().__init__(f"Stripe {status_code}: {detail}")


def _form(params: dict[str, Any], prefix: str = "") -> dict[str, str]:
    """{"a": [{"b": 1}]} vira {"a[0][b]": "1"}, o formato que o Stripe recebe."""
    flat: dict[str, str] = {}
    for key, value in params.items():
        name = f"{prefix}[{key}]" if prefix else str(key)
        if isinstance(value, dict):
            flat.update(_form(value, name))
        elif isinstance(value, list):
            flat.update(_form({str(i): item for i, item in enumerate(value)}, name))
        elif isinstance(value, bool):
            flat[name] = "true" if value else "false"
        elif value is not None:
            flat[name] = str(value)
    return flat


def request(
    method: str, path: str, params: dict[str, Any] | None = None, idempotency_key: str | None = None
) -> dict[str, Any]:
    key = get_settings().stripe_secret_key
    if not key:
        raise StripeError(500, "STRIPE_SECRET_KEY ausente em nootr/.env")
    headers = {"Authorization": f"Bearer {key}"}
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    flat = _form(params or {})
    try:
        response = _http.request(
            method,
            f"{_API_URL}{path}",
            headers=headers,
            params=flat if method == "GET" else None,
            data=flat if method == "POST" else None,
        )
    except httpx.HTTPError as exc:
        raise StripeError(503, str(exc)) from exc
    if response.status_code >= 300:
        raise StripeError(response.status_code, response.text)
    return response.json()


def verify_webhook(payload: bytes, signature_header: str, secret: str, now: float | None = None) -> dict[str, Any]:
    """Devolve o evento só se foi o Stripe que assinou, e há pouco tempo.
    Levanta ValueError em qualquer outro caso."""
    timestamp = ""
    signatures: list[str] = []
    for part in signature_header.split(","):
        name, _, value = part.strip().partition("=")
        if name == "t":
            timestamp = value
        elif name == "v1":
            signatures.append(value)
    if not secret or not timestamp.isdigit() or not signatures:
        raise ValueError("cabeçalho de assinatura incompleto")
    expected = hmac.new(secret.encode(), f"{timestamp}.".encode() + payload, hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected.encode(), s.encode()) for s in signatures):
        raise ValueError("assinatura não confere")
    if abs((now if now is not None else time.time()) - int(timestamp)) > _SIGNATURE_TOLERANCE_SECONDS:
        raise ValueError("assinatura antiga demais")
    return json.loads(payload)
