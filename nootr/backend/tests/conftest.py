import httpx
import pytest

from backend.app.config import get_settings


@pytest.fixture(autouse=True)
def _billing_off(monkeypatch):
    """O .env da máquina pode ter o pagamento ligado: nos testes ele começa
    sempre desligado e sem chaves. Quem testa pagamento liga no próprio teste."""
    settings = get_settings()
    monkeypatch.setattr(settings, "billing_enabled", False)
    for name in ("stripe_secret_key", "stripe_webhook_secret", "stripe_price_monthly",
                 "stripe_price_annual", "supabase_service_key"):
        monkeypatch.setattr(settings, name, "")


@pytest.fixture(autouse=True)
def _no_real_gemini_calls(monkeypatch):
    """Testes nunca devem falar com o Gemini de verdade: era lento (a suíte
    passava de 5 min) e não determinístico. Quem precisa de resposta de IA
    mocka `ai.*` ou `httpx.post` no próprio teste (o patch do teste vence)."""

    def _blocked(*args, **kwargs):
        raise httpx.ConnectError("chamada real ao Gemini bloqueada nos testes")

    monkeypatch.setattr(httpx, "post", _blocked)


@pytest.fixture(autouse=True)
def _no_real_claude_calls(monkeypatch):
    """Mesma regra para o Claude: o SDK usa outro cliente HTTP (não o httpx
    acima), então o bloqueio é no ponto onde o cliente é criado."""
    from backend.app.services.ai import claude

    def _blocked(api_key):
        raise RuntimeError("chamada real ao Claude bloqueada nos testes")

    monkeypatch.setattr(claude, "_get_client", _blocked)
