"""
Motor de ajuste de dieta.

Quando o usuário reporta um desvio (comeu/vai comer algo diferente, ou trocou
um ingrediente), a refeição alvo é ajustada por TROCA: só os alimentos
planejados que a pessoa diz que não comeu saem (`skipped_names`), o que ela
comeu no lugar entra (`new_foods`, pode ser vazio = nada no lugar), e tudo
mais que já estava na refeição continua igual, a pessoa nunca precisa
redescrever a refeição inteira, só o que mudou. Depois reajustamos as
PORÇÕES das refeições seguintes do dia buscando DOIS alvos ao mesmo tempo: as
CALORIAS e a PROTEÍNA do dia.

Como um único fator por alimento não permite acertar vários alvos
independentes, separamos os alimentos em grupos (proteico, gorduroso,
carboidrato/outros) e resolvemos, em cascata, sistemas lineares 2x2 pro fator
de cada grupo (ver `_solve_three_group`): calorias e proteína primeiro
(estrutura original), depois, dentro do que sobra, gordura (carboidrato
absorve a folga, é o macro mais elástico numa troca). Alimentos de baixa
densidade calórica (salada, folha) ficam de fora do ajuste de quantidade
(`_is_low_density`), multiplicar a porção deles por 2x quase não muda
calorias e só deixa o prato com quantidade sem sentido. As quantidades
(gramas + rótulo) são atualizadas de verdade, porque a mudança principal é
justamente na quantidade de cada alimento.

A redistribuição entre as refeições ajustáveis NÃO aplica o mesmo fator pra
todas (isso concentrava o ajuste do jeito errado, ex: engordava ainda mais
uma janta que já tinha proteína de sobra e deixava um lanche sem nada).
Em vez disso, cada refeição recebe uma fatia-alvo de calorias/proteína
proporcional ao seu PAPEL (almoço/jantar ~30% cada, demais dividem o resto,
ver services/meal_planning.role_weights) e é resolvida individualmente,
favorecendo quem está mais abaixo da própria meta. Uma segunda passada de
ajuste fino garante que a meta do DIA (a restrição rígida, sem tolerância)
seja batida mesmo quando a distribuição por papel não fecha sozinha (ex:
alguma refeição ficou vazia e não pôde absorver a fatia que lhe cabia). Uma
terceira passada (`_apply_floor_pass`) garante, best-effort, que nenhuma
refeição ajustável fique abaixo do próprio piso (~25% almoço/jantar, ~10% as
demais, ver services/meal_planning.meal_floor_share), redistribuindo só entre
as refeições ajustáveis com folga, sem nunca violar a meta do dia.
"""
import math
from datetime import datetime, time as dt_time
from itertools import combinations
from time import monotonic

from backend.app.services import meal_planning, portion

_MIN_FACTOR = 0.3
_MAX_FACTOR = 1.5
_PROTEIN_GROUP_RATIO = 0.25  # alimento é "proteico" se >=25% das kcal vêm de proteína
_FAT_GROUP_RATIO = 0.35  # dentre os NÃO proteicos, "gorduroso" se >=35% das kcal vêm de gordura
# Abaixo disso (ex: folha, salada, pepino), o alimento fica de fora do ajuste de
# QUANTIDADE: dobrar uma salada quase não muda calorias e só deixa a porção sem
# sentido (ver _solve_group_factors). O déficit que sobraria pra ela recai sobre
# os alimentos de verdade ajustáveis da mesma refeição.
_LOW_DENSITY_KCAL_PER_100G = 40.0


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def _parse_time(value: str) -> dt_time:
    return dt_time.fromisoformat(value)


def _meal_macros(meal: dict) -> dict:
    return {
        "calories": sum(f["calories"] for f in meal["foods"]),
        "protein_g": sum(f["protein_g"] for f in meal["foods"]),
        "carbs_g": sum(f["carbs_g"] for f in meal["foods"]),
        "fat_g": sum(f["fat_g"] for f in meal["foods"]),
    }


def _day_macros(meals: list[dict]) -> dict:
    """Totais do dia + % de cada macro sobre as calorias."""
    total = {"calories": 0.0, "protein_g": 0.0, "carbs_g": 0.0, "fat_g": 0.0}
    for meal in meals:
        m = _meal_macros(meal)
        for k in total:
            total[k] += m[k]
    cals = total["calories"] or 1
    return {
        "calories": round(total["calories"]),
        "protein_g": round(total["protein_g"]),
        "carbs_g": round(total["carbs_g"]),
        "fat_g": round(total["fat_g"]),
        "protein_pct": round(total["protein_g"] * 4 / cals * 100),
        "carbs_pct": round(total["carbs_g"] * 4 / cals * 100),
        "fat_pct": round(total["fat_g"] * 9 / cals * 100),
    }


def _pick_default_meal(diet: dict, forward_looking: bool) -> dict:
    now = datetime.now().time()
    meals = diet["meals"]
    if forward_looking:
        upcoming = [m for m in meals if _parse_time(m["time"]) > now]
        return upcoming[0] if upcoming else meals[-1]
    already = [m for m in meals if _parse_time(m["time"]) <= now]
    return already[-1] if already else meals[0]


def _targets(diet: dict, targets: dict | None) -> dict:
    """Metas do dia: do perfil, se vier; senão os totais da própria dieta."""
    if targets:
        return targets
    return {
        "calories": diet["daily_calories"],
        "protein_g": diet["daily_protein_g"],
        "carbs_g": diet["daily_carbs_g"],
        "fat_g": diet["daily_fat_g"],
    }


def _scale_food(f: dict, factor: float) -> dict:
    """
    Escala um alimento por `factor`. Se ele tem uma medida caseira
    reconhecida (ex: "3 unidades", "2 fatias"), RECALCULA a contagem e
    preserva a medida (ver portion.rescale_quantity), em vez de descartá-la e
    só devolver gramas cruas ("339g"), que além de perder a medida caseira
    também não bate com nenhuma porção real (ex: 339g de ovo). A contagem
    final é capada a um crescimento realista (rescale_quantity) e as gramas
    finais (já arredondadas/capadas) são a base real do reescalonamento de
    calorias/macros, não o `factor` bruto.
    """
    # O que a pessoa disse que comeu (ou vai comer) não é porção a ajustar.
    if f.get("declared"):
        return dict(f)
    grams = f.get("grams")
    if not grams or abs(factor - 1.0) < 1e-4:
        return {
            **f,
            "calories": round(f["calories"] * factor, 1),
            "protein_g": round(f["protein_g"] * factor, 1),
            "carbs_g": round(f["carbs_g"] * factor, 1),
            "fat_g": round(f["fat_g"] * factor, 1),
        }
    new_grams, label = portion.rescale_quantity(f.get("quantity", ""), grams * factor, f.get("name", ""))
    real_factor = new_grams / grams
    return {
        **f,
        "calories": round(f["calories"] * real_factor, 1),
        "protein_g": round(f["protein_g"] * real_factor, 1),
        "carbs_g": round(f["carbs_g"] * real_factor, 1),
        "fat_g": round(f["fat_g"] * real_factor, 1),
        "grams": new_grams,
        "quantity": label,
    }


def _is_protein_food(f: dict) -> bool:
    cal = f["calories"]
    return cal > 0 and (f["protein_g"] * 4 / cal) >= _PROTEIN_GROUP_RATIO


def _solve_two_group(cal_a: float, prot_a: float, cal_b: float, prot_b: float,
                     need_cal: float, need_prot: float) -> tuple[float, float] | None:
    """
    Fatores (a, b) para o grupo proteico (A) e energético (B).

    Prioridade: as CALORIAS do dia batem a meta (sem tolerância pedida pelo
    usuário), é a restrição rígida. Dentro do que sobra de liberdade (a,b
    fisicamente possíveis, entre _MIN_FACTOR e _MAX_FACTOR), escolhemos o
    ponto que deixa a PROTEÍNA o mais perto possível da meta. Isso evita o
    problema do sistema 2x2 "exato": ele podia pedir um fator negativo
    (impossível) quando a proteína que falta não cabe na composição dos
    alimentos restantes sem estourar as calorias.
    """
    if cal_a <= 0 and cal_b <= 0:
        return None

    # Só um grupo com calorias: um único fator disponível, mira as calorias.
    if cal_a <= 0:
        b = _clamp(need_cal / cal_b, _MIN_FACTOR, _MAX_FACTOR)
        return 1.0, b
    if cal_b <= 0:
        a = _clamp(need_cal / cal_a, _MIN_FACTOR, _MAX_FACTOR)
        return a, 1.0

    # Faixa de "a" para a qual existe um "b" no range válido que zera o
    # desvio de calorias: a*cal_a + b*cal_b = need_cal, com b em [MIN,MAX].
    # b(a) = (need_cal - a*cal_a) / cal_b é decrescente em a (cal_a,cal_b>0).
    a_for_b_max = (need_cal - _MAX_FACTOR * cal_b) / cal_a
    a_for_b_min = (need_cal - _MIN_FACTOR * cal_b) / cal_a
    a_lo = _clamp(min(a_for_b_max, a_for_b_min), _MIN_FACTOR, _MAX_FACTOR)
    a_hi = _clamp(max(a_for_b_max, a_for_b_min), _MIN_FACTOR, _MAX_FACTOR)

    if a_lo <= a_hi:
        # Calorias exatas são alcançáveis: dentro de [a_lo, a_hi], minimiza o
        # desvio de proteína. protein(a) = a*prot_a + b(a)*prot_b é linear em a.
        slope = prot_a - prot_b * cal_a / cal_b
        if abs(slope) < 1e-9:
            a = _clamp(1.0, a_lo, a_hi)  # proteína não muda com "a": mexe o mínimo possível
        else:
            a_star = (need_prot - prot_b * need_cal / cal_b) / slope
            a = _clamp(a_star, a_lo, a_hi)
        b = _clamp((need_cal - a * cal_a) / cal_b, _MIN_FACTOR, _MAX_FACTOR)
        return a, b

    # Calorias exatas não são alcançáveis nos limites físicos: escala tudo
    # igual, priorizando bater as calorias o quanto der (fallback honesto).
    f = _clamp(need_cal / (cal_a + cal_b), _MIN_FACTOR, _MAX_FACTOR)
    return f, f


def _is_fat_food(f: dict) -> bool:
    """Dentre os alimentos NÃO proteicos, esse é o "gorduroso" (ex: azeite,
    manteiga, queijo mais gordo). Quem já é proteico (ovo, carne) fica no
    grupo proteico mesmo tendo bastante gordura, ver _solve_three_group."""
    cal = f["calories"]
    return cal > 0 and not _is_protein_food(f) and (f["fat_g"] * 9 / cal) >= _FAT_GROUP_RATIO


def _is_low_density(f: dict) -> bool:
    """Fora do ajuste de porção: baixa densidade calórica, ou quantidade que a
    própria pessoa declarou (ver `_declared`)."""
    if f.get("declared"):
        return True
    grams = f.get("grams")
    if not grams:
        return False
    return (f["calories"] / grams * 100) < _LOW_DENSITY_KCAL_PER_100G


def _solve_three_group(
    foods: list[dict], need_cal: float, need_prot: float, need_fat: float,
) -> list[float] | None:
    """
    Como `_solve_two_group`, mas mira GORDURA também, não só calorias e
    proteína (ver limitação descrita no docstring do módulo). Resolve em dois
    níveis, reaproveitando `_solve_two_group` duas vezes:
    1) separa proteico vs resto mirando (calorias, proteína), exatamente como
       antes, protegendo proteína sem regressão;
    2) dentro do "resto", separa gorduroso vs carboidrato/outros mirando as
       MESMAS calorias que o nível 1 já decidiu pro grupo (não pode mudar,
       senão quebra a meta de calorias do nível 1) e a gordura que falta.
       Carboidrato absorve a folga, é o macro mais elástico numa troca.

    Devolve um fator por alimento (mesma ordem de `foods`), ou None se não
    houver nenhum grupo com calorias > 0 pra ajustar.
    """
    cal_a, prot_a, cal_b, prot_b = _group_totals(foods)
    solution = _solve_two_group(cal_a, prot_a, cal_b, prot_b, need_cal, need_prot)
    if solution is None:
        return None
    a, b = solution

    cal_f = fat_f = cal_c = fat_c = fat_a = 0.0
    for f in foods:
        if _is_protein_food(f):
            fat_a += f["fat_g"]
        elif _is_fat_food(f):
            cal_f += f["calories"]
            fat_f += f["fat_g"]
        else:
            cal_c += f["calories"]
            fat_c += f["fat_g"]

    need_fat_b = need_fat - a * fat_a
    fat_fix = _solve_two_group(cal_f, fat_f, cal_c, fat_c, b * cal_b, need_fat_b)
    f_factor, c_factor = fat_fix if fat_fix is not None else (b, b)

    factors = []
    for food in foods:
        if _is_protein_food(food):
            factors.append(a)
        elif _is_fat_food(food):
            factors.append(f_factor)
        else:
            factors.append(c_factor)
    return factors


