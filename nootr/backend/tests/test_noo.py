"""Testes do Noo, o chat do Nootr (ver routes/nootr/noo.py)."""
import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.auth import CurrentUser, get_current_user
from backend.app.data.taco import load_taco_foods
from backend.app.services import ai, diet_engine, food_matcher, repository
from backend.app.services.nutrition import scale_food


def _scaled(taco_id: int, grams: float) -> dict:
    taco = {f.id: f for f in load_taco_foods()}
    return scale_food(taco[taco_id], grams)


@pytest.fixture
def day_plan():
    meals = [
        {"id": "m1", "name": "Café da manhã", "time": "07:00", "foods": [_scaled(52, 50), _scaled(488, 100)]},
        {"id": "m2", "name": "Almoço", "time": "12:00", "foods": [_scaled(410, 150), _scaled(3, 150)]},
        {"id": "m3", "name": "Jantar", "time": "20:00", "foods": [_scaled(308, 150), _scaled(3, 150)]},
    ]
    return {
        "id": "dp-1", "diet_id": "d-1", "plan_date": "2026-07-27", "name": "Minha dieta",
        "daily_calories": 2000, "daily_protein_g": 120, "daily_carbs_g": 250, "daily_fat_g": 60,
        "meals": meals, "original_meals": [dict(m) for m in meals],
        "noo_messages_used": 0, "noo_reset_count": 0,
    }


@pytest.fixture
def client(monkeypatch, day_plan):
    monkeypatch.setattr(repository, "get_or_create_day_plan", lambda user, plan_date=None: day_plan)
    monkeypatch.setattr(repository, "get_preferences", lambda user: None)
    monkeypatch.setattr(repository, "list_noo_messages_today", lambda user: [])
    monkeypatch.setattr(repository, "insert_noo_message", lambda *a, **k: {"id": "n1"})
    monkeypatch.setattr(repository, "update_day_plan_meals", lambda user, dp, meals: {"id": dp})
    monkeypatch.setattr(repository, "insert_substitution_log", lambda *a, **k: {"id": "log"})
    monkeypatch.setattr(repository, "get_profile", lambda user: {"plan": "basic"})
    monkeypatch.setattr(repository, "delete_noo_messages_today", lambda user: None)

    def fake_record_used(user, dp_id, used):
        day_plan["noo_messages_used"] = used
        return {"id": dp_id, "noo_messages_used": used}

    def fake_reset(user, dp_id, original_meals, reset_count):
        day_plan["meals"] = original_meals
        day_plan["previous_meals"] = None
        day_plan["noo_reset_count"] = reset_count
        return dict(day_plan)

    def fake_update_already_eaten(user, dp_id, meal_ids):
        day_plan["noo_already_eaten"] = meal_ids
        return {"id": dp_id, "noo_already_eaten": meal_ids}

    def fake_reset_with_already_eaten(user, dp_id, original_meals, reset_count):
        result = fake_reset(user, dp_id, original_meals, reset_count)
        day_plan["noo_already_eaten"] = None
        return result

    monkeypatch.setattr(repository, "record_ai_use", fake_record_used)
    monkeypatch.setattr(repository, "reset_day_plan", fake_reset_with_already_eaten)
    monkeypatch.setattr(repository, "update_noo_already_eaten", fake_update_already_eaten)
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(id="u1", email="t@t.com", token="tok")
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_daily_limit_blocks_after_twenty_messages(client, day_plan):
    day_plan["noo_messages_used"] = 20
    resp = client.post("/nootr/noo", json={"text": "não comi o pão"})
    assert resp.status_code == 403
    assert "20 usos de IA" in resp.json()["detail"]


def test_last_message_of_the_day_is_accepted(client, monkeypatch, day_plan):
    day_plan["noo_messages_used"] = 19
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {"reply": "ok", "changes": [], "already_eaten": []})
    resp = client.post("/nootr/noo", json={"text": "oi"})
    assert resp.status_code == 200
    assert resp.json()["remaining"] == 0
    assert day_plan["noo_messages_used"] == 20


def test_resetting_reverts_the_diet_and_clears_the_chat(client, day_plan):
    # Simula um dia com o Noo já tendo mexido (meals != original_meals).
    day_plan["meals"] = [{"id": "m1", "name": "Café da manhã", "time": "07:00", "foods": []}]
    resp = client.delete("/nootr/noo")
    assert resp.status_code == 200
    assert day_plan["meals"] == day_plan["original_meals"]
    assert day_plan["noo_reset_count"] == 1


def test_reset_grants_a_bonus_message_capped_at_five(client, day_plan):
    for i in range(1, 7):
        resp = client.delete("/nootr/noo")
        assert resp.status_code == 200
        assert resp.json()["limit"] == 20 + min(i, 5)
    # A 6ª reiniciada não rende mais bônus, o teto já foi batido na 5ª.
    assert day_plan["noo_reset_count"] == 6


def test_reset_does_not_refund_messages_already_used(client, day_plan):
    # Reiniciar rende +1 no limite, mas não devolve mensagens já gastas,
    # senão reiniciar viraria um jeito de furar o limite diário.
    day_plan["noo_messages_used"] = 20
    resp = client.delete("/nootr/noo")
    assert resp.status_code == 200
    body = resp.json()
    assert body["limit"] == 21  # 20 + 1 de bônus
    assert body["remaining"] == 1
    assert day_plan["noo_messages_used"] == 20  # intocado


def test_applies_changes_across_several_meals(client, monkeypatch):
    # O diferencial do Noo: uma frase mexe em mais de uma refeição.
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Tirei o pão e coloquei o ovo no jantar.",
        "changes": [
            {"meal": "Café da manhã", "skipped": ["Pão de forma integral"], "added": []},
            {"meal": "Jantar", "skipped": [], "added": [{"name": "ovo", "quantity": "1 unidade"}]},
        ],
        "already_eaten": [],
    })
    resp = client.post("/nootr/noo", json={"text": "não comi o pão, vou comer um ovo no jantar"})
    assert resp.status_code == 200
    day = resp.json()["day"]
    cafe = next(m for m in day["meals"] if m["id"] == "m1")
    jantar = next(m for m in day["meals"] if m["id"] == "m3")
    # O pão continua na lista, marcado como removido (não some da tela).
    pao = next(f for f in cafe["foods"] if "Pão" in f["name"])
    assert pao["kind"] == "removed"
    assert any(f["name"].startswith("Ovo") and f["kind"] == "added" for f in jantar["foods"])
    # O dia inteiro volta, com totais antes e depois pra tela comparar.
    assert day["macros_before"]["calories"] > 0
    assert day["macros_after"]["calories"] > 0
    assert all("before" in m and "after" in m for m in day["meals"])


def test_creates_a_new_meal_when_it_doesnt_fit_any_existing_one(client, monkeypatch, day_plan):
    # "quero uma sobremesa depois da janta" não cabe em nenhuma refeição da
    # tabela (a última é o jantar): o Noo pode nomear uma refeição nova, o
    # backend cria e aplica a mudança nela, em vez de descartar em silêncio.
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Adicionei doce de leite de sobremesa depois do jantar.",
        "changes": [
            {"meal": "Ceia", "time": "21:00", "skipped": [], "added": [{"name": "doce de leite", "quantity": "2 colheres de sopa"}]},
        ],
        "already_eaten": [],
    })
    resp = client.post("/nootr/noo", json={"text": "achei muito arroz na janta, quero uma sobremesa depois"})
    assert resp.status_code == 200
    day = resp.json()["day"]
    ceia = next((m for m in day["meals"] if m["name"] == "Ceia"), None)
    assert ceia is not None
    assert ceia["time"] == "21:00"
    assert any("doce de leite" in f["name"].lower() and f["kind"] == "added" for f in ceia["foods"])
    # A refeição nova persiste junto do resto do dia ajustado.
    assert any(m["name"] == "Ceia" for m in day_plan["meals"])


def test_does_not_create_an_empty_meal_with_nothing_to_add(client, monkeypatch, day_plan):
    # Só vale criar a refeição nova se há algo de fato pra colocar nela.
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Ok.",
        "changes": [{"meal": "Ceia", "time": "21:00", "skipped": ["algo"], "added": []}],
        "already_eaten": [],
    })
    resp = client.post("/nootr/noo", json={"text": "não vou comer nada na ceia"})
    assert resp.status_code == 200
    assert resp.json()["day"] is None
    assert not any(m["name"] == "Ceia" for m in day_plan["meals"])


