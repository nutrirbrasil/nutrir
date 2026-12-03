from datetime import date, datetime

from backend.app.auth import CurrentUser
from backend.app import supabase_client
from backend.app.services import repository


def _user():
    return CurrentUser(id="u1", email="t@t.com", token="tok")


def test_reset_day_plan_also_clears_already_eaten(monkeypatch):
    # "Reiniciar Noo" precisa perguntar de novo quais refeições já rolaram
    # hoje, a conversa recomeça do zero (ver routes/nootr/noo.py).
    seen = {}
    monkeypatch.setattr(
        supabase_client, "update",
        lambda table, token, params, patch: seen.update(patch) or patch,
    )
    repository.reset_day_plan(_user(), "dp-1", [{"id": "m1"}], 1)
    assert seen["noo_already_eaten"] is None


def test_update_noo_already_eaten_writes_the_given_ids(monkeypatch):
    seen = {}
    monkeypatch.setattr(
        supabase_client, "update",
        lambda table, token, params, patch: seen.update(patch) or patch,
    )
    repository.update_noo_already_eaten(_user(), "dp-1", ["m1", "m2"])
    assert seen["noo_already_eaten"] == ["m1", "m2"]


def test_day_stays_the_same_between_midnight_and_the_rollover_hour():
    # 01:30 ainda é "27", só vira "28" às 3h. É pra quem janta tarde e mexe
    # no app depois da meia-noite ainda estar ajustando o mesmo dia.
    late_night = datetime(2026, 7, 28, 1, 30, tzinfo=repository._TZ)
    assert repository._app_date(late_night) == date(2026, 7, 27)


def test_day_rolls_over_at_the_configured_hour():
    at_rollover = datetime(2026, 7, 28, 3, 0, tzinfo=repository._TZ)
    assert repository._app_date(at_rollover) == date(2026, 7, 28)


def test_day_is_unaffected_well_after_the_rollover_hour():
    afternoon = datetime(2026, 7, 28, 15, 0, tzinfo=repository._TZ)
    assert repository._app_date(afternoon) == date(2026, 7, 28)


def _diet():
    return {
        "id": "diet-2", "name": "Nova", "daily_calories": 2000, "daily_protein_g": 150,
        "daily_carbs_g": 200, "daily_fat_g": 60,
        "meals": [{"id": "meal-1", "name": "Ceia", "foods": []}, {"id": "meal-2", "name": "Almoço", "foods": []}],
    }


def test_editar_a_dieta_do_dia_nao_apaga_o_plano(monkeypatch):
    # Apagar a linha zerava o contador do Noo e levava junto o histórico de
    # substituições (cascata). Agora só solta o vínculo com a dieta.
    patches = []
    monkeypatch.setattr(repository, "get_day_plan", lambda user, d=None: {"id": "dp-1", "diet_id": "diet-1"})
    monkeypatch.setattr(
        supabase_client, "update",
        lambda table, token, params, patch: patches.append(patch) or patch,
    )
    monkeypatch.setattr(supabase_client, "delete", lambda *a: (_ for _ in ()).throw(AssertionError("não apaga")))
    repository.mark_day_plan_stale(_user(), "2026-07-27")
    assert patches == [{"diet_id": None, "previous_meals": None}]


def test_plano_velho_copia_a_dieta_nova_e_mantem_os_contadores(monkeypatch):
    stale = {
        "id": "dp-1", "diet_id": None, "noo_messages_used": 7, "noo_reset_count": 2,
        "noo_already_eaten": ["meal-1"],
        "meals": [{"id": "meal-1", "name": "Almoço", "foods": []}],
    }
    seen = {}
    monkeypatch.setattr(repository, "get_day_plan", lambda user, d=None: stale)
    monkeypatch.setattr(repository, "diet_for_today", lambda user: _diet())
    monkeypatch.setattr(
        supabase_client, "update",
        lambda table, token, params, patch: seen.update(patch) or {**stale, **patch},
    )
    plan = repository.get_or_create_day_plan(_user(), "2026-07-27")
    assert plan["diet_id"] == "diet-2"
    assert plan["noo_messages_used"] == 7
    assert "noo_messages_used" not in seen and "noo_reset_count" not in seen
    # O almoço continua marcado como comido, agora no id novo dele.
    assert seen["noo_already_eaten"] == ["meal-2"]


def test_plano_em_dia_nao_e_recopiado(monkeypatch):
    fresh = {"id": "dp-1", "diet_id": "diet-1"}
    monkeypatch.setattr(repository, "get_day_plan", lambda user, d=None: fresh)
    monkeypatch.setattr(repository, "diet_for_today", lambda user: (_ for _ in ()).throw(AssertionError()))
    assert repository.get_or_create_day_plan(_user(), "2026-07-27") is fresh
