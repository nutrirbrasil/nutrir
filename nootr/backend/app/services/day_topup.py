"""
Top-up do dia: última rede de segurança quando o rebalanceamento normal
(diet_engine._rebalance, incluindo o teto de crescimento por alimento e o
fechamento de calorias dentro da tolerância) não consegue fechar a meta
sozinho, geralmente porque os alimentos ajustáveis já bateram no próprio
teto/piso e não sobra mais quantidade pra mexer.

Compartilhado pelas 3 funções manuais (substitutions.py) e pelo Noo (noo.py),
pra que os dois caminhos garantam a mesma tolerância de calorias.
"""
import copy
import re
from backend.app.auth import CurrentUser
from backend.app.services import ai, diet_engine, food_matcher, repository

# Lacuna mínima de proteína/gordura pra valer a pena pedir um ajuste extra
# (adicionar alimento) pra IA: a mesma tolerância de 2g do motor
# (diet_engine.MACRO_TOLERANCE_G), pra cima e pra baixo. A de calorias usa
# diet_engine.calorie_tolerance (10 kcal): o dia não pode fechar fora
# disso. Só a FALTA aciona a IA (ela só adiciona); sobra de proteína/gordura é
# resolvida pelo motor, encolhendo porção (diet_engine.tighten_macros).
_TOPUP_PROTEIN_THRESHOLD = diet_engine.MACRO_TOLERANCE_G
_TOPUP_FAT_THRESHOLD = diet_engine.FAT_TOLERANCE_G


def _is_unwanted_egg_white(name: str, prefs: dict, said: str) -> bool:
    """Clara de ovo não é coisa que se sugere: só entra para quem a tem na
    despensa ou nos favoritos, ou falou dela."""
    if "clara" not in food_matcher.normalize(name).split():
        return False
    mine = " ".join([*(prefs.get("likes") or []), *(prefs.get("pantry") or []), said])
    return "clara" not in food_matcher.normalize(mine).split()


def _meatless_by_choice(meal: dict, original_meals: list[dict] | None) -> bool:
    """A pessoa pôs outra coisa no lugar da carne ("vou comer ovo no lugar do
    frango"): nada de outra carne ou peixe por cima. Só tirar ("estou sem
    carne") não conta, aí outra proteína repõe."""
    now = {f["name"] for f in meal["foods"]}
    if not any(f.get("declared") for f in meal["foods"]) or any(food_matcher.is_meat_or_fish(name) for name in now):
        return False
    planned = next((m["foods"] for m in original_meals or [] if m["id"] == meal["id"]), [])
    return any(food_matcher.is_meat_or_fish(f["name"]) for f in planned if f["name"] not in now)


_COTTAGE_MAX_G = 50


def _cap_added_cottage(result: dict, original_meals: list[dict] | None) -> None:
    """O ajuste de porção pode crescer o cottage que o app pôs (até 1,5x):
    volta pro limite. O que era da dieta ou a pessoa declarou fica como está."""
    planned = {(m["id"], f["name"]) for m in original_meals or [] for f in m["foods"]}
    meals = []
    for meal in result["adjusted_meals"]:
        foods = []
        for food in meal["foods"]:
            grams = food.get("grams") or 0
            if (
                grams > _COTTAGE_MAX_G and not food.get("declared")
                and "cottage" in food_matcher.normalize(food["name"])
                and (meal["id"], food["name"]) not in planned
            ):
                ratio = _COTTAGE_MAX_G / grams
                food = {
                    **food, "grams": float(_COTTAGE_MAX_G), "quantity": f"{_COTTAGE_MAX_G}g",
                    **{k: food[k] * ratio for k in ("calories", "protein_g", "carbs_g", "fat_g")},
                }
            foods.append(food)
        meals.append({**meal, "foods": foods})
    result["adjusted_meals"] = meals


_EGG_GRAMS = 50