def test_topup_kicks_in_when_normal_rebalance_cant_close_the_gap(client, monkeypatch, day_plan):
    # Mesma rede de segurança das 3 funções manuais, agora também no Noo: se
    # o rebalanceamento normal não fechar a meta de calorias (aqui forçado
    # via tolerância zero), pede um ajuste extra à IA antes de responder.
    from backend.app.services import day_topup, diet_engine

    monkeypatch.setattr(diet_engine, "calorie_tolerance", lambda calories: 0.0)
    monkeypatch.setattr(day_topup, "_TOPUP_PROTEIN_THRESHOLD", 0.0)
    monkeypatch.setattr(ai, "suggest_day_topup", lambda pending_meals, gap_calories, gap_protein, gap_fat=0.0, near_ceiling_foods=None, protein_poor_meals=None, preferences=None: {
        "changes": [
            {"meal_name": "Jantar", "additions": [{"name": "batata doce", "quantity": "150g"}]},
        ],
    })
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Ajustei o dia.",
        "changes": [{
            "meal": "Café da manhã",
            "skipped": [f["name"] for f in day_plan["meals"][0]["foods"]],
            "added": [],
        }],
        "already_eaten": [],
    })
    resp = client.post("/nootr/noo", json={"text": "não comi nada no café"})
    assert resp.status_code == 200
    jantar = next(m for m in resp.json()["day"]["meals"] if m["name"] == "Jantar")
    assert any("batata doce" in f["name"].lower() for f in jantar["foods"])


def _force_day_gap(monkeypatch, calories: float, protein: float, fat: float = 0.0):
    from backend.app.services import day_topup, diet_engine

    real = diet_engine.apply_changes

    def wrapped(*args, **kwargs):
        result = real(*args, **kwargs)
        result["remaining_calories"] = calories
        result["remaining_protein_g"] = protein
        result["remaining_fat_g"] = fat
        return result

    monkeypatch.setattr(diet_engine, "apply_changes", wrapped)
    monkeypatch.setattr(day_topup, "try_day_topup", lambda *a, **k: None)


def _skip_cafe_pao(monkeypatch):
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Tirei o pão, o resto do dia já mantém suas metas.",
        "changes": [{"meal": "Café da manhã", "skipped": ["Pão de forma integral"], "added": []}],
        "already_eaten": [],
    })


def test_reply_admits_the_gap_when_day_still_closes_off_target(client, monkeypatch):
    # Achado ao vivo: a IA responde ANTES do motor e prometia "mantive as
    # metas" mesmo com o dia fechando ~5% de kcal e ~9% de proteína abaixo.
    _force_day_gap(monkeypatch, calories=120.0, protein=20.0)
    _skip_cafe_pao(monkeypatch)
    reply = client.post("/nootr/noo", json={"text": "não comi o pão"}).json()["reply"]
    assert "120 kcal abaixo da meta" in reply
    assert "20g de proteína abaixo da meta" in reply


def test_reply_admits_fat_gap_above_and_below_four_grams(client, monkeypatch):
    _force_day_gap(monkeypatch, calories=0.0, protein=0.0, fat=8.0)
    _skip_cafe_pao(monkeypatch)
    reply = client.post("/nootr/noo", json={"text": "não comi o pão"}).json()["reply"]
    assert "8g de gordura abaixo da meta" in reply
    _force_day_gap(monkeypatch, calories=0.0, protein=-4.0, fat=-6.0)
    reply = client.post("/nootr/noo", json={"text": "não comi o pão"}).json()["reply"]
    assert "4g de proteína acima da meta" in reply
    assert "6g de gordura acima da meta" in reply
    # 3 g de gordura fica dentro da folga de 4 g: sem aviso
    _force_day_gap(monkeypatch, calories=0.0, protein=0.0, fat=-3.0)
    reply = client.post("/nootr/noo", json={"text": "não comi o pão"}).json()["reply"]
    assert "gordura" not in reply


def test_reply_does_not_add_gap_note_when_day_closes_on_target(client, monkeypatch):
    _force_day_gap(monkeypatch, calories=3.0, protein=2.0, fat=-2.0)
    _skip_cafe_pao(monkeypatch)
    reply = client.post("/nootr/noo", json={"text": "não comi o pão"}).json()["reply"]
    assert "Só um aviso" not in reply


def test_conversation_without_changes_does_not_touch_the_day(client, monkeypatch):
    # Pergunta que não muda nada não pode gravar plano nem log.
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Ovo tem cerca de 6g de proteína por unidade.", "changes": [], "already_eaten": [],
    })
    touched = []
    monkeypatch.setattr(repository, "update_day_plan_meals", lambda *a, **k: touched.append("plan"))
    monkeypatch.setattr(repository, "insert_substitution_log", lambda *a, **k: touched.append("log"))
    resp = client.post("/nootr/noo", json={"text": "quanta proteína tem um ovo?"})
    assert resp.status_code == 200
    assert resp.json()["day"] is None
    assert touched == []


def test_ai_failure_does_not_consume_a_message(client, monkeypatch):
    # A mensagem só é gravada depois da IA responder: falha de rede não pode
    # gastar uma das 3 do dia.
    saved = []
    monkeypatch.setattr(repository, "insert_noo_message", lambda *a, **k: saved.append(a))
    def boom(*a, **k):
        raise ai.AIError("sem rede")
    monkeypatch.setattr(ai, "noo_chat", boom)
    resp = client.post("/nootr/noo", json={"text": "não comi o pão"})
    assert resp.status_code == 502
    assert saved == []


def test_allergy_barrier_blocks_what_noo_suggested(client, monkeypatch):
    monkeypatch.setattr(repository, "get_preferences", lambda user: {
        "allergies": ["amendoim"], "dislikes": [], "likes": [], "pantry": [], "notes": "",
    })
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Coloquei amendoim.",
        "changes": [{"meal": "Jantar", "skipped": [], "added": [{"name": "amendoim torrado", "quantity": "30g"}]}],
        "already_eaten": [],
    })
    resp = client.post("/nootr/noo", json={"text": "quero algo a mais no jantar"})
    assert resp.status_code == 200
    jantar = next(m for m in resp.json()["day"]["meals"] if m["id"] == "m3")
    assert not any("mendoim" in f["name"] for f in jantar["foods"])


def test_allergy_barrier_catches_allergen_lost_in_generic_match(client, monkeypatch):
    # Achado testando ao vivo: o Noo propõe um item cujo NOME já denuncia o
    # alérgeno ("cobertura de chocolate COM LEITE"), mas o matcher casa isso
    # com o item comum genérico "Chocolate" (_COMMON_FOODS), que não é
    # tratado como lactose por padrão (chocolate puro não tem leite, só
    # ESSE item específico tem, segundo o próprio Noo). Checar só o
    # alimento casado deixava passar; a pessoa nunca mencionou "chocolate"
    # nem "leite" na própria mensagem, então a exceção user_named_it também
    # não se aplica (ver noo._resolve_added).
    monkeypatch.setattr(repository, "get_preferences", lambda user: {
        "allergies": ["lactose"], "dislikes": [], "likes": [], "pantry": [], "notes": "",
    })
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Coloquei uma cobertura de chocolate.",
        "changes": [{
            "meal": "Jantar", "skipped": [],
            "added": [{"name": "cobertura de chocolate com leite", "quantity": "1 fatia"}],
        }],
        "already_eaten": [],
    })
    resp = client.post("/nootr/noo", json={"text": "quero algo doce a mais no jantar"})
    assert resp.status_code == 200
    body = resp.json()
    jantar = next(m for m in body["day"]["meals"] if m["id"] == "m3")
    assert not any("chocolate" in f["name"].lower() for f in jantar["foods"])
    assert "bate com uma alergia" in body["reply"].lower()