def _solve_group_factors(
    foods: list[dict], need_cal: float, need_prot: float, need_fat: float,
) -> list[float] | None:
    """
    Fator de escala por alimento (mesma ordem de `foods`) que faz o grupo
    bater `need_cal` (rígido) e ficar o mais perto possível de `need_prot` E
    `need_fat` ao mesmo tempo (ver `_solve_three_group`). Alimentos de baixa
    densidade calórica (`_is_low_density`) ficam de fora do ajuste, sempre
    fator 1.0, o déficit recai sobre os demais alimentos do grupo.
    """
    scalable_idx = [i for i, f in enumerate(foods) if not _is_low_density(f)]
    if not scalable_idx:
        # Sem NENHUMA alternativa de densidade normal no grupo (ex: refeição
        # é só sopa rala), mexer no que tem é melhor que travar o ajuste.
        scalable_idx = list(range(len(foods)))
    scalable = [foods[i] for i in scalable_idx]
    fixed_idx = set(range(len(foods))) - set(scalable_idx)
    fixed_cal = sum(foods[i]["calories"] for i in fixed_idx)
    fixed_prot = sum(foods[i]["protein_g"] for i in fixed_idx)
    fixed_fat = sum(foods[i]["fat_g"] for i in fixed_idx)

    sub_factors = _solve_three_group(
        scalable, need_cal - fixed_cal, need_prot - fixed_prot, need_fat - fixed_fat,
    )
    if sub_factors is None:
        return None

    factors = [1.0] * len(foods)
    for pos, idx in enumerate(scalable_idx):
        factors[idx] = sub_factors[pos]
    return factors


def _gap_aware_targets(
    remaining: list[dict], weights: list[float], need_cal: float, need_prot: float, need_fat: float,
) -> tuple[list[float], list[float], list[float]]:
    """
    Alvo por refeição pra cada macro (calorias, proteína, gordura), usando o
    peso de papel só como REFERÊNCIA de quem está devendo, nunca como valor
    que precisa bater exato (pedido explícito: o peso de papel decide ONDE
    entra uma adição, não de onde tirar).

    Pra cada macro, calcula o "ideal" de cada refeição (peso de papel × o que
    falta distribuir entre as refeições AJUSTÁVEIS, `need_X`, não a meta do
    dia inteiro, já que uma refeição não ajustável pode já ter consumido uma
    parte) e compara com o que ela JÁ TEM. Se o dia precisa adicionar
    (`need > 0`), só as refeições ABAIXO do próprio ideal entram na jogada,
    recebendo a adição proporcional ao próprio gap (quem está mais longe
    recebe mais, mas ninguém recebe tudo sozinho); quem já está no ideal ou
    acima fica exatamente como está, nunca encolhe pra "compensar". Se
    precisar tirar (`need < 0`, ex: a pessoa comeu algo a mais), o espelho:
    só encolhe quem está ACIMA do ideal, proporcional ao excesso, nunca cresce
    quem está abaixo.

    Quando a quantidade a distribuir é MAIOR que a soma de todos os gaps (ex:
    um desvio grande, sem "espaço de sobra" suficiente nas refeições
    carentes), o excedente é rateado pelo peso de papel entre TODAS as
    refeições (mesmo as que já estavam no ideal), em vez de empilhar tudo
    numa só refeição carente, que criaria um desequilíbrio novo no sentido
    contrário.

    Devolve (alvo_calorias, alvo_proteina, alvo_gordura) por refeição, na
    mesma ordem de `remaining`.
    """
    def _distribute(need_total: float, ideals: list[float], currents: list[float]) -> list[float]:
        # O que precisa ENTRAR ou SAIR do conjunto de refeições ajustáveis é
        # a diferença entre a meta agregada (`need_total`) e o que elas JÁ
        # TÊM somadas, não `need_total` em si (que já inclui o que elas já
        # têm, ver docstring). Confundir os dois inflava a adição pro
        # tamanho do alvo inteiro em vez do que realmente falta.
        delta = need_total - sum(currents)
        if delta > 0:
            gaps = [max(0.0, ideal - cur) for ideal, cur in zip(ideals, currents)]
        elif delta < 0:
            gaps = [max(0.0, cur - ideal) for ideal, cur in zip(ideals, currents)]
        else:
            return list(currents)

        total_gap = sum(gaps)
        amount = abs(delta)
        if total_gap <= 1e-9:
            # Ninguém do lado certo pra preferir (todo mundo já no ideal, ou
            # além dele no sentido que importaria): rateia pelo peso de papel
            # de forma ADITIVA sobre o que cada refeição já tem, nunca
            # substitui o que ela já tinha por um valor absoluto.
            return [cur + delta * w for cur, w in zip(currents, weights)]

        within_gap = min(amount, total_gap)
        leftover = amount - within_gap
        result = []
        for cur, w, gap in zip(currents, weights, gaps):
            add = within_gap * (gap / total_gap) + leftover * w
            result.append(cur + add if delta > 0 else cur - add)
        return result

    ideal_cal = [w * need_cal for w in weights]
    ideal_prot = [w * need_prot for w in weights]
    ideal_fat = [w * need_fat for w in weights]
    current_cal = [_meal_macros(m)["calories"] for m in remaining]
    current_prot = [_meal_macros(m)["protein_g"] for m in remaining]
    current_fat = [_meal_macros(m)["fat_g"] for m in remaining]

    target_cal = _distribute(need_cal, ideal_cal, current_cal)
    target_prot = _distribute(need_prot, ideal_prot, current_prot)
    target_fat = _distribute(need_fat, ideal_fat, current_fat)
    return target_cal, target_prot, target_fat


def _meals_after(meals: list[dict], meal_id: str) -> set[str]:
    """IDs das refeições que vêm depois de `meal_id` na ordem da lista."""
    idx = next(i for i, m in enumerate(meals) if m["id"] == meal_id)
    return {m["id"] for m in meals[idx + 1:]}


def _group_totals(foods: list[dict]) -> tuple[float, float, float, float]:
    """(cal_proteico, prot_proteico, cal_energetico, prot_energetico) de uma lista de alimentos."""
    cal_a = prot_a = cal_b = prot_b = 0.0
    for f in foods:
        if _is_protein_food(f):
            cal_a += f["calories"]
            prot_a += f["protein_g"]
        else:
            cal_b += f["calories"]
            prot_b += f["protein_g"]
    return cal_a, prot_a, cal_b, prot_b


def _apply_floor_pass(
    remaining: list[dict], adjusted_by_id: dict[str, dict], solvable_ids: list[str], targets: dict,
) -> bool:
    """
    3ª passada: garante o piso de cada papel (~25% almoço/jantar, ~10% as
    demais, ver meal_planning.meal_floor_share) redistribuindo calorias E
    proteína só ENTRE as próprias refeições ajustáveis que sobraram com folga
    acima do próprio piso, o suficiente pra cobrir o déficit sem sobrar nem
    faltar (soma líquida movida é zero), então a meta do dia (a restrição
    rígida das passadas 1/2) nunca é afetada por esta passada. Se não houver
    folga suficiente (ex: um desvio grande mais cedo já deixou o resto do dia
    apertado), cobre só uma fração proporcional do déficit e aceita o
    resultado parcial, nunca viola a meta do dia pra perseguir o piso.
    """
    if len(solvable_ids) < 2:
        return False

    name_by_id = {m["id"]: m["name"] for m in remaining}
    cal_by_id: dict[str, float] = {}
    prot_by_id: dict[str, float] = {}
    floor_cal_by_id: dict[str, float] = {}
    floor_prot_by_id: dict[str, float] = {}
    for mid in solvable_ids:
        mm = _meal_macros(adjusted_by_id[mid])
        cal_by_id[mid] = mm["calories"]
        prot_by_id[mid] = mm["protein_g"]
        share = meal_planning.meal_floor_share(name_by_id[mid])
        floor_cal_by_id[mid] = share * targets["calories"]
        floor_prot_by_id[mid] = share * targets["protein_g"]

    def _redistribute(current: dict[str, float], floor: dict[str, float]) -> dict[str, float]:
        deficits = {mid: max(0.0, floor[mid] - current[mid]) for mid in solvable_ids}
        surpluses = {mid: max(0.0, current[mid] - floor[mid]) for mid in solvable_ids}
        total_deficit = sum(deficits.values())
        total_surplus = sum(surpluses.values())
        if total_deficit <= 1e-6 or total_surplus <= 1e-6:
            return {mid: 0.0 for mid in solvable_ids}
        amount = min(total_deficit, total_surplus)
        return {
            mid: deficits[mid] * (amount / total_deficit) - surpluses[mid] * (amount / total_surplus)
            for mid in solvable_ids
        }

    delta_cal = _redistribute(cal_by_id, floor_cal_by_id)
    delta_prot = _redistribute(prot_by_id, floor_prot_by_id)
    if all(abs(v) < 1e-6 for v in delta_cal.values()) and all(abs(v) < 1e-6 for v in delta_prot.values()):
        return False

    changed = False
    for mid in solvable_ids:
        if abs(delta_cal[mid]) < 1e-6 and abs(delta_prot[mid]) < 1e-6:
            continue
        foods = adjusted_by_id[mid]["foods"]
        cal_a, prot_a, cal_b, prot_b = _group_totals(foods)
        solution = _solve_two_group(
            cal_a, prot_a, cal_b, prot_b,
            cal_by_id[mid] + delta_cal[mid], prot_by_id[mid] + delta_prot[mid],
        )
        if solution is None:
            continue
        a, b = solution
        if abs(a - 1) >= 0.001 or abs(b - 1) >= 0.001:
            changed = True
        adjusted_by_id[mid] = {
            **adjusted_by_id[mid],
            "foods": [_scale_food(f, a if _is_protein_food(f) else b) for f in foods],
        }
    return changed


# Nenhuma refeição pode concentrar mais que essa fração da proteína do DIA
# INTEIRO (ex: jantar com 101g de proteína num dia de meta 159g é 63%, acima
# do teto), teto absoluto, não relativo ao peso de papel da própria refeição
# (um teto relativo ao peso de papel deixava passar esse exato caso: o peso
# de papel do jantar já é alto por design, "fatia justa" dele já era grande
# o bastante pra disfarçar a concentração).
_PROTEIN_MAX_MEAL_SHARE = 0.5


def _apply_protein_ceiling_pass(
    remaining: list[dict], adjusted_by_id: dict[str, dict], solvable_ids: list[str], targets: dict,
) -> bool:
    """
    4ª passada: se uma refeição ficou com mais de `_PROTEIN_MAX_MEAL_SHARE`
    (50%) da proteína do DIA inteiro, mas outra refeição ajustável ainda tem
    espaço abaixo desse mesmo teto, move o excedente de uma pra outra: cresce
    o grupo proteico de quem está abaixo, encolhe o de quem está acima,
    compensando com o grupo carboidrato/outros de cada uma pra manter as
    CALORIAS de cada refeição intactas (só redistribui a PROTEÍNA entre elas,
    não mexe no total do dia). Best-effort, como `_apply_floor_pass`: se não
    houver folga suficiente, corrige só uma fração e aceita o resultado
    parcial.
    """
    if len(solvable_ids) < 2:
        return False

    cap = _PROTEIN_MAX_MEAL_SHARE * targets["protein_g"]
    prot_by_id = {mid: _meal_macros(adjusted_by_id[mid])["protein_g"] for mid in solvable_ids}
    surpluses = {mid: max(0.0, prot_by_id[mid] - cap) for mid in solvable_ids}
    room = {mid: max(0.0, cap - prot_by_id[mid]) for mid in solvable_ids}
    total_surplus = sum(surpluses.values())
    total_room = sum(room.values())
    if total_surplus <= 1e-6 or total_room <= 1e-6:
        return False
    amount = min(total_surplus, total_room)
    delta_prot = {
        mid: room[mid] * (amount / total_room) - surpluses[mid] * (amount / total_surplus)
        for mid in solvable_ids
    }
    if all(abs(v) < 1e-6 for v in delta_prot.values()):
        return False

    changed = False
    for mid in solvable_ids:
        if abs(delta_prot[mid]) < 1e-6:
            continue
        foods = adjusted_by_id[mid]["foods"]
        cal_a, prot_a, cal_b, prot_b = _group_totals(foods)
        current_cal = cal_a + cal_b
        solution = _solve_two_group(cal_a, prot_a, cal_b, prot_b, current_cal, prot_by_id[mid] + delta_prot[mid])
        if solution is None:
            continue
        a, b = solution
        if abs(a - 1) >= 0.001 or abs(b - 1) >= 0.001:
            changed = True
        adjusted_by_id[mid] = {
            **adjusted_by_id[mid],
            "foods": [_scale_food(f, a if _is_protein_food(f) else b) for f in foods],
        }
    return changed


# Um alimento que precisou crescer perto do próprio teto pra fechar a meta
# quase sempre virou uma porção pouco realista (ex: 300ml de leite virando
# 750ml), mesmo estando matematicamente "certo". É informativo demais pra só
# aceitar calado, ver `_rebalance`/`day_topup.try_day_topup`: quando isso
# acontece, vale perguntar pra IA se existe uma escolha mais sensata (outro
# alimento, ou o mesmo em quantidade menor) em vez de aceitar a porção extrema.
_NEAR_CEILING_FACTOR = _MAX_FACTOR - 0.2


