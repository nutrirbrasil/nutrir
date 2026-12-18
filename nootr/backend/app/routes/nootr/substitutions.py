"""Rotas Nootr, substituições com alimentos estruturados da TACO."""
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from backend.app.auth import CurrentUser, CurrentUserDep
from backend.app.services import (
    ai, day_topup, diet_engine, energy, food_matcher, limits, meal_planning, repository,
)
from backend.app.services.locks import one_at_a_time
from backend.app.services.nutrition import resolve_food

router = APIRouter(prefix="/nootr/substitutions", tags=["Nootr - Substituições"])

# Nome de alimento: o mesmo teto dos alimentos cadastrados no app.
FoodName = Annotated[str, Field(max_length=120)]

ACTION_LABELS = {
    "ate_different": "Comi algo diferente",
    "will_eat_different": "Vou comer algo diferente",
    "missing_food": "Estou em falta",
}

# Lacuna mínima (em gramas) pra considerar que vale a pena tentar um "coringa",
# abaixo disso não compensa incomodar a IA por uma diferença irrelevante.
_MIN_GAP_G = {"proteína": 5.0, "gordura": 5.0, "carboidrato": 10.0}
_GAP_LABELS = {"protein": "proteína", "fat": "gordura", "carb": "carboidrato"}



def _match_to_dict(m: food_matcher.MatchResult) -> dict:
    return {
        "taco_id": m.taco_id,
        "name": m.name,
        "grams": m.grams,
        "calories": m.calories,
        "protein_g": m.protein_g,
        "carbs_g": m.carbs_g,
        "fat_g": m.fat_g,
        "match_confidence": m.confidence,
    }


class FoodIn(BaseModel):
    grams: float = Field(gt=0, le=3000)
    quantity_label: str | None = Field(default=None, max_length=60)
    # Alimento da TACO...
    taco_id: int | None = None
    # ...ou customizado (ex: código de barras): nome + macros por 100g.
    name: str | None = Field(default=None, max_length=120)
    kcal_100g: float | None = Field(default=None, ge=0, le=1000)
    protein_100g: float | None = Field(default=None, ge=0, le=100)
    carbs_100g: float | None = Field(default=None, ge=0, le=100)
    fat_100g: float | None = Field(default=None, ge=0, le=100)


class SubstitutionRequest(BaseModel):
    action: str = Field(description="ate_different | will_eat_different | missing_food")
    meal_id: str | None = Field(default=None, max_length=100)
    foods: list[FoodIn] = Field(default_factory=list, max_length=15)
    # ate_different / will_eat_different: nomes (como salvos na refeição) dos
    # alimentos planejados que a pessoa NÃO comeu, o resto da refeição
    # continua igual. `foods` é o que ela comeu no lugar (pode ficar vazio =
    # "nada no lugar"). Se `skipped_food_names` vier vazio e `foods` tiver
    # itens, é uma adição por cima do planejado (não uma troca).
    skipped_food_names: list[FoodName] = Field(default_factory=list, max_length=15)
    # Só para will_eat_different: refeições que a pessoa já comeu hoje (não
    # dá pra inferir só pelo horário planejado), ficam de fora do reajuste.
    already_eaten_meal_ids: list[Annotated[str, Field(max_length=100)]] = Field(default_factory=list, max_length=10)
    # Só para missing_food: nome (exibido) do alimento da refeição que falta.
    missing_food_name: str | None = Field(default=None, max_length=120)


def _scale_foods(foods_in: list[FoodIn]) -> list[dict]:
    scaled = []
    for food_in in foods_in:
        resolved = resolve_food(food_in)
        if resolved is None:
            raise HTTPException(status_code=400, detail=f"Alimento TACO {food_in.taco_id} não existe")
        scaled.append(resolved)
    return scaled


def _targets_from_profile(user: CurrentUser, day_plan: dict) -> dict:
    """Metas do dia: calorias e macros do perfil (ver energy.day_targets),
    fallback nos totais congelados da própria dieta."""
    profile = repository.get_profile(user) or {}
    return energy.day_targets(
        profile, day_plan["daily_calories"], day_plan["daily_protein_g"],
        day_plan["daily_carbs_g"], day_plan["daily_fat_g"],
    )