def _day_closes(result: dict) -> bool:
    meals, targets = result["adjusted_meals"], result["targets"]
    left = {k: targets[k] - sum(f[k] for m in meals for f in m["foods"]) for k in ("calories", "protein_g", "fat_g")}
    return (
        abs(left["calories"]) <= diet_engine.calorie_tolerance(targets["calories"])
        and abs(left["protein_g"]) <= diet_engine.MACRO_TOLERANCE_G
        and abs(left["fat_g"]) <= diet_engine.FAT_TOLERANCE_G
    )


def _one_more_egg(result: dict, user: CurrentUser, original_meals: list[dict] | None) -> None:
    """Exceção ao "declarado não muda": a pessoa ainda VAI comer os ovos, não
    sobrou outra refeição para ajustar e o dia não fechou. Entra mais 1 ovo,
    só se com ele o dia fechar."""
    adjustable = set(result.get("adjustable_meal_ids") or [])
    if not result.get("will_eat") or len(adjustable) != 1 or _day_closes(result):
        return
    trial = copy.deepcopy(result)
    meal = next((m for m in trial["adjusted_meals"] if m["id"] in adjustable), None)
    egg = next(
        (f for f in (meal or {}).get("foods", [])
         if f.get("declared") and f.get("grams") and food_matcher.normalize(f["name"]).startswith("ovo")),
        None,
    )
    if egg is None:
        return
    ratio = (egg["grams"] + _EGG_GRAMS) / egg["grams"]
    for key in ("grams", "calories", "protein_g", "carbs_g", "fat_g"):
        egg[key] *= ratio
    units = re.fullmatch(r"(\d+) unidades?", egg.get("quantity") or "")
    egg["quantity"] = f"{int(units.group(1)) + 1} unidades" if units else f"{round(egg['grams'])}g"
    diet_engine.tighten_macros(trial, original_meals, allow_removal=False)
    _close_with_additions(trial, user, original_meals)
    _cap_added_cottage(trial, original_meals)
    if _day_closes(trial):
        result.update(trial)
        result["extra_egg"] = meal["name"]