def test_allergy_exception_recognizes_nickname_the_ai_normalized_away(client, monkeypatch):
    # Achado testando ao vivo: a pessoa disse "pão cacetinho" (apelido), mas
    # a IA devolveu o item já normalizado pro nome "oficial" ("pão francês")
    # em `added`. Nem `item["name"]` nem `match.name` continham "cacetinho",
    # então a checagem antiga (`user_named_it` por palavra em comum) não
    # reconhecia que a PRÓPRIA pessoa tinha nomeado esse alimento, e ele era
    # bloqueado por alergia a glúten mesmo tendo sido pedido explicitamente.
    monkeypatch.setattr(repository, "get_preferences", lambda user: {
        "allergies": ["glúten"], "dislikes": [], "likes": [], "pantry": [], "notes": "",
    })
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Registrei o pão francês no seu café da manhã.",
        "changes": [{"meal": "Café da manhã", "skipped": [], "added": [{"name": "pão francês", "quantity": "1 unidade"}]}],
        "already_eaten": [],
    })
    resp = client.post("/nootr/noo", json={"text": "comi um pão cacetinho no café, além do que já estava"})
    assert resp.status_code == 200
    body = resp.json()
    cafe = next(m for m in body["day"]["meals"] if m["id"] == "m1")
    assert any("frances" in food_matcher.normalize(f["name"]) for f in cafe["foods"])
    assert "bate com uma alergia" not in body["reply"].lower()


def test_blank_quantity_asks_instead_of_guessing(client, monkeypatch):
    # O Noo não sabe que quantidade de "kingcrab" a pessoa comeu e deixou
    # "quantity" vazio (ver regra do prompt): não aplica nada agora, só
    # devolve a pergunta na reply, sem tocar o dia nem chamar a IA de
    # estimativa nutricional (não faz sentido buscar macros sem saber gramas).
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Que quantidade de kingcrab você comeu?",
        "changes": [{"meal": "Jantar", "skipped": [], "added": [{"name": "kingcrab", "quantity": ""}]}],
        "already_eaten": [],
    })
    called = []
    monkeypatch.setattr(ai, "estimate_unknown_food", lambda name: called.append(name) or None)
    resp = client.post("/nootr/noo", json={"text": "comi kingcrab no jantar"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["day"] is None
    assert "kingcrab" in body["reply"].lower()
    assert called == []


def test_unknown_food_uses_ai_nutrition_estimate(client, monkeypatch, day_plan):
    # "kingcrab" não existe na TACO/extra/lista de comuns (cai em
    # source == "estimate" no food_matcher): a IA de estimativa nutricional é
    # quem dá os macros reais, não o placeholder genérico de 500kcal.
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Adicionei 150g de kingcrab no jantar.",
        "changes": [{"meal": "Jantar", "skipped": [], "added": [{"name": "kingcrab", "quantity": "150g"}]}],
        "already_eaten": [],
    })
    monkeypatch.setattr(ai, "estimate_unknown_food", lambda name: {
        "kcal_100g": 90.0, "protein_100g": 19.0, "carbs_100g": 0.0, "fat_100g": 1.5,
    })
    resp = client.post("/nootr/noo", json={"text": "comi 150g de kingcrab no jantar"})
    assert resp.status_code == 200
    jantar = next(m for m in resp.json()["day"]["meals"] if m["id"] == "m3")
    kingcrab = next(f for f in jantar["foods"] if "kingcrab" in f["name"].lower())
    assert kingcrab["calories"] == pytest.approx(135.0, abs=0.5)  # 90kcal/100g * 150g


def test_unknown_food_unrecognized_by_ai_asks_to_register_manually(client, monkeypatch, day_plan):
    # Nem a busca determinística nem a IA de estimativa reconheceram o
    # alimento: não aplica um chute generico, avisa pra cadastrar em Meus
    # Alimentos em vez de silenciar.
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Adicionei o item no jantar.",
        "changes": [{"meal": "Jantar", "skipped": [], "added": [{"name": "xyzalimento123", "quantity": "100g"}]}],
        "already_eaten": [],
    })
    monkeypatch.setattr(ai, "estimate_unknown_food", lambda name: None)
    resp = client.post("/nootr/noo", json={"text": "comi 100g de xyzalimento123 no jantar"})
    assert resp.status_code == 200
    body = resp.json()
    assert "xyzalimento123" in body["reply"]
    assert "Meus Alimentos" in body["reply"]
    jantar = next(m for m in (body["day"] or {"meals": day_plan["meals"]})["meals"] if m["id"] == "m3")
    assert not any("xyzalimento123" in f["name"].lower() for f in jantar["foods"])


def _audio_post(client, content_type="audio/webm;codecs=opus", data=b"fake-audio-bytes"):
    return client.post("/nootr/noo/audio", files={"file": ("audio.webm", data, content_type)})


def _answer(monkeypatch, reply, changes):
    from backend.app.services import ai
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {"reply": reply, "changes": changes, "already_eaten": []})


def test_pending_quantity_never_claims_something_changed(client, monkeypatch, day_plan):
    meal = day_plan["meals"][0]["name"]
    _answer(monkeypatch, "Troquei o seu café. Quanto de hambúrguer?", [{
        "meal": meal, "time": "", "skipped": [], "added": [{"name": "hambúrguer", "quantity": "", "grams": None}],
    }])
    reply = client.post("/nootr/noo", json={"text": "comi hambúrguer no café"}).json()["reply"]
    assert "Troquei" not in reply
    assert "hambúrguer" in reply and "não alterei nada" in reply.lower()


def test_unknown_food_alone_does_not_say_it_was_registered(client, monkeypatch, day_plan):
    from backend.app.services import ai
    monkeypatch.setattr(ai, "estimate_unknown_food", lambda name: None)
    meal = day_plan["meals"][0]["name"]
    _answer(monkeypatch, "Registrei o xurupito no seu café.", [{
        "meal": meal, "time": "", "skipped": [], "added": [{"name": "xurupito", "quantity": "100g", "grams": 100}],
    }])
    reply = client.post("/nootr/noo", json={"text": "comi 100g de xurupito no café"}).json()["reply"]
    assert reply.startswith("Ainda não mudei")


def test_unknown_measure_uses_the_weight_the_ai_converted(client, monkeypatch, day_plan):
    meal = day_plan["meals"][0]["name"]
    _answer(monkeypatch, "Ok.", [{
        "meal": meal, "time": "", "skipped": [],
        "added": [{"name": "azeite de oliva", "quantity": "um bocadinho", "grams": 4}],
    }])
    body = client.post("/nootr/noo", json={"text": "pus um bocadinho de azeite de oliva a mais no café"}).json()
    foods = [f for m in body["day"]["meals"] for f in m["foods"] if "Azeite" in f["name"]]
    assert foods and foods[0]["grams"] == 4


def test_declared_quantity_survives_later_turns(client, monkeypatch, day_plan):
    """O que a pessoa disse que vai comer não encolhe quando ela muda outra
    refeição depois."""
    from backend.app.services import repository
    monkeypatch.setattr(
        repository, "update_day_plan_meals",
        lambda user, dp_id, meals, previous_meals=None: day_plan.update(meals=meals) or {"meals": meals},
    )
    first, second = day_plan["meals"][0], day_plan["meals"][1]
    _answer(monkeypatch, "Ok.", [{
        "meal": first["name"], "time": "", "skipped": [f["name"] for f in first["foods"]],
        "added": [{"name": "arroz branco cozido", "quantity": "400g", "grams": 400}],
    }])
    assert client.post("/nootr/noo", json={"text": "comi 400g de arroz no café"}).status_code == 200
    _answer(monkeypatch, "Ok.", [{
        "meal": second["name"], "time": "", "skipped": [],
        "added": [{"name": "pizza", "quantity": "3 fatias", "grams": 300}],
    }])
    assert client.post("/nootr/noo", json={"text": "comi 3 fatias de pizza a mais no almoço"}).status_code == 200
    rice = next(f for m in day_plan["meals"] if m["id"] == first["id"] for f in m["foods"])
    assert rice["grams"] == 400


def test_restore_brings_back_the_planned_meal(client, monkeypatch, day_plan):
    import copy
    from backend.app.services import repository
    day_plan["original_meals"] = copy.deepcopy(day_plan["meals"])
    monkeypatch.setattr(
        repository, "update_day_plan_meals",
        lambda user, dp_id, meals, previous_meals=None: day_plan.update(meals=meals) or {"meals": meals},
    )
    meal = day_plan["meals"][1]
    planned = {f["name"]: f["grams"] for f in meal["foods"]}
    _answer(monkeypatch, "Ok.", [{
        "meal": meal["name"], "time": "", "skipped": list(planned),
        "added": [{"name": "pizza", "quantity": "2 fatias", "grams": 200}],
    }])
    client.post("/nootr/noo", json={"text": "comi 2 fatias de pizza no lugar do almoço"})
    _answer(monkeypatch, "Voltei ao planejado.", [{
        "meal": meal["name"], "time": "", "skipped": [], "added": [], "restore": True,
    }])
    client.post("/nootr/noo", json={"text": "desfaz o almoço"})
    now = next(m for m in day_plan["meals"] if m["id"] == meal["id"])
    assert {f["name"]: f["grams"] for f in now["foods"]} == planned


