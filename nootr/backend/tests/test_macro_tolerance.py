"""Tolerância de 2g de proteína e gordura no total do dia (diet_engine.tighten_macros
e as redes de reforço de day_topup)."""
import pytest

from backend.app.data.taco import load_taco_foods
from backend.app.services import ai, day_topup, diet_engine, food_matcher, repository
from backend.app.services.nutrition import scale_food

_TACO = {f.id: f for f in load_taco_foods()}


def _food(taco_id: int, grams: float) -> dict:
    return scale_food(_TACO[taco_id], grams)


def _meals(with_fat_food: bool = True) -> list[dict]:
    almoco = [_food(3, 150), _food(410, 150)]
    jantar = [_food(3, 150), _food(410, 150)]
    if with_fat_food:
        almoco.append(_food(588, 20))
        jantar.append(_food(163, 80))
    return [
        {"id": "m1", "name": "Café da manhã", "time": "07:00", "foods": [_food(53, 50), _food(488, 100)]},
        {"id": "m2", "name": "Almoço", "time": "12:00", "foods": almoco},
        {"id": "m3", "name": "Jantar", "time": "20:00", "foods": jantar},
    ]


def _result(meals: list[dict], d_cal: float = 0.0, d_prot: float = 0.0, d_fat: float = 0.0) -> dict:
    """Dia cujas metas ficam d_* ACIMA (positivo) ou abaixo do que ele tem."""
    day = diet_engine.day_macros(meals)
    # metas em valores exatos (não os arredondados do day_macros)
    totals = {k: sum(f[k] for m in meals for f in m["foods"]) for k in ("calories", "protein_g", "fat_g")}
    targets = {
        "calories": totals["calories"] + d_cal, "protein_g": totals["protein_g"] + d_prot,
        "fat_g": totals["fat_g"] + d_fat, "carbs_g": day["carbs_g"],
    }
    return {
        "targets": targets, "adjusted_meals": meals, "adjustable_meal_ids": ["m1", "m2", "m3"],
        "can_top_up": True, "macros_after": day,
        "remaining_calories": round(d_cal), "remaining_protein_g": round(d_prot), "remaining_fat_g": round(d_fat),
    }


def _gaps(result: dict) -> tuple[float, float, float]:
    meals = result["adjusted_meals"]
    tgt = result["targets"]
    return tuple(
        tgt[k] - sum(f[k] for m in meals for f in m["foods"]) for k in ("calories", "protein_g", "fat_g")
    )


def test_fat_shortfall_is_closed_to_within_two_grams():
    # Caso real: meta de 76g de gordura, dia fechando em 68g.
    result = _result(_meals(), d_cal=72.0, d_fat=8.0)
    assert diet_engine.tighten_macros(result) is True
    cal, prot, fat = _gaps(result)
    assert abs(fat) <= diet_engine.FAT_TOLERANCE_G
    assert abs(prot) <= diet_engine.MACRO_TOLERANCE_G
    assert abs(cal) <= diet_engine.calorie_tolerance(result["targets"]["calories"])
    assert result["remaining_fat_g"] == round(fat)


def test_protein_excess_is_trimmed_to_within_two_grams():
    result = _result(_meals(), d_cal=-24.0, d_prot=-6.0)
    assert diet_engine.tighten_macros(result) is True
    cal, prot, fat = _gaps(result)
    assert abs(prot) <= diet_engine.MACRO_TOLERANCE_G


def test_fat_excess_is_trimmed_to_within_two_grams():
    result = _result(_meals(), d_cal=-45.0, d_fat=-5.0)
    assert diet_engine.tighten_macros(result) is True
    assert abs(_gaps(result)[2]) <= diet_engine.FAT_TOLERANCE_G


def test_inside_tolerance_changes_nothing():
    result = _result(_meals(), d_fat=1.5, d_prot=-1.5)
    before = result["adjusted_meals"]
    assert diet_engine.tighten_macros(result) is False
    assert result["adjusted_meals"] is before


def test_unreachable_gap_gets_closer_without_getting_worse():
    # 40g de gordura a mais do que qualquer porção comporta: aproxima o que dá
    # e nunca piora (o resto fica pro alimento novo do day_topup).
    result = _result(_meals(with_fat_food=False), d_cal=360.0, d_fat=40.0)
    before = abs(_gaps(result)[2])
    diet_engine.tighten_macros(result)
    assert abs(_gaps(result)[2]) <= before


def test_scaling_respects_the_portion_ceiling():
    # Faltam 40g de gordura: o abacate/castanha só crescem até _MAX_FACTOR.
    meals = _meals()
    original = {f["name"]: f["grams"] for m in meals for f in m["foods"]}
    result = _result(meals, d_cal=360.0, d_fat=40.0)
    diet_engine.tighten_macros(result)
    for m in result["adjusted_meals"]:
        for f in m["foods"]:
            assert f["grams"] <= original[f["name"]] * diet_engine._MAX_FACTOR + 1