def _extend_baseline_with_untracked(original_meals: list[dict], meals: list[dict]) -> list[dict]:
    """
    Um alimento ADICIONADO hoje (Noo ou substituição manual) não existe em
    `original_meals` (a porção do dia ANTES de qualquer ajuste, nunca
    reescrita, ver repository.get_or_create_day_plan): `_cap_total_growth`
    não acha `before` pra ele e o deixa crescer sem teto num ajuste FUTURO do
    mesmo dia. Ex real: "comi queijo no lanche" adiciona 40g; numa mensagem
    seguinte, "vou pular o jantar" redistribui as calorias do jantar entre as
    OUTRAS refeições (agora incluindo o lanche já ajustado), e o queijo
    inflava pra 120g (3x, bem além de _MAX_FACTOR) porque não tinha
    referência nenhuma pra comparar.

    Sem reescrever `original_meals` (o teto continua sendo o do DIA inteiro
    pros alimentos que JÁ tinham baseline, evitando a composição entre
    passadas que o teto existe pra evitar), completa só os alimentos
    FALTANTES com a quantidade que `meals` (o estado vigente ANTES deste
    ajuste, que já reflete turnos anteriores de hoje) já tinha pra eles. Um
    alimento adicionado NESTE MESMO turno continua sem teto (não está nem em
    `original_meals` nem em `meals`), o que é o esperado: a quantidade que a
    pessoa/IA acabou de escolher pra ele não é "crescimento" de nada.
    """
    meals_by_id = {m["id"]: m for m in meals}
    extended = []
    for meal in original_meals:
        current = meals_by_id.get(meal["id"])
        if current is None:
            extended.append(meal)
            continue
        known_names = {f["name"] for f in meal["foods"]}
        extra = [f for f in current["foods"] if f["name"] not in known_names]
        extended.append({**meal, "foods": [*meal["foods"], *extra]} if extra else meal)
    return extended


def _cap_total_growth(baseline: list[dict], adjusted_by_id: dict[str, dict]) -> list[str]:
    """
    Limita o crescimento ACUMULADO de cada alimento a `_MAX_FACTOR` sobre
    `baseline` (a porção ORIGINAL do dia, antes de qualquer ajuste, ver
    `original_meals` em `_rebalance`). Muda `adjusted_by_id` in-place e
    devolve os nomes dos alimentos que chegaram perto do teto (ver
    `_NEAR_CEILING_FACTOR`), úteis pra sinalizar que vale revisão da IA.

    Cada passada respeita o próprio teto, mas os tetos se compõem: três
    passadas de 2,5x davam até 15x, e um arroz de 150g virava 915g pra
    absorver sozinho um desvio grande. Porção irreal é pior que meta
    imperfeita, então o teto vale sobre o total. Além disso, o baseline
    precisa ser o do DIA inteiro, não o da última mensagem/ajuste: se cada
    conversa recalculasse o teto sobre o resultado da conversa anterior, o
    limite continuaria valendo passada a passada mas o alimento cresceria
    sem fim ao longo de várias mensagens no mesmo dia. O que não couber aqui
    fica como diferença honesta no fim do dia (ver `remaining_calories`), que
    é o mesmo caminho de quando não há refeição ajustável.
    """
    original_by_id = {m["id"]: {f["name"]: f for f in m["foods"]} for m in baseline}
    near_ceiling: list[str] = []
    for meal_id, meal in adjusted_by_id.items():
        originals = original_by_id.get(meal_id, {})
        capped = []
        for food in meal["foods"]:
            before = originals.get(food["name"])
            grams_before = (before or {}).get("grams") or 0
            grams_now = food.get("grams") or 0
            if food.get("declared"):
                capped.append(food)
            elif grams_before and grams_now > grams_before * _MAX_FACTOR:
                capped.append(_scale_food_at_bound(before, _MAX_FACTOR, ceiling=True))
                near_ceiling.append(food["name"])
            elif grams_before and grams_now < grams_before * _MIN_FACTOR:
                # Mesmo problema do teto acima, só que no piso: passadas
                # internas do rebalanceamento (ex: _apply_protein_ceiling_pass,
                # que troca calorias entre o grupo proteico e o resto DENTRO
                # de uma refeição) respeitam _MIN_FACTOR relativo ao estado
                # JÁ encolhido por uma passada anterior, não ao original do
                # dia, então o encolhimento composto pode passar longe do
                # piso (ex: pão de forma indo a 40g quando o piso real sobre
                # os 150g originais era 45g). Restaura pro piso, igual o teto.
                capped.append(_scale_food_at_bound(before, _MIN_FACTOR, ceiling=False))
            else:
                capped.append(food)
                if grams_before and grams_now >= grams_before * _NEAR_CEILING_FACTOR:
                    near_ceiling.append(food["name"])
        adjusted_by_id[meal_id] = {**meal, "foods": capped}
    return near_ceiling


def _scale_food_at_bound(before: dict, factor: float, ceiling: bool) -> dict:
    """
    Como `_scale_food`, mas GARANTE que o resultado não fura o limite que
    ele deveria restaurar (`grams_before * factor`).

    `_scale_food` passa pela medida caseira (`portion.rescale_quantity`,
    ex: "unidade" pro ovo) que ARREDONDA pra contagem inteira mais próxima
    daquele alimento. Quando o tamanho da unidade não divide o alvo
    igualzinho (ex: ovo = 50g/unidade, alvo = 180g = 3,6 unidades), o
    arredondamento pode passar do teto pro lado errado (180/50 = 3,6 vira 4
    unidades = 200g, 20g além do teto que essa função deveria estar
    IMPONDO). Como essa é a última passada de segurança, não dá pra confiar
    de novo em `_scale_food` pro valor final: calcula a gramagem do limite
    direto (proporção simples sobre o alimento original), sem passar pela
    contagem de unidade. O rótulo vira gramas cru ("180g") só nesse caso
    extremo, porção irreal é pior que rótulo bonito (mesmo critério do
    resto desta função).
    """
    grams_before = before.get("grams") or 0
    if not grams_before:
        return _scale_food(before, factor)
    bound = grams_before * factor
    ratio = bound / grams_before
    # quando o limite cai numa contagem exata ("3 unidades"), mantém a medida
    unit_grams, label = portion.rescale_quantity(before.get("quantity", ""), bound, before.get("name", ""))
    return {
        **before,
        "grams": round(bound, 1),
        "quantity": label if abs(unit_grams - bound) < 0.5 else f"{round(bound)}g",
        "calories": round(before["calories"] * ratio, 1),
        "protein_g": round(before["protein_g"] * ratio, 1),
        "carbs_g": round(before["carbs_g"] * ratio, 1),
        "fat_g": round(before["fat_g"] * ratio, 1),
    }


def _protein_or_fat_capped(near_ceiling: list[str], adjusted_by_id: dict[str, dict]) -> bool:
    """True se algum nome em `near_ceiling` (ver `_cap_total_growth`) é hoje
    um alimento proteico ou gorduroso, sinal de que a folga de calorias que
    sobrou é porque ELE bateu no teto, não porque o dia tinha espaço de
    verdade. Usado por `_rebalance` pra impedir `_enforce_calorie_tolerance`
    de tapar esse buraco com carboidrato (ver o parâmetro
    `protein_or_fat_capped` lá)."""
    if not near_ceiling:
        return False
    names = set(near_ceiling)
    return any(
        f["name"] in names and (_is_protein_food(f) or _is_fat_food(f))
        for meal in adjusted_by_id.values()
        for f in meal["foods"]
    )


def cap_meal_growth(
    baseline_meals: list[dict], meals: list[dict], fallback_meals: list[dict] | None = None,
) -> list[dict]:
    """
    Wrapper público de `_cap_total_growth` pra quem NÃO passa pelo
    `_rebalance` (ver `day_topup.try_day_topup`): o "coringa" de IA adiciona
    alimento numa refeição por fora do motor principal, e `apply_meal_changes`
    FUNDE um alimento novo com um existente de mesmo nome (`merge_foods`),
    sem qualquer teto. Sem isso, "adicione mais arroz" empilhado em cima de
    um arroz que o rebalanceamento normal já tinha crescido passava longe do
    teto de porção realista (ex: 270g virando 675g, 2,5x, mesmo com o teto
    em 2x). Aplica o MESMO teto sobre a porção ORIGINAL do dia.

    `fallback_meals`: mesmo raciocínio de `_extend_baseline_with_untracked`
    (ver lá): um alimento adicionado num turno ANTERIOR de hoje não está em
    `baseline_meals` (o original do dia), então usa a quantidade que ele já
    tinha em `fallback_meals` (o estado vigente ANTES deste top-up) como
    referência, em vez de ficar sem teto nenhum.
    """
    if fallback_meals is not None:
        baseline_meals = _extend_baseline_with_untracked(baseline_meals, fallback_meals)
    baseline_by_id = {m["id"]: m for m in baseline_meals}
    adjusted_by_id = {m["id"]: m for m in meals}
    _cap_total_growth(list(baseline_by_id.values()), adjusted_by_id)
    capped = [adjusted_by_id.get(m["id"], m) for m in meals]
    if fallback_meals is None:
        return capped
    # O teto vale pro que o top-up ACRESCENTOU. O que já estava no dia fica
    # como estava: sem isto, quem dizia ter comido 500g de arroz via 150g.
    previous = {(m["id"], f["name"]): f for m in fallback_meals for f in m["foods"]}
    current = {(m["id"], f["name"]): f for m in meals for f in m["foods"]}

    def keep(meal_id: str, food: dict) -> dict:
        key = (meal_id, food["name"])
        before = previous.get(key)
        if before is None or not before.get("grams"):
            return food
        if current[key].get("grams") == before["grams"]:
            return current[key]
        return before if (food.get("grams") or 0) < before["grams"] else food

    return [{**m, "foods": [keep(m["id"], f) for f in m["foods"]]} for m in capped]


def is_low_density_food(f: dict) -> bool:
    """Wrapper público de `_is_low_density` pra quem não passa pelo
    `_rebalance` (ver `day_topup.try_day_topup`)."""
    return _is_low_density(f)


_CALORIE_TOLERANCE_KCAL = 10.0  # o dia nunca pode fechar mais de 10 kcal longe da meta


def calorie_tolerance(target_calories: float) -> float:
    """Máximo aceitável de diferença entre o dia e a meta de calorias: 10 kcal,
    pra cima e pra baixo, qualquer que seja a meta (antes era 2%, que numa meta
    de 2.600 kcal deixava passar ~52 kcal). Usado tanto aqui (ver
    `_enforce_calorie_tolerance`) quanto pelas rotas pra decidir se vale a pena
    pedir um top-up à IA. O argumento fica pra não mudar quem já chama."""
    return _CALORIE_TOLERANCE_KCAL


def _enforce_calorie_tolerance(
    baseline: list[dict], adjusted_by_id: dict[str, dict], fixed_calories: float, target_calories: float,
    protein_or_fat_capped: bool = False,
) -> bool:
    """
    Última rede de segurança: o dia SEMPRE tem que fechar dentro da tolerância de
    calorias (`calorie_tolerance`, 10 kcal). O `_cap_total_growth`
    protege contra porção irreal, mas podia deixar sobrar uma diferença
    grande sem ninguém cobrir depois, e "meta imperfeita" não é aceitável
    aqui, diferente do piso de proteína (`_apply_floor_pass`), que é
    best-effort.

    Distribui o resíduo PROPORCIONALMENTE entre os alimentos das refeições
    ajustáveis que ainda têm espaço (entre o piso de _MIN_FACTOR e o teto de
    _MAX_FACTOR sobre a porção original do dia, ver `baseline`), em vez de
    concentrar tudo num alimento só. Em poucas passadas (alimentos que batem
    no próprio limite numa passada sobram pra quem ainda tem espaço na
    próxima). Se ninguém tiver mais espaço, aceita o resultado (caso raro:
    todo mundo já está no teto/piso), o mesmo comportamento de antes.

    `protein_or_fat_capped`: true quando `_cap_total_growth` travou um
    alimento proteico ou gorduroso no próprio teto (ver `_rebalance`). Nesse
    caso, se FALTAR calorias (`deviation > 0`), a folga NÃO pode ser
    preenchida com alimento de carboidrato: isso "fecharia" o dia por fora,
    mas jogaria o carboidrato acima da própria meta escondendo que quem
    devia crescer (proteína/gordura) não coube no teto. Melhor deixar a
    diferença sobrar honestamente em `remaining_calories`/`remaining_protein_g`
    pro `day_topup` cobrir com um alimento de verdade, em vez de fingir que
    fechou trocando um macro por outro. Só restringe o lado "faltando"
    (`deviation > 0`): sobra de calorias (`deviation < 0`, dia passou da
    meta) continua podendo cortar de qualquer alimento, cortar carboidrato
    primeiro não empurra proteína/gordura pra baixo do que já foi fechado.
    """
    tolerance = calorie_tolerance(target_calories)
    baseline_by_id = {
        m["id"]: {f["name"]: f.get("grams") or 0 for f in m["foods"]} for m in baseline
    }
    changed = False

    for _ in range(4):
        current = fixed_calories + sum(
            f["calories"] for meal in adjusted_by_id.values() for f in meal["foods"]
        )
        deviation = target_calories - current
        if abs(deviation) <= tolerance:
            return changed

        restrict_to_protein_fat = protein_or_fat_capped and deviation > 0
        candidates = []  # (meal_id, food_index, room_kcal)
        for mid, meal in adjusted_by_id.items():
            originals = baseline_by_id.get(mid, {})
            for i, food in enumerate(meal["foods"]):
                if _is_low_density(food):
                    continue
                if restrict_to_protein_fat and not (_is_protein_food(food) or _is_fat_food(food)):
                    continue
                grams = food.get("grams")
                kcal_per_g = food["calories"] / grams if grams else 0
                if not grams or kcal_per_g <= 0:
                    continue
                original = originals.get(food["name"]) or grams
                if deviation > 0:
                    room_grams = original * _MAX_FACTOR - grams
                else:
                    room_grams = grams - original * _MIN_FACTOR
                if room_grams > 0.5:
                    candidates.append((mid, i, room_grams * kcal_per_g))

        if not candidates:
            return changed

        total_room = sum(room for _, _, room in candidates)
        share = min(1.0, abs(deviation) / total_room)
        sign = 1 if deviation > 0 else -1
        for mid, i, room in candidates:
            food = adjusted_by_id[mid]["foods"][i]
            grams = food["grams"]
            add_kcal = sign * room * share
            new_grams = grams + add_kcal / (food["calories"] / grams)
            adjusted_by_id[mid]["foods"][i] = _scale_food(food, new_grams / grams)
        changed = True

    return changed