@router.get("/missing-food-options")
def missing_food_options(
    food_name: str = Query(min_length=1, max_length=120),
    anchor_kcal: float | None = None,
    meal_name: str = Query(default="", max_length=60),
    user: CurrentUser = CurrentUserDep,
):
    """
    Para "Estou em falta": resolve o perfil de macro do alimento que falta
    (proteína/carboidrato/gordura/misto) e filtra a despensa (preferências
    "costumo ter em casa") por itens do mesmo perfil, essas são as primeiras
    opções mostradas, antes de cair pra busca genérica ou sugestão da IA.

    `anchor_kcal`: calorias reais do alimento que falta NA REFEIÇÃO (a pessoa
    escolhe de um select com a quantidade exata, o frontend manda esse valor
    junto). Sem isso, `find_food` não tem porção nenhuma pra ancorar e cai no
    padrão de 150g pra qualquer alimento sem quantidade no texto (ex: "azeite
    de oliva extravirgem" sozinho), o que pra algo denso calórico como azeite
    (15g reais na dieta) virava 1326kcal em vez dos 133kcal de verdade, e
    inflava junto TODAS as sugestões de despensa ancoradas nesse valor.
    """
    prefs = repository.get_preferences(user) or {}
    pantry_names = prefs.get("pantry", [])
    preferred_ids = food_matcher.preferred_taco_ids([*prefs.get("likes", []), *pantry_names])
    tie_resolver = ai.build_country_tie_resolver((repository.get_profile(user) or {}).get("country") or "BR")
    missing = food_matcher.find_food(
        food_name, anchor_kcal=anchor_kcal, preferred=preferred_ids, tie_resolver=tie_resolver,
        exact_anchor=True,
    )
    profile = food_matcher.missing_role(missing.calories, missing.protein_g, missing.carbs_g, missing.fat_g)

    # Sem barreira de alergia aqui de propósito: a despensa é a própria
    # pessoa dizendo "eu tenho/consumo isso", mesmo que bata com uma alergia
    # cadastrada (ex: "Queijo mussarela" na despensa de quem tem restrição a
    # lactose pode ser uma reação leve que ela sabe que tolera). Igual ao
    # Noo chat quando a PRÓPRIA pessoa nomeia o alimento, é escolha dela, não
    # a IA decidindo por conta própria.
    matches = []
    for name in pantry_names:
        m = food_matcher.find_food(
            name, anchor_kcal=missing.calories or None, preferred=preferred_ids, tie_resolver=tie_resolver,
        )
        # A despensa pode ter cadastrado o PRÓPRIO alimento que está em falta
        # (ex: "frango" na despensa e "Peito de Frango" faltando no almoço):
        # sugerir o mesmo alimento como substituto dele mesmo não faz sentido
        # nenhum, se a pessoa tivesse ele não estaria em falta.
        same_food = (
            (missing.taco_id is not None and m.taco_id == missing.taco_id)
            or food_matcher.normalize(m.name) == food_matcher.normalize(missing.name)
        )
        if same_food or not food_matcher.fits_as_replacement(food_name, m.name):
            continue
        # leite é o único caso em que o papel não decide: desnatado repõe integral
        if food_matcher.normalize(food_name).startswith("leite ") or food_matcher.fills_same_role(
            profile, m.calories, m.protein_g, m.carbs_g, m.fat_g,
        ):
            matches.append(_match_to_dict(m))

    whey = _whey_yogurt_option(prefs, profile, missing.calories or anchor_kcal)
    if whey and all(m["taco_id"] != whey["taco_id"] for m in matches):
        matches.append(whey)

    return {"missing_food": missing.name, "profile": profile, "pantry_matches": _fit_meal(matches, meal_name)}


class AlternativesRequest(BaseModel):
    missing_food_name: str = Field(min_length=1, max_length=120)
    # Calorias reais do alimento que falta NA refeição (o frontend já sabe a
    # quantidade exata, ver missing_food_options acima pro mesmo motivo):
    # sem isso `find_food` não tem porção pra ancorar as sugestões e cada uma
    # cai no padrão genérico de 150g, que pra alimento denso (ex: azeite,
    # queijo) infla a sugestão bem além do que a troca precisa.
    anchor_kcal: float | None = None
    # True no segundo toque ("Buscar novos alimentos"): pede opções diferentes.
    more: bool = False
    meal_name: str = Field(default="", max_length=60)