def test_correction_replaces_the_previous_extra(client, monkeypatch, day_plan):
    """"Foram só 2 a mais" soma sobre o planejado, não apaga o planejado."""
    import copy
    from backend.app.services import repository
    day_plan["original_meals"] = copy.deepcopy(day_plan["meals"])
    monkeypatch.setattr(
        repository, "update_day_plan_meals",
        lambda user, dp_id, meals, previous_meals=None: day_plan.update(meals=meals) or {"meals": meals},
    )
    meal = day_plan["meals"][1]
    name = meal["foods"][0]["name"]
    planned = meal["foods"][0]["grams"]

    def add(grams, restore):
        _answer(monkeypatch, "Ok.", [{
            "meal": meal["name"], "time": "", "skipped": [], "restore": restore,
            "added": [{"name": name, "quantity": f"{grams}g", "grams": grams}],
        }])

    add(100, False)
    client.post("/nootr/noo", json={"text": "comi 100g a mais no almoço"})
    add(40, True)
    client.post("/nootr/noo", json={"text": "errei, foram só 40g a mais"})
    now = next(m for m in day_plan["meals"] if m["id"] == meal["id"])
    assert next(f for f in now["foods"] if f["name"] == name)["grams"] == planned + 40


def test_allergen_the_person_ate_is_registered_with_a_warning(client, monkeypatch, day_plan):
    from backend.app.services import repository
    monkeypatch.setattr(repository, "get_preferences", lambda user: {"allergies": ["Amendoim"]})
    meal = day_plan["meals"][0]["name"]
    _answer(monkeypatch, "Anotado.", [{
        "meal": meal, "time": "", "skipped": [], "added": [{"name": "paçoca", "quantity": "30g", "grams": 30}],
    }])
    body = client.post("/nootr/noo", json={"text": "comi 30g de paçoca a mais no café"}).json()
    assert "alergia" in body["reply"]
    assert any("ocao" in food_matcher.normalize(f["name"]) or "acoca" in food_matcher.normalize(f["name"])
               for m in body["day"]["meals"] for f in m["foods"])


def test_unresolved_food_blocks_only_its_own_meal_not_others(client, monkeypatch, day_plan):
    # Café da manhã (troca com quantidades certas) deve aplicar normal; o
    # Almoço (item não reconhecido) fica intocado até cadastrar, mas isso não
    # pode contaminar a refeição do café, que não tem nada a ver com o item
    # desconhecido.
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Ajustei seu dia e adicionei o Rei Alberto no almoço.",
        "changes": [
            {
                "meal": "Café da manhã",
                "skipped": ["Pão de forma integral", "Ovo de galinha"],
                "added": [{"name": "leite", "quantity": "1 copo"}],
            },
            {
                "meal": "Almoço",
                "skipped": [],
                "added": [{"name": "Rei Alberto", "quantity": "1 porção"}],
            },
        ],
        "already_eaten": [],
    })
    monkeypatch.setattr(ai, "estimate_unknown_food", lambda name: None)
    resp = client.post("/nootr/noo", json={"text": "café da manhã tomei leite, almoço comi um Rei Alberto de sobremesa"})
    assert resp.status_code == 200
    body = resp.json()
    assert "Almoço" in body["reply"]
    assert "Rei Alberto" in body["reply"]
    assert "Meus Alimentos" in body["reply"]

    cafe = next(m for m in body["day"]["meals"] if m["id"] == "m1")
    by_name = {f["name"].lower(): f["kind"] for f in cafe["foods"]}
    assert by_name["ovo de galinha"] == "removed"
    assert any(kind == "added" and "leite" in name for name, kind in by_name.items())

    # O dia pode reajustar Almoço por tabela (ex: day_topup cobrindo a
    # proteína/caloria que sumiu do café), isso é esperado. O que não pode
    # acontecer de jeito nenhum é "Rei Alberto" ser aplicado de qualquer
    # forma, mesmo indiretamente.
    almoco = next(m for m in body["day"]["meals"] if m["id"] == "m2")
    assert not any("rei alberto" in f["name"].lower() for f in almoco["foods"])


def test_audio_transcript_follows_the_same_path_as_typed_text(client, monkeypatch, day_plan):
    monkeypatch.setattr(repository, "get_profile", lambda user: {"plan": "pro"})
    monkeypatch.setattr(ai, "transcribe_audio", lambda audio, mime: "não comi o pão do café")
    seen = {}

    def fake_chat(history, *a, **k):
        seen["last"] = history[-1]["text"]
        return {
            "reply": "Beleza, tirei o pão.",
            "changes": [{"meal": "Café da manhã", "skipped": ["Pão francês"], "added": []}],
            "already_eaten": [],
        }

    monkeypatch.setattr(ai, "noo_chat", fake_chat)
    resp = _audio_post(client)
    assert resp.status_code == 200
    body = resp.json()
    # A transcrição é o que vira a mensagem da pessoa, e volta pro chat mostrar.
    assert body["transcript"] == "não comi o pão do café"
    assert seen["last"] == "não comi o pão do café"
    assert body["day"] is not None
    # Consome uma mensagem do dia igual a uma digitada.
    assert day_plan["noo_messages_used"] == 1


def test_audio_is_saved_with_the_message_so_it_can_be_replayed(client, monkeypatch):
    # A pessoa precisa conseguir reouvir o próprio áudio na conversa (e
    # conferir contra a transcrição), então ele é gravado junto da mensagem.
    monkeypatch.setattr(repository, "get_profile", lambda user: {"plan": "pro"})
    monkeypatch.setattr(ai, "transcribe_audio", lambda audio, mime: "comi uma banana")
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Anotado.", "changes": [], "already_eaten": [],
    })
    saved = []
    monkeypatch.setattr(
        repository, "insert_noo_message",
        lambda user, role, text, changes=None, audio=None: saved.append((role, text, audio)) or {"id": "n1"},
    )
    resp = _audio_post(client, data=b"bytes-do-audio")
    assert resp.status_code == 200
    body = resp.json()
    assert body["audio"].startswith("data:audio/webm;base64,")
    # A mensagem da pessoa guarda o áudio; a resposta do Noo não tem áudio.
    user_msg = next(s for s in saved if s[0] == "user")
    assert user_msg[1] == "comi uma banana"
    assert user_msg[2] == body["audio"]
    assert all(s[2] is None for s in saved if s[0] == "assistant")


def test_typed_message_has_no_audio(client, monkeypatch):
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Anotado.", "changes": [], "already_eaten": [],
    })
    saved = []
    monkeypatch.setattr(
        repository, "insert_noo_message",
        lambda user, role, text, changes=None, audio=None: saved.append(audio) or {"id": "n1"},
    )
    resp = client.post("/nootr/noo", json={"text": "comi uma banana"})
    assert resp.status_code == 200
    assert saved and all(a is None for a in saved)


def test_audio_rejects_unsupported_format(client, monkeypatch):
    monkeypatch.setattr(repository, "get_profile", lambda user: {"plan": "pro"})
    resp = _audio_post(client, content_type="application/pdf")
    assert resp.status_code == 400


def test_audio_over_the_daily_limit_does_not_pay_for_a_transcription(client, monkeypatch, day_plan):
    # Transcrever é uma chamada de IA à parte: se o turno vai ser recusado
    # por limite de qualquer jeito, ela não pode nem acontecer.
    monkeypatch.setattr(repository, "get_profile", lambda user: {"plan": "pro"})
    day_plan["noo_messages_used"] = 20
    called = []
    monkeypatch.setattr(ai, "transcribe_audio", lambda audio, mime: called.append(mime) or "oi")
    resp = _audio_post(client)
    assert resp.status_code == 403
    assert called == []


def test_audio_that_could_not_be_understood_does_not_consume_a_message(client, monkeypatch, day_plan):
    monkeypatch.setattr(repository, "get_profile", lambda user: {"plan": "pro"})
    monkeypatch.setattr(ai, "transcribe_audio", lambda audio, mime: "   ")
    resp = _audio_post(client)
    assert resp.status_code == 422
    assert day_plan["noo_messages_used"] == 0