def _rebalance(
    meals: list[dict], adjustable_ids: set[str], targets: dict, original_meals: list[dict] | None = None,
) -> tuple[list[dict], bool, bool, list[str], list[str]]:
    """
    Ajusta as porções das refeições em `adjustable_ids` para o dia bater as
    CALORIAS e a PROTEÍNA do alvo ao mesmo tempo (grupos proteico/energético).
    Devolve (refeições, rebalanceou?, havia refeição ajustável?), o terceiro
    valor diferencia "não havia nada pra ajustar" de "havia, mas o fator ficou
    ~1 (já estava dentro da meta)", pra decidir se vale a pena tentar um
    ajuste extra (adicionar/remover alimento) além da escala de quantidade.

    `original_meals`: porção original do dia (antes de qualquer ajuste hoje),
    usada só como teto do `_cap_total_growth` (ver lá o porquê). Se não vier
    (chamadas antigas, testes), usa o próprio `meals` recebido aqui, que é o
    comportamento anterior.

    Em vez de aplicar o MESMO fator a todas as refeições ajustáveis (o que
    concentrava calorias/proteína ainda mais na refeição que já tinha mais),
    cada refeição recebe uma fatia-alvo proporcional ao seu papel (almoço e
    jantar ~30% do dia cada, as demais dividem o resto, ver
    services/meal_planning.role_weights) e é resolvida sozinha, o que
    favorece naturalmente quem está mais abaixo da própria meta. Uma segunda
    passada corrige o resíduo (ex: uma refeição vazia não conseguiu absorver
    a fatia que lhe cabia) pra garantir a meta do DIA, que é a restrição
    rígida, sem tolerância.
    """
    remaining = [m for m in meals if m["id"] in adjustable_ids]
    had_adjustable = bool(remaining)
    if not remaining:
        return meals, False, False, [], []

    consumed = {"calories": 0.0, "protein_g": 0.0, "fat_g": 0.0}
    for m in meals:
        if m["id"] not in adjustable_ids:
            mm = _meal_macros(m)
            consumed["calories"] += mm["calories"]
            consumed["protein_g"] += mm["protein_g"]
            consumed["fat_g"] += mm["fat_g"]

    need_cal = targets["calories"] - consumed["calories"]
    need_prot = targets["protein_g"] - consumed["protein_g"]
    need_fat = targets["fat_g"] - consumed["fat_g"]

    weights = meal_planning.role_weights(
        [m["name"] for m in remaining], all_meal_names=[m["name"] for m in meals],
    )
    target_cal, target_prot, target_fat = _gap_aware_targets(
        remaining, weights, need_cal, need_prot, need_fat,
    )

    adjusted_by_id: dict[str, dict] = {}
    changed = False
    solvable_ids: list[str] = []

    # 1ª passada: aloca a fatia-alvo de cada refeição (peso de papel só decide
    # ONDE entra a diferença, nunca de onde tirar, ver _gap_aware_targets) e
    # resolve individualmente.
    for m, target_cal_m, target_prot_m, target_fat_m in zip(remaining, target_cal, target_prot, target_fat):
        factors = _solve_group_factors(m["foods"], target_cal_m, target_prot_m, target_fat_m)
        if factors is None:
            # Refeição vazia ou só com alimentos de baixa densidade, sua
            # fatia sobra pra a 2ª passada redistribuir entre as demais.
            adjusted_by_id[m["id"]] = m
            continue
        if any(abs(fac - 1) >= 0.02 for fac in factors):
            changed = True
        solvable_ids.append(m["id"])
        adjusted_by_id[m["id"]] = {
            **m,
            "foods": [_scale_food(f, fac) for f, fac in zip(m["foods"], factors)],
        }

    # 2ª passada: ajuste fino global só nas refeições que sobraram com
    # alimentos utilizáveis, pra fechar exatamente a meta do dia mesmo quando
    # a distribuição por papel não fecha sozinha.
    achieved_cal = consumed["calories"]
    achieved_prot = consumed["protein_g"]
    achieved_fat = consumed["fat_g"]
    for m in remaining:
        mm = _meal_macros(adjusted_by_id[m["id"]])
        achieved_cal += mm["calories"]
        achieved_prot += mm["protein_g"]
        achieved_fat += mm["fat_g"]
    residual_cal = targets["calories"] - achieved_cal
    residual_prot = targets["protein_g"] - achieved_prot
    residual_fat = targets["fat_g"] - achieved_fat

    if solvable_ids and (abs(residual_cal) > 3 or abs(residual_prot) > 1):
        # Mesma lógica gap-aware da 1ª passada (nunca encolhe quem já está no
        # próprio ideal ou acima), não um solve combinado de todos os
        # alimentos num pool só: um fator único por grupo aplicado a TODAS as
        # refeições ajustáveis juntas (o que fazia antes) reintroduzia
        # exatamente o encolhimento que a 1ª passada tinha acabado de evitar
        # (ex: o resíduo de arredondamento de unidade discreta reabria espaço
        # pra "corrigir" a proteína do jantar de volta pro peso de papel).
        solvable_meals = [adjusted_by_id[mid] for mid in solvable_ids]
        solvable_weights = meal_planning.role_weights(
            [m["name"] for m in solvable_meals], all_meal_names=[m["name"] for m in meals],
        )
        # _gap_aware_targets espera a meta AGREGADA do conjunto (não o
        # resíduo isolado), pra calcular internamente delta = meta - o que
        # elas já têm somadas; soma o resíduo de volta ao que as solváveis já
        # têm agora pra reconstituir essa meta agregada.
        solvable_cal_now = sum(_meal_macros(m)["calories"] for m in solvable_meals)
        solvable_prot_now = sum(_meal_macros(m)["protein_g"] for m in solvable_meals)
        solvable_fat_now = sum(_meal_macros(m)["fat_g"] for m in solvable_meals)
        fix_target_cal, fix_target_prot, fix_target_fat = _gap_aware_targets(
            solvable_meals, solvable_weights,
            solvable_cal_now + residual_cal, solvable_prot_now + residual_prot, solvable_fat_now + residual_fat,
        )
        for mid, t_cal, t_prot, t_fat in zip(solvable_ids, fix_target_cal, fix_target_prot, fix_target_fat):
            foods = adjusted_by_id[mid]["foods"]
            fix_factors = _solve_group_factors(foods, t_cal, t_prot, t_fat)
            if fix_factors is None:
                continue
            if any(abs(fac - 1) >= 0.001 for fac in fix_factors):
                changed = True
            adjusted_by_id[mid] = {
                **adjusted_by_id[mid],
                "foods": [_scale_food(f, fac) for f, fac in zip(foods, fix_factors)],
            }

    if _apply_floor_pass(remaining, adjusted_by_id, solvable_ids, targets):
        changed = True

    cap_source = _extend_baseline_with_untracked(original_meals, meals) if original_meals is not None else meals
    cap_baseline = [m for m in cap_source if m["id"] in adjustable_ids]
    near_ceiling = _cap_total_growth(cap_baseline, adjusted_by_id)

    # O teto de crescimento acima pode ter deixado o dia longe da meta de
    # calorias de novo; fecha essa diferença (dentro do que os alimentos
    # ainda suportam) antes de aceitar o resultado. Sempre depois do teto,
    # nunca antes, senão essa passada é que estouraria o teto. Se quem bateu
    # no teto foi proteína/gordura, a folga não pode ser tapada com
    # carboidrato (ver docstring de `_enforce_calorie_tolerance`).
    if _enforce_calorie_tolerance(
        cap_baseline, adjusted_by_id, consumed["calories"], targets["calories"],
        protein_or_fat_capped=_protein_or_fat_capped(near_ceiling, adjusted_by_id),
    ):
        changed = True

    # Proteína por último: as passadas acima mexem em calorias sem saber de
    # proteína (ex: _enforce_calorie_tolerance pode ter jogado calorias de
    # volta pro alimento proteico pra fechar a meta), então essa concentração
    # só pode ser corrigida depois de tudo. Preserva as CALORIAS de cada
    # refeição (só troca o "recheio" proteína/carboidrato dentro dela), por
    # isso rodar por último não desfaz o fechamento de calorias acima.
    if _apply_protein_ceiling_pass(remaining, adjusted_by_id, solvable_ids, targets):
        changed = True
        # _apply_protein_ceiling_pass troca calorias entre o grupo proteico e
        # o resto DENTRO da mesma refeição pra preservar o total dela, mas
        # isso pode jogar o alimento que recebeu a sobra além do próprio teto
        # de crescimento (ex: encolhe o frango que já estava no teto, o
        # carboidrato que absorve a diferença estoura o dele). Porção irreal
        # é pior que proteína imperfeita (mesmo critério do docstring de
        # _cap_total_growth), reaplica o teto e fecha a meta de novo por cima
        # do resultado da proteína, não o contrário.
        near_ceiling = _cap_total_growth(cap_baseline, adjusted_by_id)
        _enforce_calorie_tolerance(
            cap_baseline, adjusted_by_id, consumed["calories"], targets["calories"],
            protein_or_fat_capped=_protein_or_fat_capped(near_ceiling, adjusted_by_id),
        )

    # `_enforce_calorie_tolerance` (rodou acima, com ou sem a passada de
    # proteína depois) é sempre a ÚLTIMA coisa que mexe em quantidade nesta
    # função, e ela mesma pode encolher um alimento até o piso sem violar
    # NADA sozinha (seu próprio `room_grams` já respeita _MIN_FACTOR), mas
    # isso só vale alimento a alimento: quando MAIS de um precisa de espaço,
    # o resíduo é dividido proporcionalmente entre eles (`share`), e um
    # alimento que já estava perto do piso ENTRANDO nessa passada pode
    # acabar recebendo uma fatia do corte que, somada ao que já tinha
    # encolhido nas passadas anteriores, passa do piso de verdade (sobre a
    # porção ORIGINAL do dia, não a do início desta passada). Sem mais
    # nenhum teto depois dela pra pegar isso, reaplica aqui incondicionalmente,
    # o mesmo motivo do reaplique logo acima após a passada de proteína.
    _cap_total_growth(cap_baseline, adjusted_by_id)

    # Refeição cuja proteína ficou bem abaixo da própria fatia-alvo mesmo
    # depois de todas as passadas (ver _apply_protein_ceiling_pass): sinal de
    # que ela não tem alimento proteico NENHUM pra puxar via quantidade (ex:
    # só pão e banana), só um alimento novo resolve, ver day_topup.
    protein_poor_meals = []
    for m, w in zip(remaining, weights):
        fair_share = w * targets["protein_g"]
        actual = _meal_macros(adjusted_by_id.get(m["id"], m))["protein_g"]
        if fair_share > 5 and actual < fair_share * 0.5:
            protein_poor_meals.append(m["name"])

    if not changed:
        return meals, False, had_adjustable, [], protein_poor_meals

    adjusted = [adjusted_by_id.get(m["id"], m) if m["id"] in adjustable_ids else m for m in meals]
    return adjusted, True, had_adjustable, near_ceiling, protein_poor_meals


# Desvio máximo aceito no total do dia, pra cima e pra baixo, em proteína e em
# gordura (gramas). Calorias têm a própria tolerância (`calorie_tolerance`).
# A gordura tem folga maior: os 4 g que faltam (ou sobram) saem em calorias que
# o carboidrato repõe, sem desregular a meta de calorias.
MACRO_TOLERANCE_G = 2.0
FAT_TOLERANCE_G = 4.0


def _solve_box_least_squares(
    columns: list[tuple[float, float, float]], bounds: list[tuple[float, float]],
    gaps: tuple[float, float, float], scales: tuple[float, float, float],
) -> list[float]:
    """Variação de gramas `x_i` (dentro de `bounds`) de cada alimento que
    minimiza o erro restante nas 3 metas (calorias, proteína, gordura), cada
    erro dividido pela própria tolerância, então 2g de gordura pesam como
    10 kcal. `columns[i]` = (kcal, proteína, gordura) POR GRAMA do alimento i;
    `gaps` = quanto falta em cada meta. Descida por coordenadas, com uma
    penalidade mínima pra não mexer em alimento à toa quando já fecha."""
    n = len(columns)
    x = [0.0] * n
    err = list(gaps)
    reg = [1e-3 / max(hi - lo, 1.0) ** 2 for lo, hi in bounds]
    # conta aberta nas 3 metas (sem laço interno): a busca concentrada chama
    # esta função milhares de vezes
    weighted = [tuple(col[k] / scales[k] ** 2 for k in range(3)) for col in columns]
    dens = [
        sum(columns[i][k] * weighted[i][k] for k in range(3)) + reg[i] for i in range(n)
    ]
    e0, e1, e2 = err
    for _ in range(400):
        biggest = 0.0
        for i in range(n):
            c0, c1, c2 = columns[i]
            w0, w1, w2 = weighted[i]
            old = x[i]
            new = (w0 * (e0 + old * c0) + w1 * (e1 + old * c1) + w2 * (e2 + old * c2)) / dens[i]
            lo, hi = bounds[i]
            new = lo if new < lo else hi if new > hi else new
            delta = new - old
            if delta:
                e0 -= delta * c0
                e1 -= delta * c1
                e2 -= delta * c2
                x[i] = new
                if abs(delta) > biggest:
                    biggest = abs(delta)
        if biggest < 1e-3:
            break
    return x


