"""Prompt do ajuste extra do dia (gemini.suggest_day_topup): a prioridade de
proteina precisa chegar explicita pra IA. Achado ao vivo: com 14g de proteina
faltando (ovo e whey ja no teto), ela devolveu so abacate e o dia fechou 6%
abaixo da meta de proteina."""
import json

from backend.app.services.ai import gemini

_MEALS = [{"name": "Almoço", "foods": [{"name": "Arroz", "quantity": "200g"}]}]
_PREFS = {"allergies": [], "dislikes": [], "pantry": [], "notes": ""}


def _prompt_for(monkeypatch, gap_protein: float) -> str:
    seen = {}

    def fake_generate(prompt, schema):
        seen["prompt"] = prompt
        return json.dumps({"changes": []})

    monkeypatch.setattr(gemini, "_generate", fake_generate)
    gemini.suggest_day_topup(_MEALS, 20.0, gap_protein, 3.0, ["Ovo de galinha"], [], _PREFS)
    return seen["prompt"]


def test_prompt_demands_a_protein_food_when_protein_gap_is_large(monkeypatch):
    prompt = _prompt_for(monkeypatch, gap_protein=14.0)
    assert "PRIORIDADE: a lacuna de PROTEÍNA (14g)" in prompt


def test_prompt_has_no_protein_priority_for_small_protein_gap(monkeypatch):
    prompt = _prompt_for(monkeypatch, gap_protein=4.0)
    assert "PRIORIDADE" not in prompt


def test_restrictions_text_explains_the_picker_options_to_the_model():
    # "Vegetariano" solto na lista de alergias confundiria a IA: o prompt explica o que cada
    # opção do seletor do Perfil significa, e "Laticínios" inclui o zero lactose.
    from backend.app.services.ai import gemini

    text = gemini._restrictions_text({"allergies": ["Glúten", "Laticínios", "Vegetariano", "Frutos do mar"]})
    assert "Glúten" in text
    assert "zero lactose" in text
    assert "NADA de carnes" in text and "ovos" in text
    assert "exceto peixes" in text
    assert gemini._restrictions_text({"allergies": []}) == "nenhuma informada"
    assert gemini._restrictions_text({}, "nenhuma") == "nenhuma"
    assert "ovos e laticínios podem" in gemini._restrictions_text({"allergies": ["ovolactovegetariano"]})