@router.post("/alternatives")
def suggest_alternatives(body: AlternativesRequest, user: CurrentUser = CurrentUserDep):
    """
    "Outras opções": pergunta pra IA o que pode substituir o item em falta
    (mesma função nutricional) e casa cada sugestão na TACO.

    São no máximo 2 buscas de IA por alimento por dia. A segunda traz opções
    diferentes. Sem direito a busca nova (ou numa tela recarregada), devolve o
    que já tinha sido encontrado, sem chamar a IA.
    """
    key = food_matcher.normalize(body.missing_food_name)[:120] or "alimento"
    today = repository.today_iso()
    with one_at_a_time(user.id, "ia"):
        searches = repository.list_ai_searches(user, today)
        mine = [s for s in searches if s["food_key"] == key]
        role = _missing_role(body)
        found = [m for s in mine for m in s["results"] if _same_role(role, m, body.missing_food_name)]
        if mine and (not body.more or len(mine) >= limits.AI_SEARCHES_PER_FOOD):
            return {
                "suggestions": _fit_meal(found, body.meal_name),
                "searches_left": max(limits.AI_SEARCHES_PER_FOOD - len(mine), 0),
            }
        # Só a busca nova gasta um uso do limite diário, rever o que já veio não.
        day_plan = repository.get_or_create_day_plan(user)
        if day_plan is None:
            raise HTTPException(status_code=409, detail="Monte sua dieta primeiro em /dieta.")
        used, _limit = limits.check_daily_ai(day_plan)

        new = _search_alternatives(body, user, found, role)
        repository.insert_ai_search(user, today, key, new)
        repository.record_ai_use(user, day_plan["id"], used + 1)
        return {
            "suggestions": _fit_meal(found + new, body.meal_name),
            "searches_left": max(limits.AI_SEARCHES_PER_FOOD - len(mine) - 1, 0),
        }


def _missing_role(body: AlternativesRequest) -> str:
    """Macro que o alimento em falta cumpre na refeição."""
    missing = food_matcher.find_food(body.missing_food_name, anchor_kcal=body.anchor_kcal, exact_anchor=True)
    return food_matcher.missing_role(missing.calories, missing.protein_g, missing.carbs_g, missing.fat_g)


# Porção maior que isso não é uma sugestão de troca plausível (468 g de iogurte
# só pra igualar as calorias de um filé de frango).
_MAX_SUGGESTED_GRAMS = 400.0

_WHEY_YOGURT = "Iogurte com whey"


# Gordura pura não repõe um alimento de verdade: ninguém come azeite no lugar
# de pasta de amendoim. Só vale quando o que falta é, ele mesmo, uma gordura dessas.
_PURE_FATS = ("azeite", "oleo", "manteiga", "banha", "margarina", "maionese")


def _same_role(role: str, match: dict, wanted: str = "") -> bool:
    name, asked = food_matcher.normalize(match["name"]), food_matcher.normalize(wanted)
    if any(f in name for f in _PURE_FATS) and not any(f in asked for f in _PURE_FATS):
        return False
    # Sem porção ou sem estar na base (confiança baixa) é chute, não sugestão:
    # uma quinoa que a base não conhece não pode entrar com macros inventados.
    if not match.get("grams") or match.get("match_confidence") == "baixa":
        return False
    if match["grams"] > _MAX_SUGGESTED_GRAMS or not food_matcher.fits_as_replacement(wanted, match["name"]):
        return False
    if asked.startswith("leite "):
        return True
    return food_matcher.fills_same_role(
        role, match["calories"], match["protein_g"], match["carbs_g"], match["fat_g"],
    )


def _fit_meal(items: list[dict], meal_name: str) -> list[dict]:
    """Iogurte com whey é opção de lanche (café da manhã, lanche, ceia), nunca
    de almoço ou jantar. O filtro é só na resposta: a busca guardada continua
    inteira e vale para um lanche com o mesmo alimento em falta."""
    if meal_planning.meal_role(meal_name) == "other":
        return items
    blocked = food_matcher.normalize(_WHEY_YOGURT)
    return [m for m in items if food_matcher.normalize(m["name"]) != blocked]