def _try_ai_topup(result: dict, user: CurrentUser, original_meals: list[dict] | None = None) -> None:
    """
    Depois de escalar as quantidades das refeições ajustáveis, se o dia ainda
    ficar fora da tolerância de calorias (ou longe na proteína/gordura), pede
    pra IA um ajuste extra: ADICIONAR alimento (nunca remover, ver
    _DAY_TOPUP_PROMPT) em uma ou mais refeições ajustáveis, e aplica se ela
    sugerir algo. Muda `result` in-place. Não bloqueia: se não houver
    refeição ajustável, a diferença já estiver dentro da tolerância, ou a IA
    não sugerir nada bom, o resultado do escalonamento normal é mantido.

    Gordura entra aqui (e não só no rebalanceamento por quantidade,
    diet_engine._rebalance) porque às vezes NENHUM alimento ajustável do dia
    é gorduroso o bastante pra cobrir a lacuna só escalando porção (ex: o
    alimento gorduroso do dia foi justamente o que a pessoa não comeu), só um
    alimento novo resolve.

    Também dispara quando a meta numérica bateu mas à custa de uma porção
    pouco realista (`near_ceiling_foods`, ex: leite virando 750ml pra fechar
    calorias sozinho): matematicamente certo, mas ninguém bebe isso de uma
    vez. Como esse mecanismo só adiciona, ele não "conserta" a porção
    grande, só evita piorar (não sugere mais do mesmo alimento) e cobre o
    resto com algo diferente, ver `_NEAR_CEILING_BLOCK`.

    E dispara quando uma refeição ficou com proteína bem abaixo da própria
    fatia-alvo (`protein_poor_meals`, ex: jantar com 106g de proteína e
    lanche com 15g): o rebalanceamento por quantidade só redistribui
    proteína ENTRE refeições que já têm algum alimento proteico pra trocar,
    se a refeição pobre não tem nenhum (ex: só pão e fruta), a única saída é
    adicionar um alimento proteico a ela de verdade.
    """
    if not result.get("can_top_up"):
        return
    remaining_cal = result["remaining_calories"]
    remaining_prot = result["remaining_protein_g"]
    remaining_fat = result.get("remaining_fat_g", 0)
    near_ceiling = result.get("near_ceiling_foods") or []
    protein_poor = result.get("protein_poor_meals") or []
    tolerance = diet_engine.calorie_tolerance(result["targets"]["calories"])
    if (
        abs(remaining_cal) <= tolerance
        and remaining_prot <= _TOPUP_PROTEIN_THRESHOLD
        and remaining_fat <= _TOPUP_FAT_THRESHOLD
        and not near_ceiling
        and not protein_poor
    ):
        return

    adjustable_ids = set(result.get("adjustable_meal_ids") or [])
    pending_meals = [m for m in result["adjusted_meals"] if m["id"] in adjustable_ids]
    prefs = repository.get_preferences(user) or {}
    preferred_ids = food_matcher.preferred_taco_ids([*prefs.get("likes", []), *prefs.get("pantry", [])])
    disliked_ids = food_matcher.disliked_taco_ids(prefs)
    tie_resolver = ai.build_country_tie_resolver((repository.get_profile(user) or {}).get("country") or "BR")
    topup = ai.suggest_day_topup(
        pending_meals, remaining_cal, remaining_prot, remaining_fat, near_ceiling, protein_poor, prefs,
    )
    if not topup:
        return

    allergies = prefs.get("allergies") or []
    pre_topup_meals = result["adjusted_meals"]
    meals = pre_topup_meals
    applied: list[dict] = []
    for change in topup["changes"]:
        target_meal = next((m for m in meals if m["name"].lower() == change["meal_name"].lower()), None)
        resolved_additions = []
        for item in change["additions"]:
            match = food_matcher.find_food(
                f'{item["quantity"]} {item["name"]}'.strip(), preferred=preferred_ids, tie_resolver=tie_resolver,
            )
            # Última barreira determinística: mesmo com a instrução no prompt,
            # nunca confia só na IA pra alergia (ver food_matcher.matches_allergen).
            # Checa o nome que a IA propôs JUNTO com o alimento casado
            # (concatenados, não um OR de duas checagens separadas): sem
            # isso, um "sem X" que só a descrição original declarava (ex:
            # "hambúrguer sem pão" casando com o item genérico "Hamburguer",
            # que por padrão conta como glúten) se perdia, e a checagem
            # isolada em `match.name` bloqueava mesmo com a ausência
            # declarada (ver mesmo raciocínio em noo._resolve_added).
            if food_matcher.matches_allergen(f"{match.name} {item['name']}", allergies):
                continue
            # Aversão: a IA não pode escolher o que a pessoa disse que não gosta.
            if match.taco_id is not None and match.taco_id in disliked_ids:
                continue
            # Se já existe um alimento de mesmo nome na refeição e ele é de
            # baixa densidade calórica (salada, folha), "adicionar mais" só
            # funde e infla a porção sem ganho real de caloria (mesma regra
            # do rebalanceamento normal, ver diet_engine.is_low_density_food),
            # a IA deveria ter escolhido outro alimento pra cobrir a diferença.
            existing = next(
                (f for f in (target_meal or {}).get("foods", []) if f["name"].lower() == match.name.lower()), None,
            )
            if existing and diet_engine.is_low_density_food(existing):
                continue
            # Segunda carne ou peixe no mesmo prato não (atum com patinho).
            if not existing and food_matcher.is_meat_or_fish(match.name) and any(
                food_matcher.is_meat_or_fish(name) for name in [
                    *(f["name"] for f in (target_meal or {}).get("foods", [])),
                    *(a["name"] for a in resolved_additions),
                ]
            ):
                continue
            if food_matcher.is_meat_or_fish(match.name) and target_meal and _meatless_by_choice(
                target_meal, original_meals,
            ):
                continue
            if _is_unwanted_egg_white(match.name, prefs, result.get("user_text") or ""):
                continue
            grams = match.grams or 100.0
            if "cottage" in food_matcher.normalize(match.name) and grams > _COTTAGE_MAX_G:
                match = food_matcher.find_food(f"{_COTTAGE_MAX_G}g queijo cottage", preferred=preferred_ids)
                grams = match.grams
            resolved_additions.append({
                "name": match.name, "calories": match.calories, "protein_g": match.protein_g,
                "carbs_g": match.carbs_g, "fat_g": match.fat_g,
                "grams": grams, "quantity": f"{round(grams)}g" if match.grams else "1 porção",
            })
        if not resolved_additions:
            continue
        updated_meals = diet_engine.apply_meal_changes(
            meals, change["meal_name"], resolved_additions, [],
        )
        if updated_meals is None:
            continue
        meals = updated_meals
        applied.append({
            "meal_name": change["meal_name"],
            "additions": [a["name"] for a in resolved_additions],
        })

    if not applied:
        return

    # Mesmo teto de porção do rebalanceamento normal (diet_engine._MAX_FACTOR
    # sobre a porção ORIGINAL do dia): sem isso, "adicione mais arroz" em cima
    # de um arroz que o rebalanceamento já tinha crescido passava longe do
    # teto (ex: 270g -> 675g, 2,5x, mesmo com o teto configurado em 2x), já
    # que apply_meal_changes/merge_foods funde sem limite nenhum.
    if original_meals:
        meals = diet_engine.cap_meal_growth(original_meals, meals, fallback_meals=pre_topup_meals)

    after = diet_engine.day_macros(meals)
    tgt = result["targets"]

    # Rede determinística: como isso só adiciona alimento, o desvio de
    # calorias quase sempre melhora sozinho, mas não confia cegamente (ex: a
    # IA pode ter adicionado mais do que o necessário e estourado pro lado
    # oposto). Rejeita só se o desvio piorou de verdade E ainda ficou fora da
    # tolerância, não bloqueia por uma piora pequena e sem consequência.
    new_remaining_cal = tgt["calories"] - after["calories"]
    if abs(new_remaining_cal) > abs(remaining_cal) + 1 and abs(new_remaining_cal) > tolerance:
        return

    result["adjusted_meals"] = meals
    result["macros_after"] = after
    result["remaining_calories"] = round(tgt["calories"] - after["calories"])
    result["remaining_protein_g"] = round(tgt["protein_g"] - after["protein_g"])
    result["remaining_fat_g"] = round(tgt["fat_g"] - after["fat_g"])
    result["topup_applied"] = applied


