import httpx
import pytest


@pytest.fixture(autouse=True)
def _no_real_gemini_calls(monkeypatch):
    """Testes nunca devem falar com o Gemini de verdade: era lento (a suíte
    passava de 5 min) e não determinístico. Quem precisa de resposta de IA
    mocka `ai.*` ou `httpx.post` no próprio teste (o patch do teste vence)."""

    def _blocked(*args, **kwargs):
        raise httpx.ConnectError("chamada real ao Gemini bloqueada nos testes")

    monkeypatch.setattr(httpx, "post", _blocked)