@pytest.fixture
def no_prefs(monkeypatch):
    monkeypatch.setattr(repository, "get_preferences", lambda user: {})
    monkeypatch.setattr(repository, "get_profile", lambda user: {})


def test_closing_adds_a_fat_food_when_nothing_can_scale(no_prefs):
    result = _result(_meals(with_fat_food=False), d_cal=108.0, d_fat=12.0)
    day_topup._close_with_additions(result, user=None, original_meals=None)
    assert result["topup_applied"]
    assert result["remaining_fat_g"] < 12


def test_closing_never_adds_what_the_person_is_allergic_to(no_prefs, monkeypatch):
    blocked = ["azeite", "castanha", "abacate"]
    monkeypatch.setattr(repository, "get_preferences", lambda user: {"allergies": blocked})
    result = _result(_meals(with_fat_food=False), d_cal=72.0, d_fat=8.0)
    day_topup._close_with_additions(result, user=None, original_meals=None)
    added = " ".join(a.lower() for t in result.get("topup_applied", []) for a in t["additions"])
    assert not any(b in added for b in blocked)


def test_full_chain_without_ai_closes_a_fat_gap(no_prefs, monkeypatch):
    monkeypatch.setattr(ai, "suggest_day_topup", lambda *a, **k: None)
    result = _result(_meals(with_fat_food=False), d_cal=72.0, d_fat=8.0)
    day_topup.try_day_topup(result, user=None, original_meals=None)
    cal, prot, fat = _gaps(result)
    assert abs(fat) <= diet_engine.FAT_TOLERANCE_G


def _original_with_floor_at_current(meals: list[dict]) -> list[dict]:
    """Porção original tal que a atual JÁ está no piso (0,3x): nada encolhe mais."""
    return [
        {**m, "foods": [{**f, "grams": f["grams"] / diet_engine._MIN_FACTOR} for f in m["foods"]]}
        for m in meals
    ]


def test_removes_one_food_as_last_resort_when_every_portion_is_at_the_floor():
    meals = _meals()
    # 8g de gordura acima da meta e nenhuma porção pode encolher mais
    result = _result(meals, d_cal=-72.0, d_fat=-8.0)
    assert diet_engine.tighten_macros(result, _original_with_floor_at_current(meals)) is True
    assert len(result["removed_for_macros"]) == 1
    assert abs(_gaps(result)[2]) <= diet_engine.FAT_TOLERANCE_G
    kept = sum(len(m["foods"]) for m in result["adjusted_meals"])
    assert kept == sum(len(m["foods"]) for m in meals) - 1


def test_never_removes_the_only_food_of_a_meal():
    meals = [{"id": "m1", "name": "Jantar", "time": "20:00", "foods": [_food(163, 80)]}]
    result = _result(meals, d_cal=-100.0, d_fat=-10.0)
    result["adjustable_meal_ids"] = ["m1"]
    diet_engine.tighten_macros(result, _original_with_floor_at_current(meals))
    assert "removed_for_macros" not in result
    assert len(result["adjusted_meals"][0]["foods"]) == 1


def test_calorie_tolerance_is_ten_kcal_regardless_of_the_target():
    assert diet_engine.calorie_tolerance(1500) == 10
    assert diet_engine.calorie_tolerance(2608) == 10


def test_never_removes_a_food_the_person_added_today():
    # O abacate que ela disse que comeu hoje não está na dieta original. A meta
    # só fecharia tirando ele inteiro, mas o ajuste de macros pode no máximo
    # encolher o que ela registrou, nunca apagar.
    floor = _original_with_floor_at_current(_meals(with_fat_food=False))
    meals = _meals(with_fat_food=False)
    abacate = _food(163, 200)
    meals[2]["foods"].append(abacate)
    result = _result(meals, d_cal=-abacate["calories"], d_fat=-abacate["fat_g"])
    diet_engine.tighten_macros(result, floor)
    assert all(r["food"] != abacate["name"] for r in result.get("removed_for_macros", []))
    assert any(f["name"] == abacate["name"] for m in result["adjusted_meals"] for f in m["foods"])


def _meat_names(meal: dict) -> list[str]:
    return [f["name"] for f in meal["foods"] if food_matcher.is_meat_or_fish(f["name"])]


def test_lean_protein_is_offered_only_as_a_swap_where_there_is_meat(no_prefs):
    # Achado do Pedro: atum entrava num jantar que já tinha patinho.
    result = _result(_meals())
    options = day_topup._addition_options(result, user=None, original_meals=_meals())
    meats = [o for o in options if o["meat"]]
    assert meats
    for option in meats:
        meal = next(m for m in result["adjusted_meals"] if m["id"] == option["meal_id"])
        assert option["replaces"] in _meat_names(meal)