# Alimentos comuns que o último passo pode acrescentar, em ordem de
# preferência: (busca, porção mínima, porção máxima, refeição "principal" ou
# "leve"). Cada um passa pelas mesmas barreiras de alergia/"não gosto" de
# qualquer sugestão automática.
_ADDABLE_FOODS = (
    ("arroz branco cozido", 20, 150, "principal"),
    ("peito de frango grelhado", 30, 150, "principal"),
    ("ovo de galinha cozido", 50, 150, "principal"),
    ("azeite de oliva", 2, 15, "principal"),
    ("banana prata", 40, 140, "leve"),
    ("iogurte natural desnatado", 80, 200, "leve"),
    ("pão francês", 50, 100, "leve"),
    ("queijo cottage", 30, 50, "leve"),
    ("leite desnatado", 100, 250, "leve"),
    ("atum", 40, 120, "principal"),
    ("castanha de caju", 5, 30, "leve"),
    ("batata cozida", 40, 200, "principal"),
    ("feijão carioca cozido", 40, 150, "principal"),
    # poucas calorias e quase nenhum macro: serve para os últimos quilocalorias
    ("salada", 50, 250, "principal"),
    # o que a pessoa costuma ter em casa: só entram se estiverem na despensa
    # ou nos favoritos (ver `_OWN_ONLY`), nunca como sugestão do motor
    ("tilápia grelhada", 40, 150, "principal"),
    ("peito de peru", 20, 60, "leve"),
    ("pão de forma", 25, 100, "leve"),
    ("aveia em flocos", 10, 40, "leve"),
    ("queijo minas frescal", 20, 60, "leve"),
    ("macarrão cozido", 40, 150, "principal"),
    ("batata doce cozida", 40, 200, "principal"),
    ("maçã", 80, 200, "leve"),
    ("mamão papaia", 80, 200, "leve"),
)