def _whey_yogurt_option(prefs: dict, role: str, anchor_kcal: float | None) -> dict | None:
    """Quem tem iogurte ou whey (ou os dois) na despensa ou nos favoritos pode
    repor uma fonte de proteína com um pote de iogurte com whey, que rende a
    proteína sem exigir uma porção enorme de iogurte puro."""
    if role != "protein":
        return None
    owned = [food_matcher.normalize(n) for n in [*(prefs.get("pantry") or []), *(prefs.get("likes") or [])]]
    if not any("whey" in n or "iogurte" in n for n in owned):
        return None
    match = food_matcher.find_food(_WHEY_YOGURT, anchor_kcal=anchor_kcal, exact_anchor=True)
    if food_matcher.normalize(match.name) != food_matcher.normalize(_WHEY_YOGURT):
        return None
    return _match_to_dict(match)


def _search_alternatives(
    body: AlternativesRequest, user: CurrentUser, found: list[dict], role: str,
) -> list[dict]:
    """Uma busca de IA, sem repetir o que já foi encontrado (`found`)."""
    prefs = repository.get_preferences(user) or {}
    preferred_ids = food_matcher.preferred_taco_ids([*prefs.get("likes", []), *prefs.get("pantry", [])])
    tie_resolver = ai.build_country_tie_resolver((repository.get_profile(user) or {}).get("country") or "BR")
    try:
        names = ai.suggest_substitutes(
            body.missing_food_name, prefs, exclude=[m["name"] for m in found],
            role="" if food_matcher.normalize(body.missing_food_name).startswith("leite ")
            else food_matcher.role_label(role),
        )
    except ai.AIError as exc:
        raise HTTPException(
            status_code=502, detail="Não consegui buscar sugestões agora, tente de novo em instantes.",
        ) from exc
    allergies = prefs.get("allergies") or []
    disliked_ids = food_matcher.disliked_taco_ids(prefs)
    matched_pairs = [
        (
            name,
            _match_to_dict(
                food_matcher.find_food(
                    name, anchor_kcal=body.anchor_kcal, preferred=preferred_ids, tie_resolver=tie_resolver,
                )
            ),
        )
        for name in names
    ]
    # Última barreira determinística: mesmo com a instrução no prompt, nunca
    # confia só na IA pra alergia (ver food_matcher.matches_allergen). Checa
    # o nome que a IA propôs JUNTO com o alimento casado (concatenados, não
    # um OR de duas checagens separadas): sem isso, um "sem X" que só a
    # descrição original declarava se perdia quando o matcher caía num item
    # genérico (mesmo raciocínio em noo._resolve_added).
    # EXCETO quando a sugestão é um alimento que a própria pessoa já tem nos
    # favoritos/despensa (`preferred_ids`, calculado acima pro desempate de
    # busca): a despensa já não passa pela barreira de alergia em nenhum
    # outro lugar do app (ver missing_food_options), porque a pessoa ter
    # cadastrado o item ali é ela dizendo "eu tenho/consumo isso", mesmo que
    # bata numa alergia registrada. Sem essa exceção, um item que ela mesma
    # cadastrou como favorito nunca voltava como sugestão de troca.
    matches = [
        m for name, m in matched_pairs
        if m["taco_id"] in preferred_ids
        or (
            not food_matcher.matches_allergen(f"{m['name']} {name}", allergies)
            and m["taco_id"] not in disliked_ids
        )
    ]
    # A IA pode repetir mesmo avisada, e nomes diferentes podem cair no mesmo
    # alimento da base: a garantia de "só novidade" é aqui.
    seen = {m.get("taco_id") or food_matcher.normalize(m["name"]) for m in found}
    fresh = []
    for match in matches:
        identity = match.get("taco_id") or food_matcher.normalize(match["name"])
        # A mesma garantia vale pra função: proteína só se repõe com proteína,
        # mesmo que a IA se distraia.
        itself = food_matcher.normalize(match["name"]) == food_matcher.normalize(body.missing_food_name)
        if identity not in seen and not itself and _same_role(role, match, body.missing_food_name):
            seen.add(identity)
            fresh.append(match)
    # no lugar de ovo ou iogurte, carne fica por último (é café ou lanche)
    if not food_matcher.is_meat_or_fish(body.missing_food_name):
        fresh.sort(key=lambda m: food_matcher.is_meat_or_fish(m["name"]))
    whey = _whey_yogurt_option(prefs, role, body.anchor_kcal)
    if whey and (whey.get("taco_id") or whey["name"]) not in seen and _same_role(role, whey, body.missing_food_name):
        fresh.insert(0, whey)
    return fresh


