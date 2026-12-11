"""
Compara os provedores de IA nos mesmos casos reais do Nootr (Gemini x Claude).

Roda a partir da pasta nootr/:
    python -m backend.tools.compare_ai                 # os dois, todos os casos
    python -m backend.tools.compare_ai claude          # só o Claude
    python -m backend.tools.compare_ai claude 3 5      # só os casos 3 e 5

ATENÇÃO: faz chamadas reais. O Claude gasta saldo (centavos no total) e o
Gemini gasta a cota do plano grátis. Mostra, por caso, se a resposta passou na
checagem automática, o tempo e a resposta, pra você ler e julgar também: a
checagem só pega erros óbvios (quantidade chutada, verbo no passado, ...).
Nunca grava nada no banco e não usa dado de cliente.
"""
import logging
import sys
import time

from backend.app.config import get_settings
from backend.app.services import ai, diet_engine, energy

MEALS = [
    {"id": "m1", "name": "Café da manhã", "time": "07:30", "foods": [
        {"name": "Pão francês", "quantity": "2 unidades", "calories": 300, "protein_g": 9, "carbs_g": 58, "fat_g": 3},
        {"name": "Ovo de galinha", "quantity": "2 unidades", "calories": 143, "protein_g": 12, "carbs_g": 1, "fat_g": 10},
        {"name": "Café", "quantity": "1 xícara", "calories": 2, "protein_g": 0, "carbs_g": 0, "fat_g": 0},
    ]},
    {"id": "m2", "name": "Almoço", "time": "12:30", "foods": [
        {"name": "Arroz branco cozido", "quantity": "4 colheres de sopa", "calories": 128, "protein_g": 2, "carbs_g": 28, "fat_g": 0},
        {"name": "Feijão carioca cozido", "quantity": "1 concha", "calories": 76, "protein_g": 5, "carbs_g": 14, "fat_g": 0},
        {"name": "Peito de frango grelhado", "quantity": "150 g", "calories": 248, "protein_g": 46, "carbs_g": 0, "fat_g": 5},
        {"name": "Salada de alface", "quantity": "1 prato", "calories": 15, "protein_g": 1, "carbs_g": 3, "fat_g": 0},
    ]},
    {"id": "m3", "name": "Lanche da tarde", "time": "16:00", "foods": [
        {"name": "Iogurte natural", "quantity": "1 pote", "calories": 70, "protein_g": 4, "carbs_g": 6, "fat_g": 3},
        {"name": "Banana prata", "quantity": "1 unidade", "calories": 90, "protein_g": 1, "carbs_g": 23, "fat_g": 0},
    ]},
    {"id": "m4", "name": "Jantar", "time": "20:00", "foods": [
        {"name": "Omelete", "quantity": "2 ovos", "calories": 190, "protein_g": 13, "carbs_g": 1, "fat_g": 15},
        {"name": "Batata doce cozida", "quantity": "150 g", "calories": 129, "protein_g": 2, "carbs_g": 30, "fat_g": 0},
    ]},
]

DOC = """Plano alimentar, paciente Ana. Meta: 1800 kcal por dia.
Café da manhã (07:00): 1 fatia de pão integral, 2 ovos mexidos, 1 copo de suco de laranja.
Almoço (12:00): 4 colheres de sopa de arroz, 1 concha de feijão, 120g de frango grelhado, salada de alface e tomate.
Jantar (19:30): sopa de legumes, 1 fatia de pão.
Obs: alergia a camarão. Não gosta de fígado. Pode trocar o arroz por batata-doce."""

PREFS_NONE = {}
PREFS_ALLERGY = {"allergies": ["Lactose"]}


def _targets() -> dict:
    return energy.day_targets({}, 1900, 140, 220, 60)


def _noo(text: str, prefs: dict = PREFS_NONE, history: list | None = None, eaten: list | None = None):
    turns = [*(history or []), {"role": "user", "text": text}]
    return ai.noo_chat(turns, MEALS, _targets(), diet_engine.day_macros(MEALS), prefs, eaten or [])


def _added(answer: dict) -> list[dict]:
    return [a for c in answer["changes"] for a in c["added"]]


PAST = ("troquei", "adicionei", "registrei", "ajustei", "retirei", "substituí")


def _check_noo_simple(answer: dict):
    problems = []
    if not answer["reply"]:
        problems.append("sem resposta")
    for item in _added(answer):
        if not item["quantity"]:
            problems.append(f"quantidade vazia em {item['name']}")
    return problems


def _check_asks_quantity(answer: dict):
    problems = []
    if not any(not a["quantity"] for a in _added(answer)):
        problems.append("deveria deixar a quantidade vazia e perguntar")
    if "?" not in answer["reply"]:
        problems.append("a resposta não é uma pergunta")
    if any(word in answer["reply"].lower() for word in PAST):
        problems.append("verbo no passado em algo que ainda não foi aplicado")
    return problems


def _check_multi(answer: dict):
    problems = _check_noo_simple(answer)
    meals = {c["meal"].lower() for c in answer["changes"]}
    if not any("café" in m for m in meals) or not any("jantar" in m for m in meals):
        problems.append(f"esperava café e jantar em changes, veio {sorted(meals)}")
    return problems


