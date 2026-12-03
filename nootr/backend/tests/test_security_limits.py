"""Limite diário de importação e mensagens de erro sem detalhe interno."""
import pytest
from fastapi.testclient import TestClient

from backend.app import supabase_client
from backend.app.auth import CurrentUser, get_current_user
from backend.app.main import app
from backend.app.routes.nootr import diets
from backend.app.services import ai, limits, repository


@pytest.fixture
def logs(monkeypatch):
    rows: list[dict] = []
    monkeypatch.setattr(repository, "list_ai_searches", lambda user, date: list(rows))
    monkeypatch.setattr(
        repository, "insert_ai_search",
        lambda user, date, key, results: rows.append({"food_key": key, "results": results}),
    )
    monkeypatch.setattr(repository, "get_profile", lambda user: {})
    monkeypatch.setattr(repository, "get_preferences", lambda user: {})
    monkeypatch.setattr(diets, "_extract_document_text", lambda raw, ext: "almoço: arroz e feijão")
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(id="u1", email="t@t.com", token="tok")
    yield rows
    app.dependency_overrides.clear()


def _import():
    return TestClient(app).post(
        "/nootr/diets/import/preview", files={"file": ("dieta.pdf", b"conteudo", "application/pdf")},
    )


def test_import_stops_after_daily_limit(logs, monkeypatch):
    calls = []
    # Sem cardápio na resposta: a rota devolve 422, mas a IA já foi usada.
    monkeypatch.setattr(ai, "parse_diet_document", lambda text: calls.append(text) or {"menus": []})
    for _ in range(limits.IMPORTS_PER_DAY):
        assert _import().status_code == 422
    res = _import()
    assert res.status_code == 403
    assert "3 arquivos" in res.json()["detail"]
    assert len(calls) == limits.IMPORTS_PER_DAY


def test_import_does_not_count_when_ai_is_down(logs, monkeypatch):
    def down(text):
        raise ai.AIError("sem rede")

    monkeypatch.setattr(ai, "parse_diet_document", down)
    assert _import().status_code == 502
    assert logs == []


def test_other_searches_do_not_use_up_imports(logs, monkeypatch):
    logs.extend({"food_key": "arroz", "results": []} for _ in range(10))
    monkeypatch.setattr(ai, "parse_diet_document", lambda text: {"menus": []})
    assert _import().status_code == 422


def test_broken_file_error_hides_internal_detail(monkeypatch):
    def boom(*args, **kwargs):
        raise ValueError("caminho interno /srv/segredo")

    monkeypatch.setattr(diets._MARKITDOWN, "convert_stream", boom)
    with pytest.raises(Exception) as caught:
        diets._extract_document_text(b"x", ".docx")
    assert caught.value.status_code == 422
    assert "segredo" not in caught.value.detail


def test_missing_configuration_does_not_name_variables(monkeypatch):
    class Empty:
        supabase_url = ""
        supabase_anon_key = ""

    monkeypatch.setattr(supabase_client, "get_settings", lambda: Empty())
    with pytest.raises(supabase_client.SupabaseError) as caught:
        supabase_client._base_url()
    assert "SUPABASE" not in caught.value.detail