# Quantos alimentos o ajuste concentrado pode mexer antes de desistir.
_MAX_CONCENTRATED_FOODS = 4
_FLOOR_SLACK = 0.85
_BEAM_WIDTH = 3
_LIQUID_PREFIXES = ("azeite", "óleo", "leite", "suco", "bebida", "vitamina", "iogurte líquido")


def _scale_precise(f: dict, grams: float) -> dict:
    """Escala pra uma quantidade exata, em gramas ou ml inteiros, quando a
    medida caseira é um passo grande demais pra fechar a meta (1 colher de
    azeite já passa da folga de gordura). Só o alimento escolhido pra fechar a
    conta perde a medida caseira."""
    new = float(max(1, round(grams)))
    if abs(new - f["grams"]) < 0.5:
        return f
    factor = new / f["grams"]
    liquid = f["name"].lower().startswith(_LIQUID_PREFIXES) or str(f.get("quantity", "")).lower().endswith("ml")
    return {
        **f,
        "calories": round(f["calories"] * factor, 1),
        "protein_g": round(f["protein_g"] * factor, 1),
        "carbs_g": round(f["carbs_g"] * factor, 1),
        "fat_g": round(f["fat_g"] * factor, 1),
        "grams": new,
        "quantity": f"{round(new)}{'ml' if liquid else 'g'}",
    }


def _concentrate(
    start: dict[str, dict], reference: dict[str, dict], baseline_by_id: dict[str, dict],
    fixed: tuple[float, float, float], targets: dict, scales: tuple[float, float, float],
    ranges: dict | None = None, use_all: bool = False, floor_slack: float = _FLOOR_SLACK,
    partial: bool = False,
) -> dict[str, dict] | None:
    """
    Fecha o dia mexendo no MENOR número de alimentos: primeiro tenta um só (o
    que tem mais do macro que falta ou sobra e ainda tem espaço), depois dois,
    e assim por diante. Entre as opções que fecham, vence a que menos muda a
    porção em relação ao original. Devolve as refeições ajustáveis fechadas
    dentro da tolerância, ou None.

    `start`: refeições de onde parte o ajuste. `reference`: resultado do
    rebalanceamento, a solução não pode deixar uma refeição pior que ele no
    piso de calorias nem no teto de proteína. `fixed`: (kcal, proteína,
    gordura) das refeições que não podem mudar. `ranges`: limite próprio, em
    gramas, de alimentos específicos (os acrescentados, ver `close_day`).
    `use_all`: em vez de procurar combinações pequenas, resolve com todos os
    alimentos de uma vez e depois devolve ao que era os que não fazem falta.

    O teto de proteína por refeição é respeitado DENTRO da conta: quando uma
    refeição passaria dele, o alimento proteico dela para no limite e o resto
    vai para outra.

    `partial` (só com `use_all`): quando fechar de vez é impossível, devolve a
    melhor aproximação (a que mais diminui o erro), em vez de None.
    """
    ranges = ranges or {}

    def gaps(state):
        totals = list(fixed)
        for meal in state.values():
            for f in meal["foods"]:
                totals[0] += f["calories"]
                totals[1] += f["protein_g"]
                totals[2] += f["fat_g"]
        return (targets["calories"] - totals[0], targets["protein_g"] - totals[1], targets["fat_g"] - totals[2])

    def closes(g):
        return all(abs(g[k]) <= scales[k] for k in range(3))

    def cost(g):
        return sum((g[k] / scales[k]) ** 2 for k in range(3))

    candidates = [
        (mid, i)
        for mid, meal in start.items()
        for i, f in enumerate(meal["foods"])
        if f.get("grams") and not _is_low_density(f)
    ]

    def original(key):
        food = start[key[0]]["foods"][key[1]]
        return baseline_by_id.get(key[0], {}).get(food["name"]) or food["grams"]

    def limits_of(key):
        food = start[key[0]]["foods"][key[1]]
        if (key[0], food["name"]) in ranges:
            return ranges[(key[0], food["name"])]
        grams = food["grams"]
        return min(grams, original(key) * _MIN_FACTOR), max(grams, original(key) * _MAX_FACTOR)

    # lido uma vez só: interpretar a medida a cada tentativa pesava na busca
    counted = {
        (mid, i) for mid, i in candidates
        if portion.is_whole_unit(start[mid]["foods"][i].get("quantity", ""), start[mid]["foods"][i]["name"])
    }
    # (kcal, proteína, gordura) por grama de cada um
    column = {}
    for key in candidates:
        food = start[key[0]]["foods"][key[1]]
        grams = food["grams"]
        column[key] = (food["calories"] / grams, food["protein_g"] / grams, food["fat_g"] / grams)

    share_cap = _PROTEIN_MAX_MEAL_SHARE * targets["protein_g"]
    protein_cap = {
        mid: max(share_cap, _meal_macros(reference.get(mid, meal))["protein_g"]) for mid, meal in start.items()
    }

    def solve(state, keys):
        if not keys:
            return {}
        now = {key: state[key[0]]["foods"][key[1]]["grams"] for key in keys}
        bounds = {}
        for key in keys:
            low, high = limits_of(key)
            bounds[key] = (min(0.0, low - now[key]), max(0.0, high - now[key]))
        need = gaps(state)
        for _ in range(5):
            deltas = dict(zip(keys, _solve_box_least_squares(
                [column[k] for k in keys], [bounds[k] for k in keys], need, scales)))
            over = False
            for mid, meal in state.items():
                mine = [k for k in keys if k[0] == mid]
                excess = (
                    _meal_macros(meal)["protein_g"] + sum(deltas[k] * column[k][1] for k in mine)
                    - protein_cap[mid]
                )
                if excess <= 0.2:
                    continue
                # quem mais empurra proteína pra essa refeição para antes
                top = max(mine, key=lambda k: deltas[k] * column[k][1], default=None)
                if top is None or column[top][1] <= 0:
                    continue
                low, high = bounds[top]
                new_high = max(low, min(high, deltas[top]) - excess / column[top][1])
                if new_high < high - 0.1:
                    bounds[top] = (low, new_high)
                    over = True
            if not over:
                break
        return {key: now[key] + deltas[key] for key in keys}

    start_gaps = gaps(start)

    def reach(keys):
        """Quanto de erro sobraria mexendo só nesses alimentos, sem arredondar.
        Dentro da folga nas 3 metas o custo é no máximo 3."""
        left = list(start_gaps)
        for key, grams in solve(start, keys).items():
            delta = grams - start[key[0]]["foods"][key[1]]["grams"]
            for n in range(3):
                left[n] -= delta * column[key][n]
        return cost(tuple(left))

    def household(state, key, grams):
        food = state[key[0]]["foods"][key[1]]
        if abs(grams - food["grams"]) < 0.5:
            return
        scaled = _scale_food(food, grams / food["grams"])
        low, high = limits_of(key)
        # medida caseira que arredonda pra fora do limite de porção não vale
        slack = min(0.5, 0.03 * low)  # em porção pequena, 0,5 g já é muito
        if low - slack <= scaled["grams"] <= high + 0.5:
            state[key[0]]["foods"][key[1]] = scaled

    def realize(keys, in_grams):
        state = {mid: {**m, "foods": list(m["foods"])} for mid, m in start.items()}
        whole = [k for k in keys if k in counted]
        if whole:
            first = solve(state, keys)
            for key in whole:
                household(state, key, first[key])
        rest = [k for k in keys if k not in counted]
        for key, grams in solve(state, rest).items():
            if in_grams:
                # gramas inteiros SEM sair do limite (4,5 g arredondava pra 4 g,
                # abaixo do piso de 30% da porção)
                low, high = limits_of(key)
                if math.ceil(low - 1e-9) <= math.floor(high + 1e-9):
                    grams = min(max(grams, math.ceil(low - 1e-9)), math.floor(high + 1e-9))
                state[key[0]]["foods"][key[1]] = _scale_precise(state[key[0]]["foods"][key[1]], grams)
            else:
                household(state, key, grams)
        return state

    def acceptable(state):
        for mid, meal in state.items():
            now, ref = _meal_macros(meal), _meal_macros(reference.get(mid, meal))
            floor = meal_planning.meal_floor_share(meal["name"]) * targets["calories"]
            # margem: travar no valor exato impedia reduzir a única fonte de
            # proteína de um jantar que já estava um pouco abaixo do piso
            if now["calories"] < floor_slack * min(floor, ref["calories"]):
                return False
            if now["protein_g"] > protein_cap[mid] + 0.5:
                return False
        return True

    def good(state):
        if partial:
            return acceptable(state) and cost(gaps(state)) < 0.8 * cost(start_gaps)
        return closes(gaps(state)) and acceptable(state)

    def attempt(keys):
        """Medida caseira primeiro; se não fechar, em gramas, e então volta à
        medida caseira cada alimento que couber. Nunca fraciona o que se conta
        em unidade. None se não fecha."""
        for pool in (keys, [k for k in keys if k not in counted]):
            state = realize(pool, False)
            if good(state):
                return state
            state = realize(pool, True)
            if not good(state):
                continue
            for key in pool:
                food = state[key[0]]["foods"][key[1]]
                before = start[key[0]]["foods"][key[1]]
                if key in counted or food is before or food["grams"] == before["grams"]:
                    continue
                trial = {mid: {**m, "foods": list(m["foods"])} for mid, m in state.items()}
                trial[key[0]]["foods"][key[1]] = before
                household(trial, key, food["grams"])
                if good(trial):
                    state = trial
            return state
        return None

    def disruption(state):
        total = 0.0
        for key in candidates:
            before = start[key[0]]["foods"][key[1]]["grams"]
            total += abs(state[key[0]]["foods"][key[1]]["grams"] - before) / original(key)
        return total

    if closes(gaps(start)) and acceptable(start):
        return {mid: {**m, "foods": list(m["foods"])} for mid, m in start.items()}
    # Se nem mexendo em tudo o erro cabe na folga, nenhuma combinação fecha.
    if not candidates or (reach(candidates) > 3 and not partial):
        return None

    if use_all:
        keys = list(candidates)
        state = attempt(keys)
        if state is None or partial:
            return state
        # devolve ao que era quem não faz falta, do que menos mudou ao que mais
        def moved(key):
            return abs(state[key[0]]["foods"][key[1]]["grams"] - start[key[0]]["foods"][key[1]]["grams"]) / original(key)

        for key in sorted(keys, key=moved):
            if (key[0], start[key[0]]["foods"][key[1]]["name"]) in ranges:
                continue
            fewer = [k for k in keys if k != key]
            if reach(fewer) <= 3 and (trial := attempt(fewer)) is not None:
                keys, state = fewer, trial
        return state

    # Busca em feixe: guarda as melhores combinações de cada tamanho, inclusive
    # as que ainda furam uma trava, porque o próximo alimento pode compensar
    # (menos carne e um pouco mais de arroz no mesmo jantar).
    beam: list[tuple] = [()]
    previous = cost(start_gaps)
    for _ in range(_MAX_CONCENTRATED_FOODS):
        subsets = sorted({tuple(sorted({*chosen, key})) for chosen in beam for key in candidates if key not in chosen})
        ranked = sorted((reach(list(keys)), keys) for keys in subsets)
        # arredondar só vale pra quem tem chance de fechar
        done = [state for left, keys in ranked if left <= 3 and (state := attempt(list(keys))) is not None]
        if done:
            return min(done, key=disruption)
        if not ranked or (ranked[0][0] >= previous - 1e-6 and ranked[0][0] > 3):
            return None
        previous = ranked[0][0]
        beam = [keys for _, keys in ranked[:_BEAM_WIDTH]]
    return None


# Quantos alimentos novos `close_day` pode pôr no dia, no máximo.
_MAX_ADDITIONS = 3
# Com tantas opções que fecham já encontradas, não precisa testar as outras.
_ENOUGH_SOLUTIONS = 4
# Tempo máximo procurando: passou disso, o dia fica com o aviso do que faltou.
_CLOSE_BUDGET_S = 1.5
# Aproximação quando não fecha: tempo máximo e quantos alimentos novos.
_PARTIAL_BUDGET_S = 1.0
_PARTIAL_MAX_ADDITIONS = 2


def _with_additions(base: dict[str, dict], combo) -> tuple[dict[str, dict], dict] | None:
    """Refeições de `base` com os acréscimos de `combo`, mais o limite de gramas
    de cada um. Acréscimo com `replaces` entra NO LUGAR daquele alimento. None
    se a combinação poria duas carnes ou peixes na mesma refeição."""
    meats = [a["meal_id"] for a in combo if a.get("meat")]
    if len(meats) != len(set(meats)):
        return None
    trial = {mid: {**m, "foods": list(m["foods"])} for mid, m in base.items()}
    ranges = {}
    for item in combo:
        meal = trial[item["meal_id"]]
        if item.get("replaces"):
            meal["foods"] = [f for f in meal["foods"] if f["name"] != item["replaces"]]
        meal["foods"].append(dict(item["food"]))
        ranges[(item["meal_id"], item["food"]["name"])] = (item["food"]["grams"], item["max_g"])
    return trial, ranges