def _macro_gap(missing_food: dict | None, substitute_foods: list[dict]) -> str | None:
    """
    Compara o que os substitutos escolhidos cobrem vs o que o alimento em
    falta contribuía. Devolve o macro (rótulo em português) que ficou mais
    abaixo da metade do que era, ou None se não houver lacuna relevante.
    """
    if not missing_food:
        return None
    sub = {
        "protein": sum(f["protein_g"] for f in substitute_foods),
        "carb": sum(f["carbs_g"] for f in substitute_foods),
        "fat": sum(f["fat_g"] for f in substitute_foods),
    }
    orig = {"protein": missing_food["protein_g"], "carb": missing_food["carbs_g"], "fat": missing_food["fat_g"]}
    gaps = []
    for key, label in _GAP_LABELS.items():
        if orig[key] >= _MIN_GAP_G[label] and sub[key] < orig[key] * 0.5:
            gaps.append((label, orig[key] - sub[key]))
    if not gaps:
        return None
    return max(gaps, key=lambda g: g[1])[0]


def _app_changes(changes: list[dict], day_plan: dict, body: SubstitutionRequest, foods: list[dict]) -> list[dict]:
    """Só o que o app mexeu: o que a pessoa deixou de comer ou comeu a mais é a
    causa, e não pode aparecer na explicação como mudança nossa."""
    meal_name = next((m["name"] for m in day_plan["meals"] if m["id"] == body.meal_id), None)
    hers_out = {*body.skipped_food_names, body.missing_food_name}
    hers_in = {f["name"] for f in foods}
    kept = []
    for meal in changes:
        if meal["meal"] == meal_name:
            items = [
                c for c in meal["changes"]
                if not (c["kind"] == "removed" and c["name"] in hers_out)
                and not (c["kind"] != "removed" and c["name"] in hers_in)
            ]
            meal = {**meal, "changes": items}
        if meal["changes"]:
            kept.append(meal)
    return kept


@router.post("")
def suggest_substitution(body: SubstitutionRequest, user: CurrentUser = CurrentUserDep):
    with one_at_a_time(user.id, "ia"):
        return _apply_substitution(body, user)