def test_pending_quantity_does_not_remove_the_old_food_yet(client, monkeypatch, day_plan):
    # "Café da manhã comi só um pão com geleia": é uma troca (tira o cardápio
    # original, poe pão+geleia no lugar), mas a quantidade não veio. Nada
    # pode acontecer ainda, nem tirar o que ja estava la, senao o dia fica
    # desregulado duas vezes (uma agora, outra quando a quantidade chegar).
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Quantas fatias de pão e quanto de geleia você comeu?",
        "changes": [{
            "meal": "Café da manhã",
            "skipped": ["Pão de forma integral", "Ovo de galinha"],
            "added": [{"name": "pão com geleia", "quantity": ""}],
        }],
        "already_eaten": [],
    })
    resp = client.post("/nootr/noo", json={"text": "café da manhã comi só um pão com geleia"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["day"] is None
    assert "quant" in body["reply"].lower()
    # A refeição continua intacta, nada foi removido.
    cafe = next(m for m in day_plan["meals"] if m["id"] == "m1")
    assert len(cafe["foods"]) == 2


def test_answering_the_quantity_applies_the_full_swap_at_once(client, monkeypatch, day_plan):
    # Quando a IA devolve o skipped de novo JUNTO com o added já com
    # quantidade (regra 12 do prompt), a troca completa é aplicada numa
    # tacada só.
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Beleza, troquei o café da manhã pelo pão com geleia.",
        "changes": [{
            "meal": "Café da manhã",
            "skipped": ["Pão de forma integral", "Ovo de galinha"],
            "added": [
                {"name": "pão de forma", "quantity": "2 fatias"},
                {"name": "geleia", "quantity": "1 colher de sopa"},
            ],
        }],
        "already_eaten": [],
    })
    resp = client.post("/nootr/noo", json={"text": "2 fatias de pão e 1 colher de geleia"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["day"] is not None
    cafe = next(m for m in body["day"]["meals"] if m["id"] == "m1")
    # build_day_view mostra o antes/depois: o alimento antigo aparece marcado
    # "removed" (é assim que a tela risca em vermelho), não some da lista.
    by_name = {f["name"].lower(): f["kind"] for f in cafe["foods"]}
    assert by_name["ovo de galinha"] == "removed"
    assert by_name["pão de forma integral"] == "removed"
    assert any(kind == "added" and "pão" in name for name, kind in by_name.items())


def test_pending_quantity_in_one_meal_blocks_other_complete_meals_too(client, monkeypatch, day_plan):
    # Achado testando ao vivo: "não comi o pão do café e na janta vou comer
    # pizza" (pizza sem quantidade) aplicava o café na hora (skip completo,
    # sem "added") e só deixava o jantar pendente. A pessoa espera que NADA
    # mude até responder a quantidade da pizza, a mensagem inteira é uma
    # troca só (ver regra 12 do prompt), não duas trocas independentes.
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Quantas fatias de pizza e qual o sabor, pra eu ajustar tudo junto?",
        "changes": [
            {"meal": "Café da manhã", "skipped": ["Pão de forma integral"], "added": []},
            {"meal": "Jantar", "skipped": [], "added": [{"name": "pizza", "quantity": ""}]},
        ],
        "already_eaten": [],
    })
    resp = client.post("/nootr/noo", json={"text": "não comi o pão do café e na janta vou comer pizza"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["day"] is None
    assert "quant" in body["reply"].lower() or "fatia" in body["reply"].lower()
    # Nenhuma das duas refeições foi tocada, nem a que já estava completa.
    cafe = next(m for m in day_plan["meals"] if m["id"] == "m1")
    assert len(cafe["foods"]) == 2
    assert any(f["name"] == "Pão de forma integral" for f in cafe["foods"])


# ---------- Adição grande e ambígua (substituiu a refeição ou foi além dela?) ----------


def _fake_pizza_match(calories: float):
    # taco_id=None + source="common": resolve_food monta um alimento próprio
    # com essas macros direto, sem depender de um id real existir na TACO.
    return lambda *a, **k: food_matcher.MatchResult(
        name="Pizza", calories=calories, protein_g=40.0, carbs_g=120.0, fat_g=35.0,
        grams=800.0, source="common", confidence="alta", taco_id=None,
    )


def test_big_addition_without_skip_asks_before_applying(client, monkeypatch, day_plan):
    # Achado real: "vou comer pizza no jantar" sem tirar nada do jantar
    # planejado, a IA tratou como pura adição (skipped vazio), mas a pizza
    # sozinha já passava a caloria do jantar inteiro. A pessoa quis dizer que
    # a pizza FOI o jantar, não que comeu os dois.
    monkeypatch.setattr(food_matcher, "find_food", _fake_pizza_match(1000.0))
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Beleza, adicionei a pizza no seu jantar.",
        "changes": [{"meal": "Jantar", "skipped": [], "added": [{"name": "pizza", "quantity": "4 fatias"}]}],
        "already_eaten": [],
    })
    resp = client.post("/nootr/noo", json={"text": "vou comer 4 fatias de pizza no jantar"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["day"] is None
    assert "lugar" in body["reply"].lower() or "substitu" in body["reply"].lower()
    jantar = next(m for m in day_plan["meals"] if m["id"] == "m3")
    assert len(jantar["foods"]) == 2  # intacto, nada aplicado ainda


def test_big_addition_applies_when_message_says_besides(client, monkeypatch, day_plan):
    # "também"/"além" já desambigua: a pessoa quis dizer os dois, aplica
    # normalmente sem perguntar.
    monkeypatch.setattr(food_matcher, "find_food", _fake_pizza_match(1000.0))
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Beleza, adicionei a pizza além do seu jantar.",
        "changes": [{"meal": "Jantar", "skipped": [], "added": [{"name": "pizza", "quantity": "4 fatias"}]}],
        "already_eaten": [],
    })
    resp = client.post("/nootr/noo", json={"text": "vou comer 4 fatias de pizza também no jantar, além do que já ia comer"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["day"] is not None
    jantar = next(m for m in body["day"]["meals"] if m["id"] == "m3")
    assert any(f["kind"] == "added" and "pizza" in f["name"].lower() for f in jantar["foods"])


def test_big_addition_applies_when_message_says_instead(client, monkeypatch, day_plan):
    # "no lugar"/"em vez" também desambigua (o oposto: é substituição).
    monkeypatch.setattr(food_matcher, "find_food", _fake_pizza_match(1000.0))
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Beleza, coloquei a pizza no lugar do seu jantar.",
        "changes": [{
            "meal": "Jantar",
            "skipped": ["Pescada, filé, frito", "Arroz, tipo 1, cozido"],
            "added": [{"name": "pizza", "quantity": "4 fatias"}],
        }],
        "already_eaten": [],
    })
    resp = client.post("/nootr/noo", json={"text": "vou comer 4 fatias de pizza no lugar do jantar"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["day"] is not None


def test_small_addition_without_skip_does_not_ask(client, monkeypatch, day_plan):
    # Um extra pequeno (bem abaixo de 70% da refeição) não é ambíguo, aplica
    # direto sem perguntar, como sempre funcionou.
    monkeypatch.setattr(food_matcher, "find_food", _fake_pizza_match(60.0))
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Beleza, adicionei a banana no seu jantar.",
        "changes": [{"meal": "Jantar", "skipped": [], "added": [{"name": "banana", "quantity": "1 unidade"}]}],
        "already_eaten": [],
    })
    resp = client.post("/nootr/noo", json={"text": "comi uma banana a mais no jantar"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["day"] is not None


def test_big_addition_with_explicit_skip_does_not_ask(client, monkeypatch, day_plan):
    # Se a IA já mandou "skipped" preenchido, já é uma troca clara (não uma
    # pura adição), não precisa perguntar de novo.
    monkeypatch.setattr(food_matcher, "find_food", _fake_pizza_match(1000.0))
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Beleza, troquei seu jantar pela pizza.",
        "changes": [{
            "meal": "Jantar",
            "skipped": ["Pescada, filé, frito", "Arroz, tipo 1, cozido"],
            "added": [{"name": "pizza", "quantity": "4 fatias"}],
        }],
        "already_eaten": [],
    })
    resp = client.post("/nootr/noo", json={"text": "troquei o jantar por 4 fatias de pizza"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["day"] is not None


def test_can_directly_edit_a_meal_already_marked_as_eaten(client, monkeypatch, day_plan):
    # Achado testando ao vivo: uma refeição "travada" (já confirmada como
    # comida, ver noo_already_eaten) só deveria impedir o motor de
    # REDISTRIBUIR a quantidade dela automaticamente quando outras refeições
    # mudam, nunca impedir a pessoa de corrigir/detalhar o que ela realmente
    # comeu ali. O backend já suportava isso (não bloqueia "changes" mirando
    # uma refeição travada, ver stored_eaten_ids em _run_turn), esse teste
    # trava esse contrato pra não regredir.
    day_plan["noo_already_eaten"] = ["m1"]  # café já confirmado
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Entendi, ajustei o café da manhã pra refletir o que você realmente comeu.",
        "changes": [{
            "meal": "Café da manhã",
            "skipped": ["Pão de forma integral", "Ovo de galinha"],
            "added": [{"name": "pão francês", "quantity": "1 unidade"}],
        }],
        "already_eaten": [],
    })
    resp = client.post("/nootr/noo", json={"text": "na verdade comi só um pão francês no café"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["day"] is not None
    cafe = next(m for m in body["day"]["meals"] if m["id"] == "m1")
    kinds = [f["kind"] for f in cafe["foods"]]
    assert "removed" in kinds
    assert "added" in kinds


# ---------- Checklist inicial: "quais refeições você já fez hoje" ----------


def test_get_conversation_reports_unasked_when_nothing_stored_yet(client):
    # `None` sinaliza pro front mostrar o checklist inicial (ver
    # components/NooChat.tsx); ainda não existe nenhuma resposta hoje.
    resp = client.get("/nootr/noo")
    assert resp.status_code == 200
    assert resp.json()["already_eaten_ids"] is None


def test_already_eaten_endpoint_stores_the_checklist_answer(client, day_plan):
    resp = client.put("/nootr/noo/already-eaten", json={"meal_ids": ["m1"]})
    assert resp.status_code == 200
    assert resp.json()["already_eaten_ids"] == ["m1"]
    assert day_plan["noo_already_eaten"] == ["m1"]

    # `[]` explícito (ninguém marcado) já conta como "perguntado".
    resp_get = client.get("/nootr/noo")
    assert resp_get.json()["already_eaten_ids"] == ["m1"]


def test_already_eaten_endpoint_merges_instead_of_replacing(client, day_plan):
    day_plan["noo_already_eaten"] = ["m1"]
    resp = client.put("/nootr/noo/already-eaten", json={"meal_ids": ["m2"]})
    assert sorted(resp.json()["already_eaten_ids"]) == ["m1", "m2"]


def test_already_eaten_endpoint_ignores_unknown_meal_ids(client):
    resp = client.put("/nootr/noo/already-eaten", json={"meal_ids": ["m1", "refeicao-que-nao-existe"]})
    assert resp.json()["already_eaten_ids"] == ["m1"]


def test_run_turn_informs_the_ai_which_meals_are_already_confirmed(client, monkeypatch, day_plan):
    # A checklist (ou um turno anterior) já travou o café; o Noo precisa saber
    # disso pra não sugerir mexer nele nem perguntar de novo se já comeu.
    day_plan["noo_already_eaten"] = ["m1"]
    seen = {}

    def fake_chat(history, meals, targets, current, prefs, already_eaten_names=None):
        seen["already_eaten_names"] = already_eaten_names
        return {"reply": "ok", "changes": [], "already_eaten": []}

    monkeypatch.setattr(ai, "noo_chat", fake_chat)
    resp = client.post("/nootr/noo", json={"text": "oi"})
    assert resp.status_code == 200
    assert seen["already_eaten_names"] == ["Café da manhã"]


def test_run_turn_keeps_a_previously_confirmed_meal_locked_across_turns(client, monkeypatch, day_plan):
    # Achado real: `already_eaten` antigamente só valia DENTRO do turno atual
    # (o que a IA devolvia nesta mensagem), então uma refeição confirmada num
    # turno anterior (ou pela checklist) podia ser reajustada de novo num
    # turno seguinte que nem repetisse a confirmação. O café foi confirmado
    # ANTES desta mensagem (checklist), e a IA desta mensagem não menciona
    # nada em `already_eaten`: mesmo assim o café não pode ser tocado.
    day_plan["noo_already_eaten"] = ["m1"]
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Tirei o arroz do jantar.",
        "changes": [{"meal": "Jantar", "skipped": ["Arroz, tipo 1, cozido"], "added": []}],
        "already_eaten": [],
    })
    resp = client.post("/nootr/noo", json={"text": "não vou comer o arroz do jantar"})
    assert resp.status_code == 200
    body = resp.json()
    cafe = next(m for m in body["day"]["meals"] if m["id"] == "m1")
    assert all(f["kind"] is None for f in cafe["foods"])