@pytest.mark.parametrize("d_prot,d_fat", [(30.0, -10.0), (20.0, 0.0), (45.0, 5.0), (15.0, -15.0)])
def test_closing_never_puts_two_meats_in_a_meal(no_prefs, d_prot, d_fat):
    result = _result(_meals(), d_cal=d_prot * 4 + d_fat * 9, d_prot=d_prot, d_fat=d_fat)
    day_topup._close_with_additions(result, user=None, original_meals=_meals())
    day_topup._close_with_additions(result, user=None, original_meals=_meals(), partial=True)
    for meal in result["adjusted_meals"]:
        assert len(_meat_names(meal)) <= 1, meal


def _with_pantry(monkeypatch, pantry):
    monkeypatch.setattr(
        repository, "get_preferences",
        lambda user: {"pantry": pantry, "likes": [], "allergies": [], "dislikes": []},
    )
    monkeypatch.setattr(repository, "get_profile", lambda user: {})


def _option_names(scope, original=None):
    result = _result(_meals())
    options = day_topup._addition_options(result, user=None, original_meals=original or _meals(), scope=scope)
    return {o["food"]["name"].lower(): o["own"] for o in options}


def test_pantry_scope_offers_only_what_the_person_has(monkeypatch):
    _with_pantry(monkeypatch, ["atum", "arroz", "ovo"])
    own = _option_names("pantry")
    assert any("atum" in n for n in own) and all(own.values())


def test_the_engine_list_is_the_fallback_and_flags_what_is_not_theirs(monkeypatch):
    _with_pantry(monkeypatch, ["arroz", "ovo", "banana"])
    assert not any("atum" in n for n in _option_names("pantry"))
    everything = _option_names("all")
    atum = next(v for n, v in everything.items() if "atum" in n)
    assert atum is False  # entra como reserva, e o aviso diz que não é da despensa


def test_common_foods_only_enter_when_the_person_has_them(monkeypatch):
    _with_pantry(monkeypatch, ["arroz"])
    assert not any("til" in n for n in _option_names("all"))
    _with_pantry(monkeypatch, ["tilápia grelhada"])
    assert any("til" in n for n in _option_names("all"))


def test_no_egg_white_and_salad_is_an_option(monkeypatch):
    _with_pantry(monkeypatch, [])
    names = _option_names("all")
    assert not any("clara" in n for n in names)
    assert any(n.startswith("salada") for n in names)


def test_what_is_already_in_the_diet_counts_as_theirs(monkeypatch):
    _with_pantry(monkeypatch, [])
    own = _option_names("all")
    # a dieta de teste já tem ovo e castanha: não são "de fora", mesmo sem despensa
    assert own["ovo de galinha"] is True and own["castanha de caju"] is True
    assert own["atum grelhado"] is False
    assert day_topup._food_key("Peito de peru defumado") != day_topup._food_key("Peito de Frango grelhado")


def test_outside_pantry_foods_lists_only_what_stayed_in_the_day():
    result = {
        "adjusted_meals": [{"name": "Jantar", "foods": [{"name": "Atum grelhado"}, {"name": "Arroz"}]}],
        "topup_applied": [
            {"meal_name": "Jantar", "additions": ["Atum grelhado"], "outside_pantry": True},
            {"meal_name": "Jantar", "additions": ["Arroz"], "outside_pantry": False},
            {"meal_name": "Jantar", "additions": ["Banana"], "outside_pantry": True},
        ],
    }
    assert day_topup.outside_pantry_foods(result) == ["Atum grelhado (Jantar)"]


@pytest.mark.parametrize("pantry,said,expected", [
    ([], "estou sem whey", True), (["clara de ovo"], "", False), ([], "tem clara aqui", False),
])
def test_egg_white_only_for_who_has_or_cites_it(pantry, said, expected):
    prefs = {"pantry": pantry, "likes": []}
    assert day_topup._is_unwanted_egg_white("Clara de ovo", prefs, said) is expected


def test_added_cottage_never_passes_fifty_grams():
    food = {"name": "Queijo cottage", "grams": 75.0, "quantity": "75g", "calories": 75.0,
            "protein_g": 9.0, "carbs_g": 3.0, "fat_g": 3.0}
    result = {"adjusted_meals": [{"id": "m1", "name": "Lanche", "foods": [food]}]}
    day_topup._cap_added_cottage(result, [{"id": "m1", "name": "Lanche", "foods": []}])
    capped = result["adjusted_meals"][0]["foods"][0]
    assert (capped["grams"], capped["calories"]) == (50, 50)


@pytest.mark.parametrize("wanted,candidate,expected", [
    ("Leite integral", "Leite de coco", False), ("Leite integral", "Leite desnatado", True),
    ("Leite integral", "Abacate", False), ("Ovo de galinha", "Queijo cottage", True),
])
def test_replacement_common_sense(wanted, candidate, expected):
    assert food_matcher.fits_as_replacement(wanted, candidate) is expected


def test_egg_and_yogurt_are_replaced_as_protein():
    assert food_matcher.missing_role(219, 20, 1, 14) == "protein"
    assert food_matcher.missing_role(176, 7.5, 6, 15) == "fat"