# Dos acima, os que só entram quando a pessoa os tem (despensa ou favoritos).
_OWN_ONLY = frozenset({
    "tilápia grelhada", "peito de peru", "pão de forma", "aveia em flocos", "queijo minas frescal",
    "macarrão cozido", "batata doce cozida", "maçã", "mamão papaia",
})

# Com menos itens que isso na despensa e nos favoritos, a lista acima vale desde
# o começo; com 10 ou mais, só entra o que a pessoa tem e a lista fica de
# reserva, para quando isso não basta.
PANTRY_ENOUGH_ITEMS = 10


# Falta de calorias a partir da qual vale oferecer a ceia.
CEIA_MIN_MISSING_KCAL = 120


def ceia_need(meals: list[dict], targets: dict) -> tuple[float, float, float, float]:
    """O que falta do dia: (kcal, proteína, carboidrato, gordura)."""
    return tuple(
        targets[k] - sum(f[k] for m in meals for f in m["foods"])
        for k in ("calories", "protein_g", "carbs_g", "fat_g")
    )


def try_day_topup(result: dict, user: CurrentUser, original_meals: list[dict] | None = None) -> None:
    """Ajuste extra do dia, do mais barato ao mais caro: primeiro só
    reescalando porção (`diet_engine.tighten_macros`, sem IA), depois o
    fechamento determinístico (`_close_with_additions`), que acrescenta
    alimento se preciso e recalcula tudo junto. A IA (`_try_ai_topup`) só é
    chamada se o dia ainda não fechou ou há refeição pobre em proteína, o que
    poupa uma chamada (e a espera) na maioria dos ajustes."""
    diet_engine.tighten_macros(result, original_meals, allow_removal=False)
    _close_pantry_first(result, user, original_meals)
    settled = result["adjusted_meals"]
    _try_ai_topup(result, user, original_meals)
    diet_engine.tighten_macros(result, original_meals, allow_removal=False)
    # sem a IA ter mudado nada, repetir a mesma busca só gastaria tempo
    if result["adjusted_meals"] != settled:
        _close_pantry_first(result, user, original_meals)
    # não deu para fechar: faz o máximo que dá em vez de deixar como está
    _close_pantry_first(result, user, original_meals, partial=True)
    _cap_added_cottage(result, original_meals)
    _one_more_egg(result, user, original_meals)


# O que repõe, na própria refeição, um alimento proteico em falta: (busca, porção
# máxima, refeição "principal" ou "leve").
# Em ordem de preferência.
_STAND_INS = (
    ("iogurte natural desnatado", 200, "leve"),
    ("leite desnatado", 250, "leve"),
    ("queijo cottage", 50, "leve"),
    ("peito de frango grelhado", 180, "principal"),
    ("ovo de galinha cozido", 150, "principal"),
)
# Abaixo disso o alimento não é a fonte de proteína da refeição.
_STAND_IN_MIN_PROTEIN = 10


