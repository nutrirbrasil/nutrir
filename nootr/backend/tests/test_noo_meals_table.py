from backend.app.services.ai.gemini import _noo_meals_table


def _food(name, quantity, calories, protein=0.0, carbs=0.0, fat=0.0):
    return {
        "name": name, "quantity": quantity, "calories": calories,
        "protein_g": protein, "carbs_g": carbs, "fat_g": fat,
    }


def test_tabela_traz_o_total_calculado_da_refeicao_e_de_cada_alimento():
    meals = [{
        "name": "Almoço", "time": "12:00",
        "foods": [
            _food("Arroz branco", "290g", 371.2, 7.3, 81.4, 0.6),
            _food("Peito de Frango", "180g", 286.3, 57.6, 0.0, 4.5),
        ],
    }]

    table = _noo_meals_table(meals)

    # A soma é feita antes de arredondar, igual à tela.
    assert "- Almoço (12:00) [total: 658 kcal, P 65g, C 81g, G 5g]" in table
    assert "Arroz branco (290g) [371 kcal, P 7g, C 81g, G 1g]" in table


def test_refeicao_vazia_e_dia_sem_refeicoes():
    assert "vazia" in _noo_meals_table([{"name": "Ceia", "time": "22:00", "foods": []}])
    assert _noo_meals_table([]) == "sem refeições cadastradas"
