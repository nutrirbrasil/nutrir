"""O dia fecha mexendo em poucos alimentos (diet_engine._concentrate), e só sai
da medida caseira quando ela é um passo grande demais pra folga."""
from backend.app.services import diet_engine


def _food(name, quantity, grams, calories, protein, carbs, fat):
    return {
        "name": name, "quantity": quantity, "grams": float(grams), "calories": float(calories),
        "protein_g": float(protein), "carbs_g": float(carbs), "fat_g": float(fat),
    }


def _meals():
    return [{"id": "m1", "name": "Almoço", "time": "12:00", "foods": [
        _food("Arroz branco", "150g", 150, 192, 3.7, 42, 0.3),
        _food("Peito de frango grelhado", "150g", 150, 238, 48, 0, 3.7),
        _food("Ovo cozido", "2 unidades", 100, 146, 13, 1, 9.5),
        _food("Azeite de oliva", "1 colher de sopa", 13, 115, 0, 0, 13),
    ]}]


def _result(meals, d_cal=0.0, d_prot=0.0, d_fat=0.0):
    totals = diet_engine.day_macros(meals)
    exact = {k: sum(f[k] for m in meals for f in m["foods"]) for k in ("calories", "protein_g", "carbs_g", "fat_g")}
    targets = {
        "calories": exact["calories"] + d_cal, "protein_g": exact["protein_g"] + d_prot,
        "carbs_g": exact["carbs_g"], "fat_g": exact["fat_g"] + d_fat,
    }
    return {
        "adjusted_meals": meals, "targets": targets, "macros_after": totals,
        "adjustable_meal_ids": ["m1"], "remaining_calories": round(d_cal),
        "remaining_protein_g": round(d_prot), "remaining_fat_g": round(d_fat),
    }


def _changed(before, after):
    return {a["name"]: a for b, a in zip(before[0]["foods"], after[0]["foods"]) if a["grams"] != b["grams"]}


def test_only_the_oil_changes_and_in_ml_when_a_spoon_is_too_big():
    meals = _meals()
    result = _result(_meals(), d_cal=-53.0, d_fat=-6.0)
    assert diet_engine.tighten_macros(result) is True
    changed = _changed(meals, result["adjusted_meals"])
    assert list(changed) == ["Azeite de oliva"]
    assert changed["Azeite de oliva"]["quantity"].endswith("ml")
    assert abs(result["remaining_fat_g"]) <= diet_engine.FAT_TOLERANCE_G


def test_food_counted_in_units_is_never_turned_into_grams():
    result = _result(_meals(), d_cal=-70.0, d_prot=-6.0, d_fat=-5.0)
    diet_engine.tighten_macros(result)
    egg = next(f for f in result["adjusted_meals"][0]["foods"] if f["name"] == "Ovo cozido")
    assert "unidade" in egg["quantity"]


def test_declared_food_is_not_used_to_close_the_day():
    meals = _meals()
    meals[0]["foods"][3]["declared"] = True
    result = _result(meals, d_cal=-35.0, d_fat=-4.0)
    diet_engine.tighten_macros(result)
    assert result["adjusted_meals"][0]["foods"][3]["grams"] == 13.0


def test_internal_pre_rebalance_state_never_leaves_the_engine():
    result = _result(_meals())
    result["pre_rebalance_meals"] = _meals()
    diet_engine.tighten_macros(result)
    assert "pre_rebalance_meals" not in result


def _day():
    meals = _meals()
    meals.append({"id": "m2", "name": "Jantar", "time": "20:00", "foods": [
        _food("Patinho grelhado", "120g", 120, 263, 43, 0, 8.4),
        _food("Arroz branco", "100g", 100, 128, 2.5, 28, 0.2),
    ]})
    return meals


def test_closing_adds_a_food_and_rebalances_everything_together():
    meals = _day()
    result = _result(meals, d_cal=250.0, d_prot=6.0)
    result["adjustable_meal_ids"] = ["m1", "m2"]
    # tudo no teto: só com um alimento novo as calorias cabem
    for meal in meals:
        for food in meal["foods"]:
            food["declared"] = True
    additions = [{"meal_id": "m2", "max_g": 300.0, "food": _food("Batata cozida", "40g", 40, 21, 0.5, 4.8, 0)}]
    assert diet_engine.close_day(result, None, additions) is False  # fora da folga de gordura/proteína não força
    additions[0]["max_g"] = 600.0
    assert diet_engine.close_day(result, None, additions) is True
    assert abs(result["remaining_calories"]) <= 10
    assert result["topup_applied"] == [{"meal_name": "Jantar", "additions": ["Batata cozida"], "outside_pantry": False}]


def test_protein_over_the_meal_ceiling_goes_to_another_meal_instead_of_giving_up():
    meals = _day()
    result = _result(meals, d_prot=15.0, d_cal=60.0)
    result["adjustable_meal_ids"] = ["m1", "m2"]
    ceiling = diet_engine._PROTEIN_MAX_MEAL_SHARE * result["targets"]["protein_g"]
    assert diet_engine.tighten_macros(result) is True
    assert abs(result["remaining_protein_g"]) <= diet_engine.MACRO_TOLERANCE_G
    for meal in result["adjusted_meals"]:
        before = next(sum(f["protein_g"] for f in m["foods"]) for m in meals if m["id"] == meal["id"])
        assert sum(f["protein_g"] for f in meal["foods"]) <= max(ceiling, before) + 0.5


def test_additions_never_bring_back_a_food_the_person_replaced(monkeypatch):
    from backend.app.services import day_topup, repository
    from backend.app.auth import CurrentUser

    monkeypatch.setattr(repository, "get_preferences", lambda user: {})
    monkeypatch.setattr(repository, "get_profile", lambda user: {})
    original = [
        {"id": "m1", "name": "Almoço", "time": "12:00", "foods": [
            _food("Peito de Frango", "150g", 150, 238, 48, 0, 3.7)]},
        {"id": "m2", "name": "Jantar", "time": "20:00", "foods": [
            _food("Arroz branco", "100g", 100, 128, 2.5, 28, 0.2)]},
    ]
    now = [
        {"id": "m1", "name": "Almoço", "time": "12:00", "foods": [
            _food("Ovo de galinha", "3 unidades", 150, 219, 19, 1, 14)]},
        original[1],
    ]
    result = {"adjusted_meals": now, "adjustable_meal_ids": ["m1", "m2"]}
    user = CurrentUser(id="u", email="u@u.test", token="x")
    names = [o["food"]["name"].lower() for o in day_topup._addition_options(result, user, original)]
    assert names, "ainda deve haver opções de alimento"
    assert not any(n.startswith("peito") for n in names)


def test_when_the_day_cannot_close_it_still_does_as_much_as_it_can():
    def fat(result):
        return sum(f["fat_g"] for m in result["adjusted_meals"] for f in m["foods"])

    # 40 g de gordura a menos: impossível, o prato inteiro tem 26 g
    plain = _result(_meals(), d_fat=-40.0)
    assert diet_engine.close_day(plain, None, []) is False
    assert fat(plain) == fat(_result(_meals()))
    best = _result(_meals(), d_fat=-40.0)
    assert diet_engine.close_day(best, None, [], partial=True) is False
    assert fat(best) < fat(plain) - 8
    assert best["remaining_fat_g"] > -40