def _best_effort(start, full, baseline_by_id, fixed, tgt, scales, options, removable, left_of):
    """Quando o dia não fecha de jeito nenhum, a melhor aproximação: só
    quantidades, com até dois alimentos novos, ou tirando um alimento planejado
    (e então no máximo um novo), o que mais reduz o erro nas 3 metas. Alimento
    novo ou retirado só vale se compensar. Nada melhora pelo menos 20%: nada
    muda. Devolve (refeições ajustáveis, acrescentados, retirado)."""

    def cost(g):
        return sum((g[k] / scales[k]) ** 2 for k in range(3))

    now = cost(left_of(full))
    best, deadline = None, monotonic() + _PARTIAL_BUDGET_S
    for drop in (None, *removable):
        base = start if drop is None else {
            mid: {**m, "foods": [f for f in m["foods"] if (mid, f["name"]) != drop]} for mid, m in start.items()
        }
        for count in range(0, (_PARTIAL_MAX_ADDITIONS if drop is None else 1) + 1):
            for combo in combinations(options, count):
                if monotonic() > deadline:
                    break
                if len({a["food"]["name"] for a in combo}) < count or (drop and drop[1] in {a["food"]["name"] for a in combo}):
                    continue
                if (built := _with_additions(base, combo)) is None:
                    continue
                trial, ranges = built
                state = _concentrate(
                    trial, start, baseline_by_id, tuple(fixed), tgt, scales,
                    ranges=ranges, use_all=True, floor_slack=_FLOOR_SLACK, partial=True,
                )
                if state is None:
                    continue
                score = cost(left_of([state.get(m["id"], m) for m in full])) + 2.0 * count + (3.0 if drop else 0.0)
                if best is None or score < best[0]:
                    best = (score, state, combo, drop)
    if best is None or best[0] >= 0.8 * now:
        return None, (), None
    return best[1], best[2], best[3]


def _breaks_main_meal(meal: dict, food: dict) -> bool:
    """Tirar `food` deixaria o almoço ou o jantar sem fonte de proteína (batata
    com azeite não é refeição)? Então ele não sai só para fechar o dia."""
    name = meal.get("name", "").lower()
    if not any(k in name for k in ("almoç", "almoc", "jant")):
        return False
    protein = food.get("protein_g") or 0
    left = sum(f.get("protein_g") or 0 for f in meal["foods"]) - protein
    return protein >= 10 and left < 10


def close_day(
    result: dict, original_meals: list[dict] | None = None, additions: list[dict] | None = None,
    partial: bool = False, allow_drop: bool = True,
) -> bool:
    """
    Último passo para o dia fechar na folga: recalcula todas as porções
    ajustáveis de uma vez e, se só com quantidade não der, acrescenta um
    alimento (depois dois, até três) recalculando TUDO junto,     então o que entra
    é compensado no mesmo passo. Se nada fechar assim, afrouxa o tamanho
    mínimo da refeição (o teto de proteína continua valendo) e, por último,
    tira um alimento planejado (nunca o único da refeição, nem o que a pessoa
    declarou), avisando em `removed_for_macros`.

    `additions`: candidatos já filtrados por alergia e gosto, em ordem de
    preferência: [{"meal_id", "food" (na porção mínima), "max_g"}].
    `partial`: quando fechar de vez é impossível, aplica o máximo que dá (a
    combinação que mais aproxima o dia das metas, com no máximo dois alimentos
    novos) em vez de deixar o dia como está.
    `allow_drop`: False proíbe tirar um alimento planejado (quem chama tenta
    antes com outros candidatos e só no fim libera).
    Muda `result` in-place e devolve True se fechou.
    """
    adjustable = set(result.get("adjustable_meal_ids") or [])
    if not adjustable:
        return False
    tgt = result["targets"]
    full = result["adjusted_meals"]
    scales = (max(calorie_tolerance(tgt["calories"]), 1.0), MACRO_TOLERANCE_G, FAT_TOLERANCE_G)

    def left_of(meals):
        totals = {k: sum(f[k] for m in meals for f in m["foods"]) for k in ("calories", "protein_g", "fat_g")}
        return tuple(tgt[k] - totals[k] for k in ("calories", "protein_g", "fat_g"))

    if all(abs(g) <= s for g, s in zip(left_of(full), scales)):
        return False

    start = {m["id"]: {**m, "foods": list(m["foods"])} for m in full if m["id"] in adjustable}
    source = _extend_baseline_with_untracked(original_meals, full) if original_meals is not None else full
    baseline_by_id = {m["id"]: {f["name"]: f.get("grams") or 0 for f in m["foods"]} for m in source}
    fixed = [0.0, 0.0, 0.0]
    for m in full:
        if m["id"] not in adjustable:
            mm = _meal_macros(m)
            fixed = [fixed[0] + mm["calories"], fixed[1] + mm["protein_g"], fixed[2] + mm["fat_g"]]

    options = [a for a in additions or [] if a["meal_id"] in start]
    planned = {
        m["id"]: {f["name"] for f in m["foods"]} for m in (original_meals if original_meals is not None else full)
    }
    keep_whole = set(result.get("keep_whole_meal_ids") or [])
    removable = [
        (mid, f["name"])
        for mid, meal in start.items() if mid not in keep_whole and len(meal["foods"]) > 1
        for f in meal["foods"]
        if f["name"] in planned.get(mid, set()) and not _is_low_density(f) and not _breaks_main_meal(meal, f)
    ] if allow_drop else []

    def possible(drop):
        """Conta única com TUDO (todos os alimentos e acréscimos, de zero ao
        máximo): se nem assim cabe na folga, não adianta combinar."""
        columns, bounds = [], []
        need = list(left_of(full))
        traded = {(a["meal_id"], a["replaces"]) for a in options if a.get("replaces")}

        def column(food):
            return tuple(food[k] / food["grams"] for k in ("calories", "protein_g", "fat_g"))

        for mid, meal in start.items():
            for f in meal["foods"]:
                grams = f.get("grams")
                if not grams or _is_low_density(f):
                    continue
                original = baseline_by_id.get(mid, {}).get(f["name"]) or grams
                if (mid, f["name"]) == drop:
                    low, high = 0.0, 0.0
                else:
                    low, high = min(grams, original * _MIN_FACTOR), max(grams, original * _MAX_FACTOR)
                if (mid, f["name"]) in traded:
                    low = 0.0  # pode dar lugar a outra proteína
                columns.append(column(f))
                bounds.append((low - grams, high - grams))
        for item in options:
            columns.append(column(item["food"]))
            bounds.append((0.0, item["max_g"]))
        if not columns:
            return False
        deltas = _solve_box_least_squares(columns, bounds, tuple(need), scales)
        for n in range(3):
            need[n] -= sum(d * c[n] for d, c in zip(deltas, columns))
        return sum((need[n] / scales[n]) ** 2 for n in range(3)) <= 3

    deadline = monotonic() + _CLOSE_BUDGET_S

    def search(drop, slack, counts):
        base = start if drop is None else {
            mid: {**m, "foods": [f for f in m["foods"] if (mid, f["name"]) != drop]} for mid, m in start.items()
        }
        for count in counts:
            found = []
            for combo in combinations(options, count):
                if monotonic() > deadline:
                    break
                names = {a["food"]["name"] for a in combo}
                if len(names) < count or (drop is not None and drop[1] in names):
                    continue
                if (built := _with_additions(base, combo)) is None:
                    continue
                trial, ranges = built
                state = _concentrate(
                    trial, start, baseline_by_id, tuple(fixed), tgt, scales,
                    ranges=ranges, use_all=True, floor_slack=slack,
                )
                if state is None:
                    continue
                changed = sum(
                    1 for mid, meal in state.items() for f in meal["foods"]
                    if f.get("grams") != baseline_by_id.get(mid, {}).get(f["name"])
                )
                found.append((changed, len(found), state, combo))
                if len(found) >= _ENOUGH_SOLUTIONS:
                    break
            if found:
                _, _, state, combo = min(found)
                return state, combo
        return None

    solved, added, dropped = None, (), None
    # do que menos compromete o dia ao que mais: só quantidades e acréscimos,
    # depois refeição menor que o mínimo, e só então tirar um alimento
    for drop in (None, *removable):
        if monotonic() > deadline:
            break
        if not possible(drop):
            continue
        # primeiro só aumentar e diminuir o que já está no prato (com e sem
        # afrouxar o mínimo da refeição), só depois acrescentar alimento
        for counts, slack in (
            ((0,), _FLOOR_SLACK), ((0,), 0.0),
            (range(1, _MAX_ADDITIONS + 1), _FLOOR_SLACK), (range(1, _MAX_ADDITIONS + 1), 0.0),
        ):
            hit = search(drop, slack, counts)
            if hit:
                (solved, added), dropped = hit, drop
                break
        if solved is not None:
            break
    closed = solved is not None
    if solved is None and partial:
        solved, added, dropped = _best_effort(
            start, full, baseline_by_id, fixed, tgt, scales, options, removable, left_of,
        )
    if solved is None:
        return False

    new_meals = [solved.get(m["id"], m) for m in full]
    left = left_of(new_meals)
    result["adjusted_meals"] = new_meals
    result["macros_after"] = _day_macros(new_meals)
    result["remaining_calories"] = round(left[0])
    result["remaining_protein_g"] = round(left[1])
    result["remaining_fat_g"] = round(left[2])
    result["near_ceiling_foods"] = []
    if dropped:
        meal_name = next(m["name"] for m in full if m["id"] == dropped[0])
        result["removed_for_macros"] = [
            *(result.get("removed_for_macros") or []), {"meal": meal_name, "food": dropped[1]},
        ]
    if added:
        names = {m["id"]: m["name"] for m in full}
        traded = [
            {"meal": names[a["meal_id"]], "food": a["replaces"], "replaced_by": a["food"]["name"]}
            for a in added if a.get("replaces")
        ]
        if traded:
            result["removed_for_macros"] = [*(result.get("removed_for_macros") or []), *traded]
        result["topup_applied"] = [
            *(result.get("topup_applied") or []),
            *(
                {
                    "meal_name": names[a["meal_id"]], "additions": [a["food"]["name"]],
                    "outside_pantry": not a.get("own", True),
                }
                for a in added
            ),
        ]
    return closed