def _apply_substitution(body: SubstitutionRequest, user: CurrentUser):
    # O plano do dia já reflete substituições anteriores de hoje: novos ajustes
    # compõem em cima dele, não sobre o template original.
    day_plan = repository.get_or_create_day_plan(user)
    if day_plan is None:
        raise HTTPException(status_code=409, detail="Monte sua dieta primeiro em /dieta.")

    if body.meal_id and not any(m["id"] == body.meal_id for m in day_plan["meals"]):
        raise HTTPException(status_code=404, detail="Refeição não encontrada")

    if body.action in ("ate_different", "will_eat_different") and not body.skipped_food_names and not body.foods:
        raise HTTPException(status_code=400, detail="Sinalize o que não comeu ou o que comeu a mais.")

    used, limit = limits.check_daily_ai(day_plan)
    foods = _scale_foods(body.foods)
    targets = _targets_from_profile(user, day_plan)

    if body.action == "ate_different":
        result = diet_engine.log_ate_different(day_plan, body.skipped_food_names, foods, body.meal_id, targets)
        day_topup.try_day_topup(result, user, day_plan.get("original_meals"))
    elif body.action == "will_eat_different":
        result = diet_engine.log_will_eat_different(
            day_plan, body.skipped_food_names, foods, body.meal_id, body.already_eaten_meal_ids, targets,
        )
        result["will_eat"] = True  # ainda não comeu: vale a exceção do ovo
        day_topup.try_day_topup(result, user, day_plan.get("original_meals"))
    elif body.action == "missing_food":
        if not body.meal_id or not body.missing_food_name:
            raise HTTPException(status_code=400, detail="Informe a refeição e o alimento em falta")

        # "Coringa": se os substitutos escolhidos deixarem a refeição bem
        # abaixo do que o alimento em falta contribuía num macro, pergunta pra
        # IA se algum item da despensa combina com o resto e cobre a lacuna.
        # Não bloqueia, se a IA não achar nada bom, segue só com o que o
        # usuário escolheu.
        meal = next((m for m in day_plan["meals"] if m["id"] == body.meal_id), None)
        missing_food_dict = next((f for f in (meal["foods"] if meal else []) if f["name"] == body.missing_food_name), None)
        wildcard_added = None
        gap_macro = _macro_gap(missing_food_dict, foods)
        if gap_macro and meal:
            wildcard_prefs = repository.get_preferences(user) or {}
            pantry = wildcard_prefs.get("pantry", [])
            if pantry:
                current_names = [f["name"] for f in foods] + [
                    f["name"] for f in meal["foods"] if f["name"] != body.missing_food_name
                ]
                wildcard_name = ai.suggest_wildcard(
                    meal["name"], current_names, gap_macro, wildcard_prefs,
                    missing_food=body.missing_food_name or "",
                )
                if wildcard_name:
                    anchor = max((missing_food_dict or {}).get("calories", 0) * 0.3, 50.0)
                    wildcard_preferred = food_matcher.preferred_taco_ids([*wildcard_prefs.get("likes", []), *pantry])
                    wildcard_tie_resolver = ai.build_country_tie_resolver(
                        (repository.get_profile(user) or {}).get("country") or "BR"
                    )
                    wildcard = food_matcher.find_food(
                        wildcard_name, anchor_kcal=anchor, preferred=wildcard_preferred,
                        tie_resolver=wildcard_tie_resolver,
                    )
                    # Barreira determinística: mesmo com a instrução no prompt
                    # pra nunca sugerir de volta o alimento que a pessoa
                    # acabou de dizer que está em falta, não confia só nisso
                    # (achado testando ao vivo: "estou sem peito de frango"
                    # gerou coringa sugerindo "peito de frango" de volta, a
                    # despensa geral não sabe o que falta especificamente
                    # hoje). Mesma comparação de "é o mesmo alimento" usada em
                    # missing_food_options acima.
                    is_the_missing_food = missing_food_dict is not None and (
                        (missing_food_dict.get("taco_id") is not None and wildcard.taco_id == missing_food_dict.get("taco_id"))
                        or food_matcher.normalize(wildcard.name) == food_matcher.normalize(missing_food_dict.get("name", ""))
                    )
                    # Barreira determinística: o coringa só pode ser um item
                    # que a pessoa JÁ tem na despensa/favoritos, nunca algo
                    # que a IA inventou por conta própria. O papel dela aqui é
                    # escolher QUAL item da despensa e QUANTO, não sugerir um
                    # alimento novo (isso é o "Buscar outros alimentos", uma
                    # ação separada). Sem essa checagem, uma alucinação da IA
                    # (nome parecido mas fora da lista) virava coringa mesmo
                    # assim, contrariando a promessa da própria função.
                    #
                    # Justamente por só poder ser um item real da despensa, a
                    # barreira de alergia não se aplica aqui: a despensa nunca
                    # passa por ela em nenhum outro lugar do app (ver
                    # missing_food_options), porque a pessoa ter cadastrado o
                    # item ali já é ela dizendo que consome, mesmo batendo com
                    # uma alergia registrada.
                    is_pantry_item = wildcard.taco_id in wildcard_preferred
                    if is_pantry_item and not is_the_missing_food:
                        grams = wildcard.grams or 50.0
                        foods.append({
                            "name": wildcard.name, "calories": wildcard.calories,
                            "protein_g": wildcard.protein_g, "carbs_g": wildcard.carbs_g, "fat_g": wildcard.fat_g,
                            "grams": grams, "quantity": f"{round(grams)}g",
                        })
                        wildcard_added = wildcard.name

        try:
            result = diet_engine.log_missing_food(day_plan, body.missing_food_name, body.meal_id, foods, targets)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        if wildcard_added:
            result["wildcard_added"] = wildcard_added
        day_topup.try_day_topup(result, user, day_plan.get("original_meals"))
    else:
        raise HTTPException(status_code=400, detail="Ação inválida")

    # O dado interno do fechamento não sai na resposta.
    result.pop("pre_rebalance_meals", None)

    eaten_description = ", ".join(f'{f["name"]} ({f["quantity"]})' for f in foods)
    if body.action in ("ate_different", "will_eat_different") and body.skipped_food_names:
        skipped_description = ", ".join(body.skipped_food_names)
        description = (
            f"não comeu {skipped_description}, comeu {eaten_description} no lugar"
            if eaten_description else f"não comeu {skipped_description}"
        )
    else:
        description = eaten_description

    # Explicação humana da IA (não bloqueia se a IA estiver fora do ar).
    # Recalcula o diff contra o plano ORIGINAL do dia depois de tudo aplicado
    # (o top-up acima mexe nas refeições depois que o motor já montou o
    # resultado, ver day_topup.try_day_topup), pra explicação e tela mostrarem o
    # conjunto real de alterações.
    result["changes"] = diet_engine.diff_meals(day_plan["meals"], result["adjusted_meals"])

    # "Estou em falta" não é comer: com a chave "comeu" a explicação saía "pra
    # compensar o que você já comeu".
    what = (
        {"estava_em_falta": body.missing_food_name, "vai_usar_no_lugar": description}
        if body.action == "missing_food" else {"comeu": description}
    )
    result["ai_explanation"] = ai.explain_change({
        "acao": ACTION_LABELS.get(body.action, body.action),
        "refeicao_da_pessoa": next((m["name"] for m in day_plan["meals"] if m["id"] == body.meal_id), None),
        **what,
        # O que o motor de fato mexeu (ver diet_engine.diff_meals), é sobre
        # isso que a explicação fala; sem isso ela só descreveria os totais.
        "alteracoes": _app_changes(result.get("changes") or [], day_plan, body, foods),
        "acrescentados_fora_da_despensa": day_topup.outside_pantry_foods(result),
        "antes": result["macros_before"],
        "depois": result["macros_after"],
        "metas": result["targets"],
    })

    # Persiste o plano ajustado do dia e registra a substituição.
    # Guarda como o dia estava antes deste ajuste, pro botão "desfazer"
    # (ver POST /nootr/substitutions/undo).
    repository.update_day_plan_meals(
        user, day_plan["id"], result["adjusted_meals"], previous_meals=day_plan["meals"],
    )
    repository.insert_substitution_log(
        user,
        day_plan["id"],
        day_plan["plan_date"],
        {
            "action": body.action,
            "description": description,
            "meal_id": body.meal_id,
            "matched_food": result.get("matched_food"),
            "match_confidence": result.get("match_confidence"),
            "delta_calories": result.get("delta_calories"),
            "remaining_calories": result.get("remaining_calories"),
            "remaining_protein_g": result.get("remaining_protein_g"),
        },
    )

    # Um ajuste aplicado gasta um uso, não importa quantas chamadas fez por dentro.
    repository.record_ai_use(user, day_plan["id"], used + 1)

    return {
        "remaining": max(limit - used - 1, 0),
        "limit": limit,
        "action": body.action,
        "action_label": ACTION_LABELS.get(body.action, body.action),
        "input": description,
        **result,
    }


@router.post("/undo")
def undo_last_substitution(user: CurrentUser = CurrentUserDep):
    """
    Desfaz o último ajuste do dia, voltando o plano pro estado anterior
    (`day_plans.previous_meals`, gravado a cada substituição).

    É um passo só, pra corrigir um registro que saiu errado (descreveu de um
    jeito, a IA entendeu de outro) sem ter que reconstruir o dia na mão.
    Depois de desfazer, não há mais o que desfazer até o próximo ajuste.
    """
    day_plan = repository.get_day_plan(user)
    if day_plan is None:
        raise HTTPException(status_code=404, detail="Nenhum plano de hoje pra desfazer.")
    previous = day_plan.get("previous_meals")
    if not previous:
        raise HTTPException(status_code=404, detail="Nenhum ajuste recente pra desfazer.")

    restored = repository.undo_day_plan(user, day_plan["id"], previous)
    return {"ok": True, "meals": restored.get("meals", previous)}
