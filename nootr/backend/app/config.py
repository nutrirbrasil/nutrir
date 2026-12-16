"""Configuração do backend (variáveis de ambiente)."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_ENV_FILE = _PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_key: str = ""
    supabase_jwt_secret: str = ""

    api_host: str = "0.0.0.0"
    api_port: int = 8000

    # Origens extras de CORS além de localhost (separadas por vírgula). Em
    # produção, o browser chama a API diretamente, então o domínio do frontend
    # precisa entrar aqui. Ex: "https://nootr.nutrirpicarras.com.br"
    extra_cors_origins: str = ""

    # Página automática com todas as rotas (/docs, /redoc, /openapi.json).
    # Desligada por padrão, ligar só na própria máquina com API_DOCS=true.
    api_docs: bool = False

    # IA de interpretação de refeição em linguagem natural.
    # "gemini": tudo no Gemini (grátis para testes). "claude": o texto vai pro
    # Claude e o Gemini fica só com a transcrição de áudio (o Claude não ouve).
    ia_provider: str = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.1-flash-lite"
    anthropic_api_key: str = ""
    claude_model: str = "claude-haiku-5-5"
    # Profundidade do raciocínio: low | medium | high. Mais alto acerta mais e
    # custa mais tokens de saída; ajuste pelo teste de comparação.
    claude_effort: str = "medium"

    # Pagamento (Stripe). Desligado: ninguém é cobrado nem bloqueado. Para ligar,
    # preencher todas as variáveis abaixo e SUPABASE_SERVICE_KEY (ver deploy/STRIPE.md).
    billing_enabled: bool = False
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_price_monthly: str = ""
    stripe_price_annual: str = ""
    # Endereço do app, para onde o Stripe devolve a pessoa depois de pagar.
    app_url: str = "http://app.localhost:3001"

    # Único usuário com acesso à página /aprovar (fila de aprovação global de
    # receitas/alimentos customizados), ver routes/nootr/admin.py. Também usa o
    # app sem pagar (ver services/billing.py).
    admin_email: str = "contatonutrirbrasil@gmail.com"

    @property
    def extra_cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.extra_cors_origins.split(",") if o.strip()]

    model_config = SettingsConfigDict(
        env_file=str(_ENV_FILE) if _ENV_FILE.exists() else ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