def tighten_macros(result: dict, original_meals: list[dict] | None = None, allow_removal: bool = True) -> bool:
    """
    Fecha o dia dentro da tolerância nas 3 metas ao mesmo tempo: calorias
    (`calorie_tolerance`, 10 kcal) e proteína e gordura (`MACRO_TOLERANCE_G`,
    2 g), pra cima e pra baixo, reescalando porções das refeições ajustáveis.

    Resolve as 3 metas JUNTAS (`_solve_box_least_squares`), não grupo por
    grupo: gordura sobrando com proteína faltando só fecha encolhendo o
    alimento proteico MAIS gorduroso (ovo) e crescendo o mais magro (frango),
    e um solve por grupo nunca enxerga essa troca. Respeita o mesmo piso e teto
    de porção do rebalanceamento (_MIN_FACTOR/_MAX_FACTOR sobre a porção
    original do dia). Refaz até 3 vezes porque porção com unidade inteira
    (ovo, fatia) arredonda.

    Último recurso: se mesmo com todas as porções no piso/teto o dia ainda
    fica fora da tolerância, tenta TIRAR um alimento inteiro de uma refeição
    ajustável (`allow_removal`; quem chama `close_day` depois passa False,
    pra tentar acrescentar antes de tirar; o que fecha melhor, no máximo um por ajuste, nunca o único da
    refeição) e reescalar o resto. O que foi tirado fica em
    `result["removed_for_macros"]` pra a resposta contar a quem pediu.

    Antes de tudo isso, tenta fechar mexendo em poucos alimentos
    (`_concentrate`): na primeira chamada, a partir do dia ANTES do
    rebalanceamento, que repartiu o ajuste entre todos.

    Só aceita o resultado se o erro total (em tolerâncias) diminuiu e as
    calorias não pioraram além da tolerância. Muda `result` in-place, devolve
    True se mudou algo.
    """
    pre_rebalance = result.pop("pre_rebalance_meals", None)
    adjustable = set(result.get("adjustable_meal_ids") or [])
    if not adjustable:
        return False
    tgt = result["targets"]
    full = result["adjusted_meals"]
    start = {m["id"]: {**m, "foods": list(m["foods"])} for m in full if m["id"] in adjustable}
    source = _extend_baseline_with_untracked(original_meals, full) if original_meals is not None else full
    baseline_by_id = {m["id"]: {f["name"]: f.get("grams") or 0 for f in m["foods"]} for m in source}
    # Só alimento da dieta ORIGINAL do dia pode ser tirado inteiro: o que a
    # pessoa disse que comeu hoje (ou o Noo adicionou) entra em `source` via
    # `_extend_baseline_with_untracked`, mas apagar isso desfaria o que ela
    # acabou de registrar.
    planned_names = {
        m["id"]: {f["name"] for f in m["foods"]} for m in (original_meals if original_meals is not None else full)
    }
    # piso de 1 só pra divisão segura (a tolerância pode vir zerada em teste)
    scales = (max(calorie_tolerance(tgt["calories"]), 1.0), MACRO_TOLERANCE_G, FAT_TOLERANCE_G)

    def gaps(state: dict[str, dict]) -> tuple[float, float, float]:
        totals = [0.0, 0.0, 0.0]
        for m in full:
            for f in state.get(m["id"], m)["foods"]:
                totals[0] += f["calories"]
                totals[1] += f["protein_g"]
                totals[2] += f["fat_g"]
        return (tgt["calories"] - totals[0], tgt["protein_g"] - totals[1], tgt["fat_g"] - totals[2])

    def outside(g: tuple[float, float, float]) -> bool:
        return any(abs(g[k]) > scales[k] for k in range(3))

    def cost(g: tuple[float, float, float]) -> float:
        return sum((g[k] / scales[k]) ** 2 for k in range(3))

    def fit(state: dict[str, dict]) -> dict[str, dict]:
        """Até 3 passadas do solve conjunto sobre uma CÓPIA de `state`."""
        state = {mid: {**m, "foods": list(m["foods"])} for mid, m in state.items()}
        for _ in range(3):
            current = gaps(state)
            if not outside(current):
                break
            slots, columns, bounds = [], [], []
            for mid, meal in state.items():
                originals = baseline_by_id.get(mid, {})
                for i, food in enumerate(meal["foods"]):
                    grams = food.get("grams")
                    if not grams or _is_low_density(food):
                        continue
                    original = originals.get(food["name"]) or grams
                    lo = min(0.0, original * _MIN_FACTOR - grams)
                    hi = max(0.0, original * _MAX_FACTOR - grams)
                    if hi - lo < 0.5:
                        continue
                    slots.append((mid, i))
                    columns.append((food["calories"] / grams, food["protein_g"] / grams, food["fat_g"] / grams))
                    bounds.append((lo, hi))
            if not slots:
                break
            deltas = _solve_box_least_squares(columns, bounds, current, scales)
            moved = False
            for (mid, i), delta in zip(slots, deltas):
                if abs(delta) < 0.5:
                    continue
                food = state[mid]["foods"][i]
                scaled = _scale_food(food, (food["grams"] + delta) / food["grams"])
                # a medida caseira arredonda pra cima (1 banana vira 2): se isso
                # fura o teto ou o piso do dia, usa o valor exato em gramas
                original = baseline_by_id.get(mid, {}).get(food["name"]) or food["grams"]
                low_g, high_g = original * _MIN_FACTOR, max(food["grams"], original * _MAX_FACTOR)
                if not (min(food["grams"], low_g) - min(0.5, 0.03 * low_g) <= scaled["grams"] <= high_g + 0.5):
                    scaled = _scale_precise(food, min(max(food["grams"] + delta, low_g), high_g))
                if scaled["grams"] != food["grams"]:
                    state[mid]["foods"][i] = scaled
                    moved = True
            if not moved:
                break
        return state

    fixed = [0.0, 0.0, 0.0]
    for m in full:
        if m["id"] not in adjustable:
            mm = _meal_macros(m)
            fixed = [fixed[0] + mm["calories"], fixed[1] + mm["protein_g"], fixed[2] + mm["fat_g"]]

    def concentrate(from_meals: dict[str, dict]) -> dict[str, dict] | None:
        return _concentrate(from_meals, start, baseline_by_id, tuple(fixed), tgt, scales)

    before = gaps(start)
    concentrated = None
    if pre_rebalance is not None:
        concentrated = concentrate({m["id"]: m for m in pre_rebalance if m["id"] in adjustable})
    if concentrated is None and outside(before):
        concentrated = concentrate(start)
    if concentrated == start:
        return False
    if concentrated is None and not outside(before):
        return False

    best = concentrated if concentrated is not None else fit(start)
    removed: list[dict] = []
    if concentrated is not None:
        # fechou sem forçar porção nenhuma: não há o que a IA revisar
        result["near_ceiling_foods"] = []
    elif allow_removal and outside(gaps(best)):
        best_cost = cost(gaps(best))
        for mid, meal in start.items():
            if len(meal["foods"]) < 2 or mid in (result.get("keep_whole_meal_ids") or []):
                continue
            for i, food in enumerate(meal["foods"]):
                # (_is_low_density já cobre o que a pessoa declarou.)
                if not food.get("grams") or _is_low_density(food) or food["name"] not in planned_names.get(mid, set()):
                    continue
                if _breaks_main_meal(meal, food):
                    continue
                trial = {k: {**m, "foods": list(m["foods"])} for k, m in start.items()}
                del trial[mid]["foods"][i]
                trial = fit(trial)
                trial_cost = cost(gaps(trial))
                if trial_cost < best_cost and not outside(gaps(trial)):
                    best, best_cost, removed = trial, trial_cost, [{"meal": meal["name"], "food": food["name"]}]

    after = gaps(best)
    if concentrated is None:
        if cost(after) >= cost(before):
            return False
        if abs(after[0]) > scales[0] and abs(after[0]) > abs(before[0]):
            return False

    new_meals = [best.get(m["id"], m) for m in full]
    totals = _day_macros(new_meals)
    result["adjusted_meals"] = new_meals
    result["macros_after"] = totals
    # pelo valor sem arredondar: totais arredondados antes da conta erravam 1g
    result["remaining_calories"] = round(after[0])
    result["remaining_protein_g"] = round(after[1])
    result["remaining_fat_g"] = round(after[2])
    if removed:
        result["removed_for_macros"] = [*(result.get("removed_for_macros") or []), *removed]
    return True


def day_macros(meals: list[dict]) -> dict:
    """Wrapper público de `_day_macros`, usado pra recalcular o dia depois de
    um ajuste extra (top-up) aplicado fora do motor (ver `apply_meal_changes`)."""
    return _day_macros(meals)


def apply_meal_changes(
    meals: list[dict], meal_name: str, new_foods: list[dict], removal_names: list[str],
) -> list[dict] | None:
    """
    Aplica um ajuste extra numa refeição pelo NOME (case-insensitive): remove
    os alimentos cujo nome está em `removal_names` e adiciona `new_foods` (já
    resolvidos/escalados, ver food_matcher, chamado pela rota, não aqui).
    Devolve None se a refeição não existir. Usado pro "top-up" sugerido pela
    IA quando só escalar as quantidades não é suficiente pra bater a meta.
    """
    idx = next((i for i, m in enumerate(meals) if m["name"].lower() == meal_name.lower()), None)
    if idx is None:
        return None
    meal = meals[idx]
    removal_set = {r.lower() for r in removal_names}
    kept = [f for f in meal["foods"] if f["name"].lower() not in removal_set]
    # merge_foods (não só concatenar): "adicione mais arroz" numa refeição
    # que já tem arroz precisa virar UMA linha maior, não duas linhas de
    # arroz (duplicata também quebra diff_meals/build_day_view, que indexam
    # por nome e só enxergariam uma das duas).
    updated_meal = {**meal, "foods": merge_foods(kept + new_foods)}
    return [updated_meal if i == idx else m for i, m in enumerate(meals)]


_QTY_CHANGE_TOLERANCE_G = 1.0  # abaixo disso é ruído de arredondamento, não mudança


def _declared(foods: list[dict]) -> list[dict]:
    """Marca o que a pessoa disse que comeu, pra nenhum ajuste posterior do dia
    mudar essa quantidade (a marca é gravada junto do plano do dia)."""
    return [{**f, "declared": True} for f in foods]


def merge_foods(foods: list[dict]) -> list[dict]:
    """
    Junta itens repetidos pelo nome, somando quantidade e macros.

    Comer "mais 80g de feijão" numa refeição que já tem feijão é 180g de
    feijão, não duas linhas de feijão. Além de ser o que a pessoa espera ver,
    duplicata quebrava o diff (`diff_meals` indexa por nome e só enxergaria
    uma das linhas, reportando uma redução que não houve).
    """
    merged: dict[str, dict] = {}
    for food in foods:
        existing = merged.get(food["name"])
        if existing is None:
            merged[food["name"]] = dict(food)
            continue
        grams = (existing.get("grams") or 0) + (food.get("grams") or 0)
        existing.update({
            "calories": round(existing["calories"] + food["calories"], 1),
            "protein_g": round(existing["protein_g"] + food["protein_g"], 1),
            "carbs_g": round(existing["carbs_g"] + food["carbs_g"], 1),
            "fat_g": round(existing["fat_g"] + food["fat_g"], 1),
        })
        if grams:
            existing["grams"] = round(grams, 1)
            existing["quantity"] = f"{round(grams)}g"
        if food.get("declared"):
            existing["declared"] = True
    return list(merged.values())


def diff_meals(before: list[dict], after: list[dict]) -> list[dict]:
    """
    O que mudou de fato, refeição por refeição: quantidades aumentadas ou
    reduzidas, alimentos que entraram e alimentos que saíram.

    É o coração do que o app entrega, então o resultado precisa ser explícito
    em vez de "os macros mudaram": alimenta tanto a explicação da IA (ver
    ai.explain_change, que sem isso só sabia falar de totais e saía genérica)
    quanto a exibição do dia ajustado no frontend.

    Devolve [{"meal", "changes": [{"kind", "name", "from", "to"}]}], só com as
    refeições que realmente mudaram. `kind` é "increased" | "decreased" |
    "added" | "removed".
    """
    after_by_id = {m["id"]: m for m in after}
    out: list[dict] = []

    for meal_before in before:
        meal_after = after_by_id.get(meal_before["id"])
        if meal_after is None:
            continue
        foods_before = {f["name"]: f for f in meal_before["foods"]}
        foods_after = {f["name"]: f for f in meal_after["foods"]}
        changes: list[dict] = []

        for name, fb in foods_before.items():
            fa = foods_after.get(name)
            if fa is None:
                changes.append({"kind": "removed", "name": name, "from": fb.get("quantity", ""), "to": ""})
                continue
            gb, ga = fb.get("grams") or 0, fa.get("grams") or 0
            if abs(ga - gb) < _QTY_CHANGE_TOLERANCE_G:
                continue
            changes.append({
                "kind": "increased" if ga > gb else "decreased",
                "name": name,
                "from": fb.get("quantity", ""),
                "to": fa.get("quantity", ""),
            })

        for name, fa in foods_after.items():
            if name not in foods_before:
                changes.append({"kind": "added", "name": name, "from": "", "to": fa.get("quantity", "")})

        if changes:
            out.append({"meal": meal_before["name"], "changes": changes})
    return out


def build_day_view(before: list[dict], after: list[dict]) -> dict:
    """
    O dia INTEIRO pronto pra tela, com o que mudou marcado alimento a
    alimento. Diferente de `diff_meals` (que lista só as alterações), aqui
    vem toda a dieta: a pessoa precisa ver o plano completo, não um extrato.

    Cada alimento carrega `kind` ("added" | "removed" | "increased" |
    "decreased" | None) e a quantidade anterior, pra UI colorir sem precisar
    cruzar duas listas. Alimentos removidos continuam na lista da refeição,
    marcados, senão sumiriam da tela sem explicação.

    Cada refeição e o dia trazem os totais ANTES e DEPOIS (kcal + macros).
    """
    before_by_id = {m["id"]: m for m in before}
    meals: list[dict] = []

    for meal_after in after:
        meal_before = before_by_id.get(meal_after["id"], {"foods": []})
        foods_before = {f["name"]: f for f in meal_before.get("foods", [])}
        foods: list[dict] = []

        for food in meal_after["foods"]:
            previous = foods_before.get(food["name"])
            if previous is None:
                kind = "added"
            else:
                delta = (food.get("grams") or 0) - (previous.get("grams") or 0)
                kind = (
                    "increased" if delta > _QTY_CHANGE_TOLERANCE_G
                    else "decreased" if delta < -_QTY_CHANGE_TOLERANCE_G
                    else None
                )
            foods.append({
                "name": food["name"],
                "quantity": food.get("quantity", ""),
                "grams": food.get("grams"),
                "calories": round(food["calories"], 1),
                "protein_g": round(food["protein_g"], 1),
                "carbs_g": round(food["carbs_g"], 1),
                "fat_g": round(food["fat_g"], 1),
                "kind": kind,
                "previous_quantity": (previous or {}).get("quantity", "") if kind in ("increased", "decreased") else "",
                "previous_grams": (previous or {}).get("grams") if kind in ("increased", "decreased") else None,
            })

        # Removidos ficam na lista (marcados) pra pessoa ver o que saiu.
        names_after = {f["name"] for f in meal_after["foods"]}
        for name, food in foods_before.items():
            if name not in names_after:
                # Mostra o que o alimento representava ANTES de sair (não 0),
                # senão a linha removida não diz nada pra pessoa sobre o que
                # de fato saiu do dia.
                foods.append({
                    "name": name, "quantity": food.get("quantity", ""), "grams": food.get("grams"),
                    "calories": round(food.get("calories", 0.0), 1),
                    "protein_g": round(food.get("protein_g", 0.0), 1),
                    "carbs_g": round(food.get("carbs_g", 0.0), 1),
                    "fat_g": round(food.get("fat_g", 0.0), 1),
                    "kind": "removed", "previous_quantity": "", "previous_grams": None,
                })

        meals.append({
            "id": meal_after["id"],
            "name": meal_after["name"],
            "time": meal_after.get("time", ""),
            "before": _meal_macros(meal_before) if meal_before.get("foods") else
                      {"calories": 0.0, "protein_g": 0.0, "carbs_g": 0.0, "fat_g": 0.0},
            "after": _meal_macros(meal_after),
            "foods": foods,
        })

    return {
        "meals": meals,
        "macros_before": _day_macros(before),
        "macros_after": _day_macros(after),
    }