def stand_in(meal: dict, missing: dict, user: CurrentUser, said: str = "") -> dict | None:
    """Substituto para um alimento proteico em falta ("estou sem whey"), na
    mesma refeição, na porção que repõe a proteína (até o limite de cada um; o
    motor completa o resto). Vence o primeiro de `_STAND_INS`, com despensa e
    favoritos na frente. None se não é proteico ou nada passa pelas barreiras
    de alergia e gosto."""
    wanted = missing.get("protein_g") or 0
    if wanted < _STAND_IN_MIN_PROTEIN:
        return None
    prefs = repository.get_preferences(user) or {}
    blocked = [*(prefs.get("allergies") or []), *(prefs.get("dislikes") or [])]
    disliked_ids = food_matcher.disliked_taco_ids(prefs)
    preferred_ids = food_matcher.preferred_taco_ids([*prefs.get("likes", []), *prefs.get("pantry", [])])
    kind = "principal" if any(k in food_matcher.normalize(meal["name"]) for k in ("almoc", "jant")) else "leve"
    family = food_matcher.normalize(missing["name"]).split()[0]
    taken = {food_matcher.normalize(f["name"]).split()[0] for f in meal["foods"]} | {family}
    found = []
    for query, max_g, meal_kind in _STAND_INS:
        if meal_kind != kind:
            continue
        match = food_matcher.find_food(query, preferred=preferred_ids)
        if match.source == "estimate" or not match.grams or not match.protein_g:
            continue
        if food_matcher.normalize(match.name).split()[0] in taken:
            continue
        if food_matcher.matches_allergen(f"{match.name} {query}", blocked) or match.taco_id in disliked_ids:
            continue
        if _is_unwanted_egg_white(match.name, prefs, said):
            continue
        grams = min(float(max_g), 5 * round(wanted / match.protein_g * match.grams / 5))
        ratio = grams / match.grams
        found.append((match.taco_id not in preferred_ids, {
            "name": match.name, "calories": match.calories * ratio, "protein_g": match.protein_g * ratio,
            "carbs_g": match.carbs_g * ratio, "fat_g": match.fat_g * ratio,
            "grams": grams, "quantity": f"{round(grams)}g",
        }))
    return min(found, key=lambda item: item[0])[1] if found else None


def outside_pantry_foods(result: dict) -> list[str]:
    """Alimentos que o motor acrescentou e que NÃO são da despensa nem dos
    favoritos da pessoa (vieram da lista do motor), como "Atum grelhado (Jantar)".
    Só os que continuam no dia."""
    present = {(m["name"], f["name"]) for m in result["adjusted_meals"] for f in m["foods"]}
    return list(dict.fromkeys(
        f"{name} ({t['meal_name']})"
        for t in result.get("topup_applied") or [] if t.get("outside_pantry")
        for name in t["additions"] if (t["meal_name"], name) in present
    ))


# Primeira palavra que não diz qual é o alimento (peito de frango x peito de peru):
# nesses casos a segunda palavra também conta.
_VAGUE_FIRST_WORDS = frozenset({"peito", "pao", "queijo", "leite", "iogurte", "carne", "suco", "molho"})


def _food_key(name: str) -> str:
    words = [w for w in food_matcher.normalize(name).split() if w not in ("de", "do", "da", "com", "sem")]
    if not words:
        return ""
    return " ".join(words[:2]) if words[0] in _VAGUE_FIRST_WORDS and len(words) > 1 else words[0]


def _is_closed(result: dict) -> bool:
    return (
        abs(result.get("remaining_calories") or 0) <= diet_engine.calorie_tolerance(result["targets"]["calories"])
        and abs(result.get("remaining_protein_g") or 0) <= diet_engine.MACRO_TOLERANCE_G
        and abs(result.get("remaining_fat_g") or 0) <= diet_engine.FAT_TOLERANCE_G
    )


def _own_foods_count(user: CurrentUser) -> int:
    prefs = repository.get_preferences(user) or {}
    return len({*(prefs.get("pantry") or []), *(prefs.get("likes") or [])})