def test_run_turn_persists_new_already_eaten_meals_learned_from_the_message(client, monkeypatch, day_plan):
    # O inverso do teste acima: quando a pessoa fala algo novo na conversa
    # ("já almocei"), isso precisa ATUALIZAR o conhecimento acumulado, não só
    # valer pra esta mensagem (ver a clarificação do usuário: reabrir o Noo
    # mais tarde no mesmo dia e contar algo novo precisa mesmo atualizar).
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Beleza, anotei que você já almoçou.",
        "changes": [],
        "already_eaten": ["Almoço"],
    })
    resp = client.post("/nootr/noo", json={"text": "já almocei"})
    assert resp.status_code == 200
    assert day_plan["noo_already_eaten"] == ["m2"]


def _fallback_result(day_plan, protein_gap: float, calorie_gap: float = 0.0) -> dict:
    from backend.app.services import diet_engine

    meals = day_plan["meals"]
    cur = diet_engine.day_macros(meals)
    return {
        "can_top_up": True, "adjusted_meals": meals, "adjustable_meal_ids": ["m1", "m2", "m3"],
        "targets": {
            "calories": cur["calories"] + calorie_gap, "protein_g": cur["protein_g"] + protein_gap,
            "fat_g": cur["fat_g"], "carbs_g": cur["carbs_g"],
        },
        "remaining_calories": calorie_gap, "remaining_protein_g": protein_gap, "remaining_fat_g": 0,
    }


_USER = CurrentUser(id="u1", email="t@t.com", token="tok")


def test_closing_covers_a_protein_gap_without_leaving_calories_or_fat_off(client, day_plan):
    # Achado ao vivo: pizza no lugar do jantar deixou 14g de proteina faltando
    # e a IA do ajuste extra so sugeriu abacate. O passo deterministico fecha.
    from backend.app.services import day_topup

    result = _fallback_result(day_plan, protein_gap=20.0, calorie_gap=150.0)
    day_topup._close_with_additions(result, _USER, day_plan["original_meals"])
    assert abs(result["remaining_protein_g"]) <= 2
    assert abs(result["remaining_calories"]) <= 10
    assert abs(result["remaining_fat_g"]) <= diet_engine.FAT_TOLERANCE_G


def test_closing_does_nothing_inside_the_tolerance(client, day_plan):
    from backend.app.services import day_topup

    result = _fallback_result(day_plan, protein_gap=2.0)
    before = result["adjusted_meals"]
    day_topup._close_with_additions(result, _USER, day_plan["original_meals"])
    assert result["adjusted_meals"] == before
    assert "topup_applied" not in result


def test_closing_a_protein_gap_respects_allergies(client, day_plan, monkeypatch):
    from backend.app.services import day_topup

    monkeypatch.setattr(repository, "get_preferences", lambda user: {
        "allergies": ["frango"], "dislikes": [], "likes": [], "pantry": [], "notes": "",
    })
    result = _fallback_result(day_plan, protein_gap=20.0, calorie_gap=150.0)
    day_topup._close_with_additions(result, _USER, day_plan["original_meals"])
    added = [a.lower() for t in result.get("topup_applied", []) for a in t["additions"]]
    assert not any("frango" in a for a in added)


def _ovo_total_after(client, monkeypatch, text: str) -> float:
    # Este teste é sobre SOMAR ou SUBSTITUIR a porção, não sobre fechar macros:
    # as metas de proteína/gordura da fixture não batem com a dieta dela, e o
    # ajuste extra do dia (tolerância de 2g, alimento de reforço) reescalaria o
    # ovo pra tentar fechá-las.
    from backend.app.services import day_topup
    monkeypatch.setattr(day_topup, "try_day_topup", lambda *a, **k: None)
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Anotei.",
        "changes": [{"meal": "Café da manhã", "skipped": ["Pão de forma integral"],
                     "added": [{"name": "ovo", "quantity": "60g"}]}],
        "already_eaten": [],
    })
    day = client.post("/nootr/noo", json={"text": text}).json()["day"]
    cafe = next(m for m in day["meals"] if m["id"] == "m1")
    ovos = [f for f in cafe["foods"] if f["name"].startswith("Ovo") and f["kind"] != "removed"]
    assert len(ovos) == 1
    return ovos[0]["grams"]


