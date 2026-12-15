"""
Top-up do dia: última rede de segurança quando o rebalanceamento normal
(diet_engine._rebalance, incluindo o teto de crescimento por alimento e o
fechamento de calorias dentro da tolerância) não consegue fechar a meta
sozinho, geralmente porque os alimentos ajustáveis já bateram no próprio
teto/piso e não sobra mais quantidade pra mexer.

Compartilhado pelas 3 funções manuais (substitutions.py) e pelo Noo (noo.py),
pra que os dois caminhos garantam a mesma tolerância de calorias.
"""
from backend.app.auth import CurrentUser
from backend.app.services import ai, diet_engine, food_matcher, repository

# Lacuna mínima de proteína/gordura pra valer a pena pedir um ajuste extra
# (adicionar alimento) pra IA: a mesma tolerância de 2g do motor
# (diet_engine.MACRO_TOLERANCE_G), pra cima e pra baixo. A de calorias usa
# diet_engine.calorie_tolerance (10 kcal): o dia não pode fechar fora
# disso. Só a FALTA aciona a IA (ela só adiciona); sobra de proteína/gordura é
# resolvida pelo motor, encolhendo porção (diet_engine.tighten_macros).
_TOPUP_PROTEIN_THRESHOLD = diet_engine.MACRO_TOLERANCE_G
_TOPUP_FAT_THRESHOLD = diet_engine.MACRO_TOLERANCE_G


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
            grams = match.grams or 100.0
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
    ("azeite de oliva", 2, 20, "principal"),
    ("banana prata", 40, 140, "leve"),
    ("clara de ovo cozida", 30, 150, "leve"),
    ("iogurte natural desnatado", 80, 200, "leve"),
    ("pão francês", 50, 100, "leve"),
    ("queijo cottage", 30, 150, "leve"),
    ("atum", 40, 120, "principal"),
    ("castanha de caju", 5, 30, "leve"),
    ("batata cozida", 40, 200, "principal"),
)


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
    _close_with_additions(result, user, original_meals)
    settled = result["adjusted_meals"]
    _try_ai_topup(result, user, original_meals)
    diet_engine.tighten_macros(result, original_meals, allow_removal=False)
    # sem a IA ter mudado nada, repetir a mesma busca só gastaria tempo
    if result["adjusted_meals"] != settled:
        _close_with_additions(result, user, original_meals)
    # não deu para fechar: faz o máximo que dá em vez de deixar como está
    _close_with_additions(result, user, original_meals, partial=True)


def _addition_options(result: dict, user: CurrentUser, original_meals: list[dict] | None = None) -> list[dict]:
    """Os alimentos que podem entrar, cada um já na refeição onde combina (a
    do mesmo tipo com menos proteína hoje) e na porção mínima."""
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

    options = []
    for query, min_g, max_g, kind in _ADDABLE_FOODS:
        match = food_matcher.find_food(query, preferred=preferred_ids, tie_resolver=tie_resolver)
        if match.source == "estimate" or not match.grams:
            continue
        if food_matcher.matches_allergen(f"{match.name} {query}", blocked):
            continue
        if match.taco_id is not None and match.taco_id in disliked_ids:
            continue
        if food_matcher.normalize(match.name).split()[0] in replaced_families:
            continue
        # pão ou clara de ovo no jantar, ou atum no lanche, não: sem refeição do
        # tipo certo ainda ajustável, o alimento não entra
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
        meal = min(free, key=lambda m: sum(f["protein_g"] for f in m["foods"]))
        scale = min_g / match.grams
        options.append((match.taco_id not in preferred_ids, {
            "meal_id": meal["id"], "max_g": float(max_g),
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
) -> None:
    """Se o dia ainda está fora da tolerância, fecha recalculando tudo, com
    alimento novo quando só quantidade não basta (ver diet_engine.close_day)."""
    if not result.get("can_top_up"):
        return
    tolerance = diet_engine.calorie_tolerance(result["targets"]["calories"])
    if (
        abs(result.get("remaining_calories") or 0) <= tolerance
        and abs(result.get("remaining_protein_g") or 0) <= diet_engine.MACRO_TOLERANCE_G
        and abs(result.get("remaining_fat_g") or 0) <= diet_engine.MACRO_TOLERANCE_G
    ):
        return
    diet_engine.close_day(result, original_meals, _addition_options(result, user, original_meals), partial=partial)
