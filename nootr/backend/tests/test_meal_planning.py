from backend.app.services import meal_planning


def test_meal_role_detects_lunch_and_dinner_with_accents():
    assert meal_planning.meal_role("Almoço") == "lunch"
    assert meal_planning.meal_role("almoco") == "lunch"
    assert meal_planning.meal_role("Jantar") == "dinner"
    assert meal_planning.meal_role("Café da manhã") == "other"
    assert meal_planning.meal_role("Lanche da tarde") == "other"


def test_role_weights_lunch_dinner_get_30_pct_each():
    weights = meal_planning.role_weights(["Café da manhã", "Almoço", "Lanche da tarde", "Jantar"])
    by_name = dict(zip(["cafe", "almoco", "lanche", "jantar"], weights))
    assert abs(by_name["almoco"] - 0.30) < 1e-9
    assert abs(by_name["jantar"] - 0.30) < 1e-9
    # As duas "outras" dividem os 40% restantes igualmente.
    assert abs(by_name["cafe"] - 0.20) < 1e-9
    assert abs(by_name["lanche"] - 0.20) < 1e-9
    assert abs(sum(weights) - 1.0) < 1e-9


def test_role_weights_renormalize_when_lunch_already_locked():
    # Só jantar + 1 lanche ainda ajustáveis (almoço já foi comido): os pesos
    # devem manter a proporção que tinham no dia INTEIRO (30% jantar vs 20%
    # lanche), renormalizados pra somar 1 só entre os dois, não recalculados
    # do zero como se o dia fosse só essas duas refeições.
    all_names = ["Café da manhã", "Almoço", "Lanche da tarde", "Jantar"]
    weights = meal_planning.role_weights(["Lanche da tarde", "Jantar"], all_meal_names=all_names)
    lanche_w, jantar_w = weights
    assert jantar_w > lanche_w  # jantar (papel principal) pesa mais
    assert abs(jantar_w - 0.6) < 1e-9  # 30/(30+20)
    assert abs(lanche_w - 0.4) < 1e-9  # 20/(30+20)
    assert abs(sum(weights) - 1.0) < 1e-9


def test_role_weights_six_meals_others_hit_10_pct_floor():
    names = ["Café da manhã", "Lanche da manhã", "Almoço", "Lanche da tarde", "Jantar", "Ceia"]
    weights = meal_planning.role_weights(names)
    other_weights = [w for n, w in zip(names, weights) if meal_planning.meal_role(n) == "other"]
    for w in other_weights:
        assert abs(w - 0.10) < 1e-9


def test_meal_template_clamps_below_4_to_4():
    assert len(meal_planning.meal_template(1)) == 4
    assert len(meal_planning.meal_template(3)) == 4


_FIVE_WITH_SUPPER = ["Café da manhã", "Almoço", "Lanche da tarde", "Jantar", "Ceia"]


def test_chosen_meals_replace_the_default_template():
    template = meal_planning.meal_template(5, _FIVE_WITH_SUPPER)
    assert [n for n, _ in template] == _FIVE_WITH_SUPPER
    assert [t for _, t in template] == ["07:00", "12:30", "16:00", "20:00", "22:00"]
    default = meal_planning.meal_template(5)
    assert "Lanche da manhã" in [n for n, _ in default] and "Ceia" not in [n for n, _ in default]


def test_chosen_times_are_used_when_complete_and_valid():
    times = ["06:30", "12:00", "15:30", "19:30", "21:30"]
    assert [t for _, t in meal_planning.meal_template(5, _FIVE_WITH_SUPPER, times)] == times
    # Sem nomes escolhidos, os horários ainda valem no template padrão.
    assert [t for _, t in meal_planning.meal_template(4, None, ["06:00", "12:00", "15:00", "19:00"])] == [
        "06:00", "12:00", "15:00", "19:00",
    ]
    # Horário quebrado ou lista incompleta: volta ao padrão.
    assert meal_planning.meal_template(4, None, ["25:00", "12:00", "15:00", "19:00"]) == meal_planning.MEAL_TEMPLATES[4]
    assert meal_planning.meal_template(4, None, ["06:00"]) == meal_planning.MEAL_TEMPLATES[4]


def test_invalid_chosen_meals_fall_back_to_the_default():
    default5 = meal_planning.MEAL_TEMPLATES[5]
    for bad in (
        ["Café da manhã", "Almoço", "Jantar", "Jantar", "Ceia"],            # repetido
        ["Café da manhã", "Almoço", "Lanche da tarde", "Jantar", "Pizza"],  # desconhecido
        ["Café da manhã", "Lanche da manhã", "Lanche da tarde", "Ceia", "Café da manhã"],
        ["Café da manhã", "Almoço", "Jantar"],                              # menos de 4
        ["Café da manhã", "Lanche da manhã", "Lanche da tarde", "Ceia", "Almoço"],  # sem jantar
    ):
        assert meal_planning.meal_template(5, bad) == default5, bad
    # Nomes de outro tamanho que o pedido também não valem.
    assert meal_planning.meal_template(6, _FIVE_WITH_SUPPER) == meal_planning.MEAL_TEMPLATES[6]


def test_targets_follow_the_chosen_meals():
    targets = meal_planning.meal_plan_targets(5, 2000, 150, names=_FIVE_WITH_SUPPER)
    assert [t["name"] for t in targets] == _FIVE_WITH_SUPPER
    assert sum(t["calories"] for t in targets) in range(1995, 2006)


def test_meal_template_known_counts():
    names4 = [n for n, _ in meal_planning.meal_template(4)]
    assert names4 == ["Café da manhã", "Almoço", "Lanche da tarde", "Jantar"]
    names6 = [n for n, _ in meal_planning.meal_template(6)]
    assert "Ceia" in names6
    assert len(names6) == 6


def test_meal_plan_targets_every_meal_has_calories_and_protein():
    targets = meal_planning.meal_plan_targets(4, total_calories=2000, total_protein_g=150)
    assert len(targets) == 4
    for t in targets:
        assert t["calories"] > 0
        assert t["protein_g"] > 0
    total_cal = sum(t["calories"] for t in targets)
    total_prot = sum(t["protein_g"] for t in targets)
    # Soma bate a meta do dia (dentro do arredondamento).
    assert abs(total_cal - 2000) <= 4
    assert abs(total_prot - 150) <= 4
    lunch = next(t for t in targets if t["name"] == "Almoço")
    dinner = next(t for t in targets if t["name"] == "Jantar")
    assert 0.25 <= lunch["calories"] / 2000 <= 0.35
    assert 0.25 <= dinner["calories"] / 2000 <= 0.35
    assert 0.25 <= lunch["protein_g"] / 150 <= 0.35