def _addition_options(
    result: dict, user: CurrentUser, original_meals: list[dict] | None = None, scope: str = "all",
) -> list[dict]:
    """Os alimentos que podem entrar, cada um já na refeição onde combina (a
    do mesmo tipo com menos proteína hoje) e na porção mínima. `scope` "pantry":
    só o que é dela (despensa, favoritos e o que já está na sua dieta). Cada
    opção diz em `own` se é dela."""
    adjustable_ids = set(result.get("adjustable_meal_ids") or [])
    meals = [m for m in result["adjusted_meals"] if m["id"] in adjustable_ids]
    if not meals:
        return []
    prefs = repository.get_preferences(user) or {}
    blocked = [*(prefs.get("allergies") or []), *(prefs.get("dislikes") or [])]
    disliked_ids = food_matcher.disliked_taco_ids(prefs)
    preferred_ids = food_matcher.preferred_taco_ids([*prefs.get("likes", []), *prefs.get("pantry", [])])
    tie_resolver = ai.build_country_tie_resolver((repository.get_profile(user) or {}).get("country") or "BR")

    # Não volta com o que a pessoa acabou de trocar por outra coisa: quem
    # trocou o frango por ovo não quer o frango reaparecendo no jantar.
    current_names = {f["name"] for m in result["adjusted_meals"] for f in m["foods"]}
    replaced_families = {
        food_matcher.normalize(f["name"]).split()[0]
        for m in (original_meals or []) for f in m["foods"]
        if f["name"] not in current_names and food_matcher.normalize(f["name"])
    }

    def is_main(meal):
        return any(k in food_matcher.normalize(meal["name"]) for k in ("almoc", "jant"))

    # O que já está na dieta da pessoa também é dela, mesmo fora da despensa.
    diet_families = {
        _food_key(f["name"]) for m in (original_meals or result["adjusted_meals"]) for f in m["foods"]
    } - {""}

    planned = {m["id"]: {f["name"] for f in m["foods"]} for m in (original_meals or result["adjusted_meals"])}
    keep_whole = set(result.get("keep_whole_meal_ids") or [])

    def swappable(meal):
        """A carne do plano que pode dar lugar a outra: a única da refeição, e
        não a que a pessoa declarou. None se não há."""
        meats = [f for f in meal["foods"] if food_matcher.is_meat_or_fish(f["name"])]
        if len(meats) != 1 or meal["id"] in keep_whole or meats[0].get("declared"):
            return None
        return meats[0] if meats[0]["name"] in planned.get(meal["id"], set()) else None

    options = []
    for query, min_g, max_g, kind in _ADDABLE_FOODS:
        match = food_matcher.find_food(query, preferred=preferred_ids, tie_resolver=tie_resolver)
        if match.source == "estimate" or not match.grams:
            continue
        own = match.taco_id in preferred_ids or (query not in _OWN_ONLY and _food_key(match.name) in diet_families)
        if (scope == "pantry" or query in _OWN_ONLY) and not own:
            continue
        if food_matcher.matches_allergen(f"{match.name} {query}", blocked):
            continue
        if match.taco_id is not None and match.taco_id in disliked_ids:
            continue
        if food_matcher.normalize(match.name).split()[0] in replaced_families:
            continue
        if _is_unwanted_egg_white(match.name, prefs, result.get("user_text") or ""):
            continue
        # pão no jantar, ou atum no lanche, não: sem refeição do tipo certo
        # ainda ajustável, o alimento não entra
        same_kind = [m for m in meals if is_main(m) == (kind == "principal")]
        if not same_kind:
            continue
        # o que a refeição já tem se resolve por quantidade: nada de reduzir um
        # iogurte e pôr outro iogurte do lado
        family = food_matcher.normalize(match.name).split()[0]
        free = [
            m for m in same_kind
            if all(food_matcher.normalize(f["name"]).split()[0] != family for f in m["foods"])
        ]
        if not free:
            continue
        meat = food_matcher.is_meat_or_fish(match.name)
        replaces = None
        if meat:
            # prato sem carne recebe; prato com carne só TROCA (nunca duas)
            empty = [
                m for m in free
                if not any(food_matcher.is_meat_or_fish(f["name"]) for f in m["foods"]) and not _meatless_by_choice(m, original_meals)
            ]
            if empty:
                meal = min(empty, key=lambda m: sum(f["protein_g"] for f in m["foods"]))
            else:
                trades = [(m, swappable(m)) for m in free]
                trades = [(m, f) for m, f in trades if f]
                if not trades:
                    continue
                # sai a carne mais gorda
                meal, old = max(trades, key=lambda t: t[1]["fat_g"])
                replaces = old["name"]
                # no lugar da carne: porção de verdade, podendo crescer até onde
                # a carne que sai cresceria
                min_g = max(min_g, 60)
                planned_g = next(
                    (f.get("grams") or 0 for o in (original_meals or []) if o["id"] == meal["id"]
                     for f in o["foods"] if f["name"] == replaces), old.get("grams") or 0,
                )
                max_g = max(max_g, round(planned_g * diet_engine._MAX_FACTOR))
        else:
            meal = min(free, key=lambda m: sum(f["protein_g"] for f in m["foods"]))
        scale = min_g / match.grams
        options.append((match.taco_id not in preferred_ids, {
            "meal_id": meal["id"], "max_g": float(max_g), "meat": meat, "replaces": replaces, "own": own,
            "food": {
                "name": match.name, "calories": match.calories * scale, "protein_g": match.protein_g * scale,
                "carbs_g": match.carbs_g * scale, "fat_g": match.fat_g * scale,
                "grams": float(min_g), "quantity": f"{min_g}g",
            },
        }))
    # despensa e favoritos primeiro, o resto na ordem da lista
    return [option for _, option in sorted(options, key=lambda o: o[0])]


