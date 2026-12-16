"""
Regressões achadas na rodada de testes com a IA real: porções mal lidas,
nomes casando com o alimento errado e comida declarada sendo encolhida.
"""
import pytest

from backend.app.services import diet_engine, food_matcher
from backend.app.services.portion import parse_portion


@pytest.mark.parametrize("quantity, food, grams", [
    ("1,5 kg", "carne", 1500),          # a vírgula virava espaço: 5 kg
    ("0,5 l", "suco", 500),
    ("2", "ovo", 100),                  # número solto é contagem
    ("duas", "ovo", 100),
    ("1 e meio", "pão francês", 75),
    ("2 e 1/2 colheres de sopa", "aveia", 37.5),
    ("1 xícara e meia", "leite", 180),
    ("meia dúzia", "ovos", 300),
    ("1 fio", "azeite", 5),
    ("2 long necks", "cerveja", 660),
    ("1 taça", "vinho", 150),
    ("1 dose", "whey", 30),
])
def test_portion_expressions(quantity, food, grams):
    assert parse_portion(quantity, food_hint=food) == grams


@pytest.mark.parametrize("query, expected", [
    ("coca", "refrigerante de cola"),
    ("copo de coca", "refrigerante de cola"),
    ("coca zero", "coca cola light"),
    ("batata", "batata inglesa"),
    ("batata doce", "batata doce"),
    ("milho", "milho verde"),
    ("leite", "leite integral"),
    ("leite em pó", "leite em po integral"),
    ("filé de frango", "peito de frango"),
    ("pescada", "pescada grelhada"),
    ("queijo branco", "queijo minas frescal"),
    ("picanha", "picanha"),
    ("iogurte de coco", "iogurte de coco"),
    ("iogurte vegetal", "iogurte de soja"),
    ("óleo de coco", "oleo de coco"),
    ("semente de chia", "semente de chia"),
    ("aipim", "mandioca"),
    ("angu", "polenta"),
    ("frango frito", "milanesa"),
    ("pernil", "porco pernil"),
    ("café com leite", "cafe com leite"),
    ("barra de proteína", "barra de proteina"),
])
def test_generic_names_match_what_the_person_means(query, expected):
    assert expected in " ".join(food_matcher.normalize(food_matcher.find_food(query).name).split())


def test_meat_without_preparation_is_not_raw():
    for name in ("alcatra", "picanha", "grão de bico"):
        assert "crua" not in food_matcher.find_food(name).name.lower()


@pytest.mark.parametrize("query, expected", [
    ("bolo de chocolate", "bolo"),          # o alimento é a primeira palavra
    ("sorvete de chocolate", "sorvete"),
    ("3 pães franceses", "pao frances"),
])
def test_common_food_is_the_first_one_named(query, expected):
    assert food_matcher.normalize(food_matcher.find_food(query).name).startswith(expected)


def test_plant_burger_is_not_the_meat_sandwich():
    assert food_matcher.normalize(food_matcher.find_food("hambúrguer de grão de bico").name) != "hamburguer"


def test_counting_plural_common_food():
    assert food_matcher.find_food("3 pães franceses").grams == 150


def test_dense_food_without_quantity_gets_a_small_portion():
    assert food_matcher.find_food("azeite de oliva").grams == 10
    assert food_matcher.find_food("castanha do pará").grams == 30


def test_suggestion_follows_the_calories_it_replaces():
    pantry = food_matcher.find_food("Macarrão cozido", anchor_kcal=192)
    assert pantry.calories == pytest.approx(192, abs=2)
    assert food_matcher.find_food("tapioca", anchor_kcal=150).calories == pytest.approx(150, abs=2)


def _food(name: str, grams: float) -> dict:
    return {
        "name": name, "grams": grams, "quantity": f"{grams}g", "calories": grams * 1.28,
        "protein_g": grams * 0.025, "carbs_g": grams * 0.28, "fat_g": 0.0,
    }


def test_growth_cap_does_not_shrink_what_was_already_eaten():
    """Quem disse que comeu 500g de arroz continua vendo 500g depois que o
    ajuste extra acrescenta outra coisa em outra refeição."""
    original = [{"id": "m1", "foods": [_food("Arroz", 100)]}, {"id": "m2", "foods": [_food("Feijão", 100)]}]
    before = [{"id": "m1", "foods": [_food("Arroz", 600)]}, {"id": "m2", "foods": [_food("Feijão", 100)]}]
    after_topup = [before[0], {"id": "m2", "foods": [_food("Feijão", 400)]}]

    capped = diet_engine.cap_meal_growth(original, after_topup, fallback_meals=before)

    assert capped[0]["foods"][0]["grams"] == 600
    assert capped[1]["foods"][0]["grams"] == 150  # o teto continua valendo pro que o top-up pôs