def test_only_word_replaces_the_planned_portion_instead_of_summing(client, monkeypatch):
    # Achado ao vivo: "apenas café com 120ml de leite" virou 320ml (200ml
    # planejados + 120ml), porque a IA devolvia o leite só em `added`.
    assert _ovo_total_after(client, monkeypatch, "não comi o pão, apenas 60g de ovo no café") == 60.0


def test_without_only_word_the_added_portion_still_sums(client, monkeypatch):
    # "comi mais um ovo" continua somando ao que já estava planejado.
    assert _ovo_total_after(client, monkeypatch, "não comi o pão, comi mais 60g de ovo no café") == 160.0


def test_saying_what_she_ate_replaces_the_planned_portion_even_without_only_word(client, monkeypatch):
    # "comi 60g de ovo no café" é o total de ovo da refeição, não 60g a mais.
    assert _ovo_total_after(client, monkeypatch, "não comi o pão, comi 60g de ovo no café") == 60.0
    assert _ovo_total_after(client, monkeypatch, "não comi o pão, comi também 60g de ovo no café") == 160.0


def _cafe(resp):
    return next(m for m in resp.json()["day"]["meals"] if m["id"] == "m1")


def test_skipped_name_echoing_the_table_quantity_still_removes_the_food(client, monkeypatch, day_plan):
    # Achado: o Noo disse que tirou pão, ovo e whey do café, mas os itens
    # continuaram. A IA devolveu o nome junto da quantidade da tabela
    # ("Pão de forma integral (2 fatias (50g))"), que não era igual ao do plano.
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Tirei o pão e o ovo do café.",
        "changes": [{
            "meal": "Café da manhã",
            "skipped": ["Pão de forma integral (1 unidade (50g))", "Ovo de galinha (100g)"],
            "added": [],
        }],
        "already_eaten": [],
    })
    resp = client.post("/nootr/noo", json={"text": "não comi as outras coisas do café da manhã"})
    foods = _cafe(resp)["foods"]
    assert {f["name"]: f["kind"] for f in foods if f.get("kind")} == {
        "Pão de forma integral": "removed", "Ovo de galinha": "removed",
    }
    assert "Atenção" not in resp.json()["reply"]


def test_skipped_short_name_matches_the_single_food_it_names(client, monkeypatch, day_plan):
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Tirei o ovo.",
        "changes": [{"meal": "Café da manhã", "skipped": ["ovo"], "added": []}],
        "already_eaten": [],
    })
    resp = client.post("/nootr/noo", json={"text": "não comi o ovo"})
    ovo = next(f for f in _cafe(resp)["foods"] if f["name"] == "Ovo de galinha")
    assert ovo["kind"] == "removed"


def test_ambiguous_skipped_name_removes_nothing_and_says_so(client, monkeypatch, day_plan):
    # Dois pães no mesmo café: "pão" sozinho não diz qual, então não chuta.
    cafe = next(m for m in day_plan["meals"] if m["id"] == "m1")
    cafe["foods"].append({**cafe["foods"][0], "name": "Pão francês"})
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Tirei o pão do café.",
        "changes": [{"meal": "Café da manhã", "skipped": ["pão"], "added": []}],
        "already_eaten": [],
    })
    resp = client.post("/nootr/noo", json={"text": "não comi o pão"})
    assert not any(f.get("kind") == "removed" for f in _cafe(resp)["foods"])
    assert "não encontrei pão (Café da manhã)" in resp.json()["reply"]


def test_unknown_skipped_name_is_reported_instead_of_claiming_removal(client, monkeypatch, day_plan):
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Tirei o presunto do café.",
        "changes": [{"meal": "Café da manhã", "skipped": ["presunto"], "added": []}],
        "already_eaten": [],
    })
    resp = client.post("/nootr/noo", json={"text": "não comi o presunto"})
    assert not any(f.get("kind") == "removed" for f in _cafe(resp)["foods"])
    assert "não encontrei presunto (Café da manhã)" in resp.json()["reply"]


def test_reply_tells_which_food_was_removed_to_close_the_macros(client, monkeypatch):
    from backend.app.services import day_topup

    def fake_topup(result, user, original_meals=None):
        result["removed_for_macros"] = [{"meal": "Jantar", "food": "Ovo de galinha"}]

    monkeypatch.setattr(day_topup, "try_day_topup", fake_topup)
    _skip_cafe_pao(monkeypatch)
    reply = client.post("/nootr/noo", json={"text": "não comi o pão"}).json()["reply"]
    assert "também tirei: Ovo de galinha (Jantar)" in reply


def test_item_quantity_naming_the_food_uses_its_real_unit_weight(client, monkeypatch, day_plan):
    # "1 bombom Ouro Branco" virava 150g/795 kcal (porção de referência) em vez
    # de 20g, porque a quantidade tinha o nome do alimento no lugar da unidade.
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Anotei o bombom.",
        "changes": [{"meal": "Café da manhã", "skipped": [], "added": [{"name": "bombom ouro branco", "quantity": "1 bombom"}]}],
        "already_eaten": [],
    })
    resp = client.post("/nootr/noo", json={"text": "comi um bombom ouro branco além do café"})
    cafe = next(m for m in resp.json()["day"]["meals"] if m["id"] == "m1")
    bombom = next(f for f in cafe["foods"] if "Bombom" in f["name"])
    assert bombom["grams"] == 20
    assert round(bombom["calories"]) == 106


_BANANA = "Banana, prata, crua"


def _ai_adds_banana_to_jantar(monkeypatch):
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Coloquei uma banana.",
        "changes": [{"meal": "Jantar", "skipped": [], "added": [{"name": "banana prata", "quantity": "1 unidade"}]}],
        "already_eaten": [],
    })


def test_disliked_food_is_not_added_when_the_ai_picks_it_on_its_own(client, monkeypatch):
    # "Aversão / Não gosto" (por id da TACO): a IA não escolhe, e a resposta avisa.
    monkeypatch.setattr(repository, "get_preferences", lambda user: {
        "allergies": [], "dislikes": [_BANANA], "likes": [], "pantry": [], "notes": "",
    })
    _ai_adds_banana_to_jantar(monkeypatch)
    resp = client.post("/nootr/noo", json={"text": "quero algo doce no jantar"})
    assert resp.status_code == 200
    jantar = next(m for m in resp.json()["day"]["meals"] if m["id"] == "m3")
    assert not any("anana" in f["name"] for f in jantar["foods"])
    assert "aversão" in resp.json()["reply"]


def test_disliked_food_is_added_when_the_person_asked_for_it(client, monkeypatch):
    # Mesma regra da alergia: se a PESSOA citou o alimento, vale.
    monkeypatch.setattr(repository, "get_preferences", lambda user: {
        "allergies": [], "dislikes": [_BANANA], "likes": [], "pantry": [], "notes": "",
    })
    _ai_adds_banana_to_jantar(monkeypatch)
    resp = client.post("/nootr/noo", json={"text": "vou comer uma banana prata no jantar"})
    assert resp.status_code == 200
    jantar = next(m for m in resp.json()["day"]["meals"] if m["id"] == "m3")
    assert any("anana" in f["name"] for f in jantar["foods"])


def _ask_ceia(monkeypatch):
    from backend.app.routes.nootr import noo as noo_route
    monkeypatch.setattr(repository, "list_noo_messages_today", lambda user: [
        {"role": "user", "text": "pulei o jantar"},
        {"role": "assistant", "text": "Ok.\n\n" + noo_route._CEIA_QUESTION},
    ])

    def boom(*a, **k):
        raise AssertionError("a resposta da ceia não chama a IA")

    monkeypatch.setattr(ai, "noo_chat", boom)