def _build_result(
    diet: dict, adjusted_meals: list[dict], targets: dict, headline: str,
    rebalanced: bool, had_adjustable: bool = False, adjustable_meal_ids: set[str] | None = None,
    near_ceiling_foods: list[str] | None = None, protein_poor_meals: list[str] | None = None,
    pre_rebalance_meals: list[dict] | None = None,
) -> dict:
    before = _day_macros(diet["meals"])
    after = _day_macros(adjusted_meals)
    tgt = {
        "calories": round(targets["calories"]),
        "protein_g": round(targets["protein_g"]),
        "carbs_g": round(targets["carbs_g"]),
        "fat_g": round(targets["fat_g"]),
    }
    remaining_calories = round(tgt["calories"] - after["calories"])
    remaining_protein = round(tgt["protein_g"] - after["protein_g"])
    remaining_fat = round(tgt["fat_g"] - after["fat_g"])

    if rebalanced:
        adj = (
            "Ajustamos as quantidades das refeições seguintes para o dia bater a meta de "
            "calorias e ficar dentro de ~5% da meta de proteína."
        )
    elif had_adjustable:
        adj = "As refeições seguintes já estavam dentro da meta, nenhum ajuste de quantidade foi necessário."
    else:
        adj = "Não havia refeições seguintes para reajustar hoje, veja abaixo como o dia fechou."

    return {
        "adjusted_meals": adjusted_meals,
        # Dia já com as trocas, antes de repartir o ajuste (ver tighten_macros,
        # que consome e remove esta chave).
        "pre_rebalance_meals": pre_rebalance_meals,
        "suggestion": f"{headline} {adj}",
        "macros_before": before,
        "macros_after": after,
        "targets": tgt,
        "remaining_calories": remaining_calories,
        "remaining_protein_g": remaining_protein,
        "remaining_fat_g": remaining_fat,
        # Alimentos que precisaram crescer perto do próprio teto de porção
        # pra fechar a meta (ver _cap_total_growth): sinal de que a quantidade
        # pode ter ficado pouco realista mesmo com a meta numérica batida,
        # usado por day_topup pra decidir se vale perguntar uma alternativa à IA.
        "near_ceiling_foods": sorted(set(near_ceiling_foods or [])),
        # Refeições cuja proteína ficou bem abaixo da própria fatia-alvo mesmo
        # depois de tudo (ver _apply_protein_ceiling_pass): geralmente porque
        # ela não tem NENHUM alimento proteico pra puxar via quantidade (ex:
        # só pão e fruta), só um alimento novo resolve, ver day_topup.
        "protein_poor_meals": sorted(set(protein_poor_meals or [])),
        "rebalanced": rebalanced,
        # se há refeição ajustável e a rota decidir que a diferença que sobrou
        # ainda é grande, ela pode pedir um "top-up" (adicionar/remover
        # alimento) pra IA nessas refeições, ver suggest_day_topup.
        "can_top_up": had_adjustable,
        "adjustable_meal_ids": sorted(adjustable_meal_ids or set()),
        # O que mudou de verdade, item a item (ver diff_meals): usado pela
        # explicação da IA e pela exibição do dia ajustado.
        "changes": diff_meals(diet["meals"], adjusted_meals),
    }


def _apply_deviation(
    diet: dict, meal: dict, skipped_names: list[str], new_foods: list[dict],
    adjustable_ids: set[str], targets: dict | None,
) -> dict:
    """
    Aplica um desvio na refeição por TROCA, não por descrição completa: os
    alimentos do plano cujo nome está em `skipped_names` saem, `new_foods`
    entra no lugar (pode ser vazio = "não comi nada no lugar"), e tudo mais
    que já estava na refeição permanece exatamente como estava, a pessoa só
    precisa dizer o que mudou, não descrever a refeição inteira de novo.
    """
    tgt = _targets(diet, targets)
    skipped_set = set(skipped_names)
    kept_foods = [f for f in meal["foods"] if f["name"] not in skipped_set]
    skipped_foods = [f for f in meal["foods"] if f["name"] in skipped_set]
    updated_foods = merge_foods(kept_foods + _declared(new_foods))

    skipped_kcal = sum(f["calories"] for f in skipped_foods)
    new_kcal = sum(f["calories"] for f in new_foods)
    delta_kcal = new_kcal - skipped_kcal

    replaced_meal = {**meal, "foods": updated_foods, "edited": True}
    meals = [replaced_meal if m["id"] == meal["id"] else m for m in diet["meals"]]
    adjusted_meals, rebalanced, had_adjustable, near_ceiling, protein_poor = _rebalance(
        meals, adjustable_ids, tgt, diet.get("original_meals"),
    )

    skipped_label = ", ".join(f["name"] for f in skipped_foods)
    new_label = ", ".join(f["name"] for f in new_foods)
    if skipped_foods and new_foods:
        headline = (
            f"Trocamos {skipped_label} por {new_label} em {meal['name']} "
            f"(diferença de {abs(round(delta_kcal))} kcal)."
        )
    elif skipped_foods and not new_foods:
        headline = f"Registramos que você não comeu {skipped_label} em {meal['name']} ({round(delta_kcal)} kcal)."
    elif new_foods:
        headline = f"Registramos {new_label} (~{round(new_kcal)} kcal) a mais em {meal['name']}."
    else:
        headline = f"Nenhuma mudança registrada em {meal['name']}."

    result = _build_result(
        diet, adjusted_meals, tgt, headline, rebalanced, had_adjustable, adjustable_ids, near_ceiling, protein_poor,
        pre_rebalance_meals=meals,
    )
    result["matched_food"] = new_label or skipped_label
    result["match_confidence"] = "alta"
    result["delta_calories"] = round(delta_kcal, 1)
    return result


def apply_changes(
    diet: dict, changes: list[dict], already_eaten_ids: list[str] | None = None,
    targets: dict | None = None, still_to_eat_ids: set[str] | None = None,
) -> dict:
    """
    Aplica VÁRIAS mudanças, em refeições diferentes, numa conta só.

    É o que as três funções manuais fazem uma de cada vez, generalizado: a
    pessoa pode dizer numa frase só que não comeu o pão do café, vai trocar o
    lanche e está sem azeite pro jantar. As trocas são todas aplicadas
    primeiro e o rebalanceamento roda UMA vez sobre o resultado, senão cada
    ajuste corrigiria o anterior e o dia ficaria distorcido.

    `changes`: [{"meal_id", "skipped_names": [...], "new_foods": [...]}].
    Refeições ajustáveis = todas as que não foram mencionadas em `changes` e
    que a pessoa ainda não comeu (`already_eaten_ids`), já que só essas ainda
    dá pra mexer.

    `still_to_eat_ids`: refeições mexidas que a pessoa ainda VAI comer. Só
    valem quando não sobra nenhuma outra para compensar ("estou sem carne
    para a janta" com o resto do dia comido): aí o restante do prato se
    ajusta. O que ela declarou continua intocável.
    """
    tgt = _targets(diet, targets)
    # Refeição que só voltou ao planejado não conta como mexida: a porção dela
    # segue disponível pra compensar o resto do dia.
    touched_ids = {
        c["meal_id"] for c in changes
        if c.get("meal_id") and (not c.get("restore") or c.get("skipped_names") or c.get("new_foods"))
    }
    already_eaten = set(already_eaten_ids or [])
    # Desfazer algo também desfaz as compensações: as refeições que a pessoa
    # não mexeu nem comeu voltam ao planejado antes do novo ajuste.
    originals: dict[str, list[dict]] = {}
    if any(c.get("restore") for c in changes):
        originals = {m["id"]: m["foods"] for m in diet.get("original_meals") or []}

    meals = []
    total_delta = 0.0
    labels: list[str] = []
    for meal in diet["meals"]:
        change = next((c for c in changes if c.get("meal_id") == meal["id"]), None)
        if change is None:
            if (
                meal["id"] in originals and meal["id"] not in already_eaten and not meal.get("edited")
                and not any(f.get("declared") for f in meal["foods"])
            ):
                meal = {**meal, "foods": [dict(f) for f in originals[meal["id"]]]}
            meals.append(meal)
            continue
        skipped_set = set(change.get("skipped_names") or [])
        new_foods = change.get("new_foods") or []
        # No "voltar ao planejado" as mudanças valem sobre a refeição original.
        base = change.get("base_foods") if change.get("restore") else meal["foods"]
        kept = [f for f in base if f["name"] not in skipped_set]
        removed = [f for f in base if f["name"] in skipped_set]
        # substituto escolhido pelo app (alimento em falta): não é declarado
        merged = merge_foods(kept + _declared(new_foods) + (change.get("stand_ins") or []))
        total_delta += sum(f["calories"] for f in merged) - sum(f["calories"] for f in meal["foods"])
        if change.get("restore") and not removed and not new_foods:
            labels.append(f"{meal['name']} de volta ao planejado")
        elif removed and new_foods:
            labels.append(f"{', '.join(f['name'] for f in removed)} por {', '.join(f['name'] for f in new_foods)} em {meal['name']}")
        elif removed:
            labels.append(f"sem {', '.join(f['name'] for f in removed)} em {meal['name']}")
        elif new_foods:
            labels.append(f"{', '.join(f['name'] for f in new_foods)} a mais em {meal['name']}")
        updated = {**meal, "foods": merged}
        updated.pop("edited", None)
        if removed or new_foods:
            updated["edited"] = True
        meals.append(updated)

    adjustable_ids = {
        m["id"] for m in diet["meals"]
        if m["id"] not in touched_ids and m["id"] not in already_eaten
    }
    if not adjustable_ids:
        adjustable_ids = touched_ids & set(still_to_eat_ids or set()) - already_eaten
    # Se depois de desfazer não sobrou nenhum desvio, o dia volta exatamente
    # ao planejado: não há o que compensar.
    if originals and not any(m.get("edited") or any(f.get("declared") for f in m["foods"]) for m in meals):
        adjustable_ids = set()
    adjusted_meals, rebalanced, had_adjustable, near_ceiling, protein_poor = _rebalance(
        meals, adjustable_ids, tgt, diet.get("original_meals"),
    )

    headline = f"Registramos: {'; '.join(labels)}." if labels else "Nenhuma mudança registrada."
    result = _build_result(
        diet, adjusted_meals, tgt, headline, rebalanced, had_adjustable, adjustable_ids, near_ceiling, protein_poor,
        pre_rebalance_meals=meals,
    )
    result["matched_food"] = None
    result["match_confidence"] = "alta"
    result["delta_calories"] = round(total_delta, 1)
    # Refeição que a pessoa pediu de volta não perde alimento inteiro depois
    # (ver tighten_macros).
    result["keep_whole_meal_ids"] = [c["meal_id"] for c in changes if c.get("restore")]
    return result


def log_ate_different(
    diet: dict, skipped_names: list[str], new_foods: list[dict], meal_id: str | None, targets: dict | None = None,
) -> dict:
    meal = next((m for m in diet["meals"] if m["id"] == meal_id), None) or _pick_default_meal(diet, forward_looking=False)
    adjustable_ids = _meals_after(diet["meals"], meal["id"])
    return _apply_deviation(diet, meal, skipped_names, new_foods, adjustable_ids, targets)


def log_will_eat_different(
    diet: dict, skipped_names: list[str], new_foods: list[dict], meal_id: str | None,
    already_eaten_ids: list[str] | None = None, targets: dict | None = None,
) -> dict:
    """
    `already_eaten_ids`: refeições que a pessoa já comeu hoje (informado por
    ela, não dá pra inferir só pelo horário planejado) e por isso NÃO devem
    ser mexidas no reajuste. Todas as outras (menos a própria refeição sendo
    trocada) são ajustáveis, independente da ordem na lista.
    """
    meal = next((m for m in diet["meals"] if m["id"] == meal_id), None) or _pick_default_meal(diet, forward_looking=True)
    already_eaten = set(already_eaten_ids or [])
    adjustable_ids = {m["id"] for m in diet["meals"] if m["id"] not in already_eaten and m["id"] != meal["id"]}
    return _apply_deviation(diet, meal, skipped_names, new_foods, adjustable_ids, targets)


def log_missing_food(diet: dict, missing_food_name: str, meal_id: str, substitutes: list[dict], targets: dict | None = None) -> dict:
    meal = next((m for m in diet["meals"] if m["id"] == meal_id), None)
    if meal is None:
        raise ValueError("Refeição não encontrada")
    missing_food = next((f for f in meal["foods"] if f["name"] == missing_food_name), None)
    if missing_food is None:
        raise ValueError("Alimento não encontrado na refeição")

    tgt = _targets(diet, targets)
    substitutes_kcal = sum(f["calories"] for f in substitutes)
    delta_kcal = substitutes_kcal - missing_food["calories"]

    new_foods: list[dict] = []
    for f in meal["foods"]:
        if f["name"] == missing_food_name:
            new_foods.extend(_declared(substitutes))
        else:
            new_foods.append(f)
    updated_meal = {**meal, "foods": new_foods, "edited": True}
    meals = [updated_meal if m["id"] == meal["id"] else m for m in diet["meals"]]
    adjustable_ids = _meals_after(meals, meal["id"])
    adjusted_meals, rebalanced, had_adjustable, near_ceiling, protein_poor = _rebalance(
        meals, adjustable_ids, tgt, diet.get("original_meals"),
    )

    names = ", ".join(f["name"] for f in substitutes)
    headline = (
        f"Trocamos {missing_food['name']} por {names} em {meal['name']} "
        f"(diferença de {abs(round(delta_kcal))} kcal)."
    )
    result = _build_result(
        diet, adjusted_meals, tgt, headline, rebalanced, had_adjustable, adjustable_ids, near_ceiling, protein_poor,
        pre_rebalance_meals=meals,
    )
    result["matched_food"] = names
    result["match_confidence"] = "alta"
    result["delta_calories"] = round(delta_kcal, 1)
    return result