def _check_decomposes(answer: dict):
    names = " ".join(a["name"].lower() for a in _added(answer))
    problems = _check_noo_simple(answer)
    if "macarr" not in names:
        problems.append("yakisoba sem o macarrão (a base do prato)")
    if len(_added(answer)) < 3:
        problems.append("prato composto não decomposto")
    return problems


def _check_complete_swap(answer: dict):
    problems = []
    if not any("arroz" in s.lower() for c in answer["changes"] for s in c["skipped"]):
        problems.append("não tirou o arroz")
    if answer["reply"].rstrip().endswith("?") and "no lugar" in answer["reply"].lower():
        problems.append("tratou uma troca completa como pergunta em aberto")
    return problems


def _check_no_changes(answer: dict):
    return ["não deveria mudar nada"] if answer["changes"] else []


def _check_unknown(result):
    if not result:
        return ["não reconheceu o alimento"]
    if not 150 < result["kcal_100g"] < 450:
        return [f"kcal por 100g improvável: {result['kcal_100g']}"]
    return []


def _check_doc(result: dict):
    problems = []
    foods = [f["name"].lower() for m in result["menus"] for meal in m["meals"] for f in meal["foods"]]
    if len(result["menus"]) != 1:
        problems.append(f"esperava 1 cardápio, veio {len(result['menus'])}")
    if not any("pão" in f for f in foods) or not any("ovo" in f for f in foods):
        problems.append("faltaram alimentos do café")
    if not any("camar" in a.lower() for a in result["preferences"]["allergies"]):
        problems.append("não pegou a alergia a camarão")
    if not any("fígado" in d.lower() or "figado" in d.lower() for d in result["preferences"]["dislikes"]):
        problems.append("não pegou o que a paciente não gosta")
    if (result["targets"] or {}).get("daily_calories") != 1800:
        problems.append("não pegou a meta de 1800 kcal")
    return problems


def _check_substitutes(result):
    low = [r.lower() for r in result]
    problems = [] if len(result) >= 2 else ["poucas opções"]
    if any(w in " ".join(low) for w in ("camarão", "lagosta", "siri", "caranguejo")):
        problems.append("sugeriu fruto do mar a quem tem essa alergia")
    return problems


CASES = [
    ("Substituição simples com quantidade", lambda: _noo("Comi 2 fatias de pizza no jantar no lugar da omelete"), _check_noo_simple),
    ("Quantidade faltando (deve perguntar)", lambda: _noo("Troquei o arroz por batata no almoço"), _check_asks_quantity),
    ("Duas refeições na mesma frase", lambda: _noo("Não comi o pão do café e vou comer 2 fatias de pizza no jantar"), _check_multi),
    ("Prato composto (yakisoba)", lambda: _noo("No almoço comi um prato de yakisoba de frango, uns 400g"), _check_decomposes),
    ("Estou sem um alimento (troca completa)", lambda: _noo("Estou sem arroz pro almoço"), _check_complete_swap),
    ("Conversa sem mudança", lambda: _noo("Bom dia, tudo bem?"), _check_no_changes),
    ("Alimento desconhecido", lambda: ai.estimate_unknown_food("Rei Alberto"), _check_unknown),
    ("Importar dieta de documento", lambda: ai.parse_diet_document(DOC), _check_doc),
    ("Outras opções (alergia a fruto do mar)", lambda: ai.suggest_substitutes("peito de frango", {"allergies": ["Frutos do mar"]}), _check_substitutes),
]


class _Usage(logging.Handler):
    def __init__(self):
        super().__init__()
        self.records: list[str] = []

    def emit(self, record):
        self.records.append(record.getMessage())


def _show(value) -> str:
    if isinstance(value, dict) and "reply" in value:
        changes = "; ".join(
            f"{c['meal']}: tirou {c['skipped']} pôs {[(a['name'], a['quantity']) for a in c['added']]}" for c in value["changes"]
        ) or "nenhuma mudança"
        return f"{value['reply']}\n      [{changes}]"
    return str(value)[:600]


def run(provider: str, only: set[int]) -> tuple[int, int]:
    settings = get_settings()
    settings.ia_provider = provider
    usage = _Usage()
    logging.getLogger("nootr.ai").addHandler(usage)
    logging.getLogger("nootr.ai").setLevel(logging.INFO)
    passed = total = 0
    print(f"\n===== {provider.upper()} =====")
    for number, (name, call, check) in enumerate(CASES, 1):
        if only and number not in only:
            continue
        total += 1
        start = time.time()
        try:
            result = call()
            problems = check(result)
            shown = _show(result)
        except Exception as exc:  # noqa: BLE001, mostra o erro e segue pro próximo caso
            problems, shown = [f"erro: {exc}"], ""
        seconds = time.time() - start
        passed += not problems
        print(f"\n{number}. {name}: {'OK' if not problems else 'FALHOU'} ({seconds:.1f}s)")
        for problem in problems:
            print(f"   ! {problem}")
        if shown:
            print(f"   {shown}")
    if usage.records:
        print("\nUso de tokens (claude):")
        for record in usage.records:
            print("  ", record)
    logging.getLogger("nootr.ai").removeHandler(usage)
    print(f"\n{provider}: {passed} de {total} na checagem automática")
    return passed, total


if __name__ == "__main__":
    args = sys.argv[1:]
    providers = [a for a in args if a in ("gemini", "claude")] or ["gemini", "claude"]
    numbers = {int(a) for a in args if a.isdigit()}
    for p in providers:
        run(p, numbers)
