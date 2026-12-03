"""Feedback: o que a rota aceita, o teto do dia e quem pode ler."""
import pytest
from fastapi.testclient import TestClient

from backend.app.auth import CurrentUser, get_current_user
from backend.app.config import get_settings
from backend.app.main import app
from backend.app.services import repository
from backend.app.supabase_client import SupabaseError


@pytest.fixture
def sent(monkeypatch):
    rows = []
    monkeypatch.setattr(repository, "insert_feedback", lambda user, kind, message: rows.append((kind, message)))
    return rows


def _client(email: str = "pessoa@example.com") -> TestClient:
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(id="u1", email=email, token="tok")
    return TestClient(app)


@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    app.dependency_overrides.clear()


def test_envia_feedback_sem_espacos_sobrando(sent):
    res = _client().post("/nootr/feedback", json={"kind": "sugestao", "message": "  Quero modo claro  "})
    assert res.status_code == 200
    assert sent == [("sugestao", "Quero modo claro")]


@pytest.mark.parametrize("body", [
    {"kind": "sugestao", "message": "   "},
    {"kind": "sugestao", "message": "x" * 2001},
    {"kind": "outro", "message": "mensagem válida"},
])
def test_recusa_mensagem_vazia_gigante_ou_tipo_desconhecido(sent, body):
    assert _client().post("/nootr/feedback", json=body).status_code == 422
    assert sent == []


def test_teto_do_dia_vira_aviso_claro(monkeypatch):
    def full(user, kind, message):
        raise SupabaseError(403, "limite de feedbacks do dia")

    monkeypatch.setattr(repository, "insert_feedback", full)
    res = _client().post("/nootr/feedback", json={"kind": "problema", "message": "de novo"})
    assert res.status_code == 429
    assert "10 mensagens" in res.json()["detail"]


def test_exige_login():
    assert TestClient(app).post("/nootr/feedback", json={"kind": "elogio", "message": "boa"}).status_code == 401


def test_so_o_admin_le_a_lista(monkeypatch):
    monkeypatch.setattr(repository, "admin_list_feedback", lambda admin: [
        {"id": "f1", "user_id": "u2", "kind": "elogio", "message": "boa", "created_at": "2026-11-27T10:00:00Z"},
    ])
    monkeypatch.setattr(repository, "admin_emails_for", lambda admin, ids: {"u2": "u2@example.com"})
    assert _client().get("/nootr/admin/feedback").status_code == 403
    res = _client(get_settings().admin_email).get("/nootr/admin/feedback")
    assert res.status_code == 200
    assert res.json()["results"][0]["user_email"] == "u2@example.com"