def test_yes_to_the_supper_offer_adds_a_ceia_and_saves_it(client, monkeypatch, day_plan):
    _ask_ceia(monkeypatch)
    monkeypatch.setattr(repository, "get_preferences", lambda user: {"pantry": ["iogurte natural"]})
    monkeypatch.setattr(ai, "suggest_ceia", lambda *a, **k: [{"name": "iogurte natural", "quantity": "1 pote"}])
    saved = []
    monkeypatch.setattr(repository, "update_day_plan_meals", lambda user, dp, meals: saved.append(meals))
    resp = client.post("/nootr/noo", json={"text": "sim"})
    assert resp.status_code == 200
    body = resp.json()
    ceia = next(m for m in body["day"]["meals"] if m["name"] == "Ceia")
    assert ceia["foods"] and body["reply"].startswith("Pronto")
    assert saved and saved[0][-1]["name"] == "Ceia"


def test_ceia_is_built_from_the_pantry_with_one_short_ai_call(client, monkeypatch, day_plan):
    _ask_ceia(monkeypatch)
    monkeypatch.setattr(repository, "get_preferences", lambda user: {"pantry": ["iogurte natural", "granola", "banana"]})
    asked = []

    def fake_ceia(prefs, kcal, protein, carbs, fat):
        asked.append((kcal, protein, carbs, fat))
        return [{"name": "iogurte natural", "quantity": "1 pote"}, {"name": "banana prata", "quantity": "1 unidade"}]

    monkeypatch.setattr(ai, "suggest_ceia", fake_ceia)
    body = client.post("/nootr/noo", json={"text": "Sim"}).json()
    ceia = next(m for m in body["day"]["meals"] if m["name"] == "Ceia")
    names = [f["name"].lower() for f in ceia["foods"]]
    assert any("iogurte" in n for n in names) and any("banana" in n for n in names)
    assert len(asked) == 1 and asked[0][0] > 60
    assert day_plan["noo_messages_used"] == 1


def test_ceia_says_it_could_not_when_there_is_no_pantry(client, monkeypatch, day_plan):
    _ask_ceia(monkeypatch)
    saved = []
    monkeypatch.setattr(repository, "update_day_plan_meals", lambda user, dp, meals: saved.append(meals))
    body = client.post("/nootr/noo", json={"text": "Sim"}).json()
    assert body["day"] is None and not saved
    assert "Não consegui montar uma ceia" in body["reply"]



def test_no_to_the_supper_offer_keeps_the_day_as_it_is(client, monkeypatch, day_plan):
    _ask_ceia(monkeypatch)
    saved = []
    monkeypatch.setattr(repository, "update_day_plan_meals", lambda user, dp, meals: saved.append(meals))
    resp = client.post("/nootr/noo", json={"text": "não, obrigado"})
    assert resp.status_code == 200 and not saved
    assert resp.json()["day"] is None
    assert day_plan["noo_messages_used"] == 0


def test_noo_offers_a_ceia_when_calories_are_still_missing_and_nothing_can_grow(client, monkeypatch):
    from backend.app.routes.nootr import noo as noo_route
    from backend.app.services import day_topup
    monkeypatch.setattr(day_topup, "try_day_topup", lambda *a, **k: None)
    monkeypatch.setattr(ai, "noo_chat", lambda *a, **k: {
        "reply": "Tirei o pão.", "already_eaten": [],
        "changes": [{"meal": "Jantar", "skipped": ["Arroz branco"], "added": []}],
    })
    reply = client.post("/nootr/noo", json={"text": "pulei o arroz do jantar"}).json()["reply"]
    assert noo_route._CEIA_QUESTION in reply


def test_reply_drops_promises_about_what_is_already_done():
    from backend.app.routes.nootr.noo import _without_later_promises

    reply = "Retirei o patinho do seu jantar. O restante do dia será ajustado automaticamente."
    assert _without_later_promises(reply) == "Retirei o patinho do seu jantar."
    assert _without_later_promises("Vou adicionar a taça de vinho.") == "Pronto, já ajustei o seu dia."
    assert _without_later_promises("Troquei o arroz. Já ajustei o dia.") == "Troquei o arroz. Já ajustei o dia."


def test_swap_from_the_engine_list_is_flagged_as_outside_the_pantry():
    from backend.app.routes.nootr import noo as noo_route

    swap = {"meal": "Jantar", "food": "Patinho", "replaced_by": "Atum grelhado"}
    result = {"topup_applied": [{"meal_name": "Jantar", "additions": ["Atum grelhado"], "outside_pantry": True}]}
    assert noo_route._outside_swap(result, swap) is True
    result["topup_applied"][0]["outside_pantry"] = False
    assert noo_route._outside_swap(result, swap) is False


def _say(monkeypatch, reply, changes=None):
    monkeypatch.setattr(
        ai, "noo_chat", lambda *a, **k: {"reply": reply, "changes": changes or [], "already_eaten": []},
    )


def test_a_question_is_not_dressed_up_as_a_change_already_made(client, day_plan, monkeypatch):
    _say(monkeypatch, "Combinado, troquei o seu jantar por uma tapioca com frango. Quantas unidades de tapioca?")
    before = [m["foods"] for m in day_plan["meals"]]
    reply = client.post("/nootr/noo", json={"text": "não quero acarajé, muda por tapioca com frango"}).json()["reply"]
    assert "troquei" not in reply
    assert reply.startswith("Quantas unidades de tapioca?")
    assert "Ainda não mudei nada" in reply
    assert [m["foods"] for m in day_plan["meals"]] == before


def test_a_claimed_correction_with_no_change_says_nothing_changed(client, monkeypatch):
    _say(monkeypatch, "Sem problemas, corrigi para inhame no seu almoço e o restante do dia já está ajustado.")
    reply = client.post("/nootr/noo", json={"text": "na verdade foi inhame, não macaxeira"}).json()["reply"]
    assert "corrigi" not in reply
    assert "Não mudei nada" in reply


def test_a_plain_answer_without_claims_is_left_alone(client, monkeypatch):
    _say(monkeypatch, "O ovo tem cerca de 70 kcal.")
    assert client.post("/nootr/noo", json={"text": "quantas kcal tem um ovo?"}).json()["reply"] == "O ovo tem cerca de 70 kcal."


def test_the_new_prompt_rules_are_in_the_noo_system_prompt():
    from backend.app.services.ai import gemini

    prompt = gemini._NOO_SYSTEM
    assert "NUNCA responda \"corrigi\" com \"changes\" vazio" in prompt
    assert "NUNCA devolva o mesmo alimento que ela acabou de recusar" in prompt
    assert "2 ou 3 opções" in prompt


def test_a_suggestion_the_meal_already_has_changes_nothing_and_says_so(client, day_plan, monkeypatch):
    meal = day_plan["meals"][2]
    name = meal["foods"][0]["name"]
    _say(monkeypatch, f"Entendi, vou colocar {name} no lugar.", [{
        "meal": meal["name"], "time": "", "skipped": [], "restore": False,
        "added": [{"name": name, "quantity": "1 porção", "grams": 100}],
    }])
    before = [dict(f) for f in meal["foods"]]
    reply = client.post("/nootr/noo", json={"text": "quero algo diferente além do jantar"}).json()["reply"]
    assert "já está no seu" in reply and "não mudei nada" in reply
    assert [f["grams"] for f in day_plan["meals"][2]["foods"]] == [f["grams"] for f in before]


def test_asking_for_other_options_does_not_remove_the_food_yet(client, day_plan, monkeypatch):
    meal = day_plan["meals"][2]
    name = meal["foods"][0]["name"]
    _say(monkeypatch, f"Sem problemas, tirei {name} do seu jantar. Você prefere abobrinha ou cenoura?", [{
        "meal": meal["name"], "time": "", "skipped": [name], "restore": False, "added": [],
    }])
    before = [f["name"] for f in meal["foods"]]
    reply = client.post("/nootr/noo", json={"text": "não vou comer isso, coloca outra verdura"}).json()["reply"]
    assert [f["name"] for f in day_plan["meals"][2]["foods"]] == before
    assert reply.startswith("Você prefere abobrinha ou cenoura?") and "Ainda não mudei nada" in reply


def test_a_quantity_question_is_dropped_once_the_engine_already_applied_the_change(client, day_plan, monkeypatch):
    meal = day_plan["meals"][1]
    name = meal["foods"][0]["name"]
    _say(monkeypatch, f"Sem problemas, vou tirar {name} do seu almoço. Você prefere ovo ou atum, e qual a quantidade?", [{
        "meal": meal["name"], "time": "", "skipped": [name], "restore": False, "added": [],
    }])
    reply = client.post("/nootr/noo", json={"text": "estou sem isso, tenho só ovo e atum"}).json()["reply"]
    assert "quantidade" not in reply and "vou tirar" not in reply