def _close_with_additions(
    result: dict, user: CurrentUser, original_meals: list[dict] | None, partial: bool = False,
    scope: str = "all", allow_drop: bool = True,
) -> None:
    """Se o dia ainda está fora da tolerância, fecha recalculando tudo, com
    alimento novo quando só quantidade não basta (ver diet_engine.close_day)."""
    if not result.get("can_top_up"):
        return
    tolerance = diet_engine.calorie_tolerance(result["targets"]["calories"])
    if (
        abs(result.get("remaining_calories") or 0) <= tolerance
        and abs(result.get("remaining_protein_g") or 0) <= diet_engine.MACRO_TOLERANCE_G
        and abs(result.get("remaining_fat_g") or 0) <= diet_engine.FAT_TOLERANCE_G
    ):
        return
    options = _addition_options(result, user, original_meals, scope)
    if scope == "pantry" and not options:
        return
    diet_engine.close_day(result, original_meals, options, partial=partial, allow_drop=allow_drop)


def _close_pantry_first(
    result: dict, user: CurrentUser, original_meals: list[dict] | None, partial: bool = False,
) -> None:
    """Fecha o dia acrescentando primeiro o que a pessoa tem em casa. Com 10
    itens ou mais na despensa e nos favoritos, a lista do motor só entra se isso
    não bastar e tirar um alimento planejado fica por último; com menos, a lista
    já vale desde o começo (a despensa continua na frente)."""
    if _own_foods_count(user) < PANTRY_ENOUGH_ITEMS:
        _close_with_additions(result, user, original_meals, partial=partial)
        return
    if partial:
        # "o máximo possível" só vale com o que ela tem se isso FECHAR o dia;
        # senão o caminho completo (que pode até tirar um alimento) faz melhor.
        trial = copy.deepcopy(result)
        _close_with_additions(trial, user, original_meals, partial=True, scope="pantry", allow_drop=False)
        if _is_closed(trial):
            result.clear()
            result.update(trial)
        else:
            _close_with_additions(result, user, original_meals, partial=True)
        return
    _close_with_additions(result, user, original_meals, scope="pantry", allow_drop=False)
    _close_with_additions(result, user, original_meals, scope="all", allow_drop=False)
    _close_with_additions(result, user, original_meals)
