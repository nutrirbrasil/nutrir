"""
Rotas do Noo, o chat do Nootr.

É a "quarta porta" das substituições: as três funções manuais (comi diferente,
vou comer diferente, estou em falta) continuam existindo como o caminho de
precisão, e o Noo é o caminho conversacional que faz as três de uma vez. A
pessoa descreve em texto livre o que mudou em QUALQUER combinação de refeições
e ele aplica tudo junto (ver diet_engine.apply_changes), explicando o que fez.

Limite diário por conta (ver services/limits.DAILY_AI_USES): cada mensagem é
uma chamada de IA, e o teto é o mesmo das funções manuais.
"""
import base64
import re

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from backend.app.auth import CurrentUser, CurrentUserDep
from backend.app.services import (
    ai, day_topup, diet_engine, energy, food_matcher, limits, repository,
)
from backend.app.routes.nootr.diets import FoodIn
from backend.app.services.locks import one_at_a_time
from backend.app.services.nutrition import resolve_food
from backend.app.services.portion import parse_portion

router = APIRouter(prefix="/nootr/noo", tags=["Nootr - Noo"])

# Formatos que os navegadores de fato gravam com MediaRecorder (webm/ogg no
# Chrome/Firefox, mp4/aac no Safari) e que o Gemini aceita como inline_data.
_AUDIO_MIME_TYPES = {
    "audio/webm", "audio/ogg", "audio/mp4", "audio/mpeg", "audio/aac", "audio/wav",
}
# ~2 minutos de voz comprimida com folga. É um recado curto ("comi X e Y no
# almoço"), não um áudio longo, e o limite protege o custo da transcrição.
_MAX_AUDIO_BYTES = 4 * 1024 * 1024

# Quando um "added" sozinho (sem nenhum "skipped" junto) já passa dessa fração
# das calorias da refeição planejada, ele é grande o bastante pra SER a
# refeição, não só um extra nela (ver regra 15 do prompt e o uso em
# _run_turn). Pedido explícito: "comi pizza no jantar" é ambíguo entre "a
# pizza substituiu o jantar" e "comi a pizza além do jantar inteiro", e só a
# segunda leitura é uma pura adição.
_AMBIGUOUS_ADDITION_RATIO = 0.5
_MIN_MEAL_KCAL_TO_ASK = 60.0

# Frases que já desambiguam sozinhas, sem precisar perguntar (ver
# _disambiguates_addition_vs_replacement). Comparadas contra o texto
# NORMALIZADO (sem acento, minúsculo, ver food_matcher.normalize), por isso
# aqui também vêm sem acento.
_ADDITION_CLEAR_PHRASES = (
    "alem", "tambem", "junto com", "a mais", "de sobremesa", "extra", "depois da", "depois do",
)
_REPLACEMENT_CLEAR_PHRASES = (
    "no lugar", "em vez", "ao inves", "em substituicao", "substitu", "troquei", "trocando",
)


def _disambiguates_addition_vs_replacement(text_norm: str) -> bool:
    """True se a própria mensagem já deixa claro se um alimento grande citado
    é pra ENTRAR NO LUGAR da refeição planejada ou ALÉM dela, dispensando a
    pergunta de esclarecimento (ver _AMBIGUOUS_ADDITION_RATIO)."""
    return any(p in text_norm for p in (*_ADDITION_CLEAR_PHRASES, *_REPLACEMENT_CLEAR_PHRASES))


_NAME_STOPWORDS = {"de", "da", "do", "das", "dos", "com", "em", "e", "a", "o", "na", "no"}


def _name_tokens(name: str) -> set[str]:
    return {
        food_matcher._singular(t) for t in food_matcher.normalize(name).split() if t not in _NAME_STOPWORDS
    }


def _match_skipped(foods: list[dict], skipped: list[str]) -> tuple[list[str], list[str]]:
    """Casa os nomes que a IA pôs em `skipped` com os alimentos reais da
    refeição. Devolve (nomes dos alimentos a tirar, nomes que não casaram).

    O nome nem sempre volta idêntico: a IA encurta ("ovo" pra "Ovo de galinha")
    ou repete a quantidade da tabela ("Pão de forma sem glúten (2 fatias)").
    Igualdade exata deixava o item no plano enquanto a `reply` dizia que tinha
    saído. Aqui vale igualdade, ou um nome contido no outro (por palavras), e
    só quando UM alimento é o melhor candidato: com dois empatados ("pão" com
    pão de forma e pão francês na mesma refeição) não chuta qual tirar."""
    matched: list[str] = []
    not_found: list[str] = []
    for raw in skipped:
        key = food_matcher.normalize(raw).split()
        exact = [f for f in foods if food_matcher.normalize(f["name"]).split() == key]
        if exact:
            candidates = exact
        else:
            tokens = _name_tokens(raw)
            named = [f for f in foods if tokens and tokens <= _name_tokens(f["name"])]
            if named:
                # A IA encurtou o nome: só vale se um alimento é o único que o contém.
                candidates = named if len(named) == 1 else []
            else:
                # A IA acrescentou palavras (quantidade da tabela): vence o alimento
                # cujo nome inteiro aparece no texto dela, com mais palavras.
                inside = [(len(ft), f) for f in foods if (ft := _name_tokens(f["name"])) and ft <= tokens]
                top = max((n for n, _ in inside), default=0)
                best = [f for n, f in inside if n == top]
                candidates = best if len(best) == 1 else []
        if candidates:
            name = candidates[0]["name"]
            if name not in matched:
                matched.append(name)
        else:
            not_found.append(raw)
    return matched, not_found


class NooMessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


def _targets_for(profile: dict | None, day_plan: dict) -> dict:
    """Metas do dia (mesma fonte das substituições manuais, ver energy.day_targets)."""
    profile = profile or {}
    return energy.day_targets(
        profile, day_plan["daily_calories"], day_plan["daily_protein_g"],
        day_plan["daily_carbs_g"], day_plan["daily_fat_g"],
    )


def _resolve_added(
    items: list[dict], prefs: dict, country: str, text_norm_history: str, unresolved: list[str],
    blocked_allergens: list[str] | None = None,
    allergy_warnings: list[str] | None = None,
) -> list[dict]:
    """Casa os alimentos que o Noo propôs com a TACO.

    O filtro de alergia (matches_allergen) só é aplicado a um item se a
    PRÓPRIA PESSOA não citou esse alimento em nenhuma mensagem dela hoje
    (`text_norm_history`, não só a atual, ver call site pra entender por quê:
    o nome do alimento pode ter vindo numa mensagem anterior, com a
    quantidade só chegando nesta): nesse caso é o Nootr escolhendo por conta
    própria (ex: "quero algo a mais no jantar" -> a IA decide o quê), e aí a
    barreira de segurança vale. Se a pessoa citou o alimento (ex: "comi
    amendoim"), ela já decidiu por conta própria, não faz sentido bloquear o
    registro do que ela mesma disse que comeu/vai comer, só porque bate com
    uma alergia cadastrada.

    `unresolved`: lista (compartilhada entre chamadas) onde entram os nomes
    de alimentos que nem a busca determinística nem a IA de estimativa
    souberam identificar, pra send_message avisar a pessoa a cadastrar em
    "Meus Alimentos" em vez de aplicar um chute genérico sem relação com o
    alimento real.

    `blocked_allergens`: lista (compartilhada entre chamadas) onde entram os
    nomes de itens que o filtro de alergia acima BLOQUEOU de verdade. Sem
    isso, a `reply` da IA (gerada ANTES desse filtro rodar) continuava
    afirmando que um ingrediente entrou no cálculo (ex: "vou considerar
    frango, farinha, ovo e óleo" pra decompor uma torta) mesmo quando a
    farinha foi barrada por causa de alergia a glúten, uma resposta que
    mente sobre o que aconteceu de verdade pra alguém com restrição real.

    Propositalmente NÃO usa a preferência da despensa (`preferred_taco_ids`)
    pra desempatar o match: aqui é uma descrição de um evento real específico, e
    a despensa pode ter justamente a versão "sem alérgeno" de um alimento
    (ex: "Pão de forma sem glúten" de quem é alérgico a glúten), o que
    esconderia silenciosamente o alérgeno de verdade quando a pessoa descreve
    ter comido a versão comum (achado testando ao vivo)."""
    tie_resolver = ai.build_country_tie_resolver(country)
    allergies = prefs.get("allergies") or []
    disliked_ids = food_matcher.disliked_taco_ids(prefs)

    out: list[dict] = []
    for item in items:
        # Quantidade vazia = o próprio Noo não soube que porção assumir e já
        # perguntou na `reply` (ver regra 11/quantity vazio do prompt), não
        # aplica esse item agora, só quando a pessoa responder a quantidade.
        if not item["quantity"].strip():
            continue
        match = food_matcher.find_food(item["name"], tie_resolver=tie_resolver)
        # Alimento que a busca determinística não cobre (nem TACO, nem extra,
        # nem lista de itens comuns): em vez do placeholder genérico ancorado
        # só na caloria da refeição, pede uma estimativa nutricional real pra
        # IA (ex: "kingcrab"). Se a IA também não reconhecer, não aplica nada
        # (chutar macros de um alimento que ninguém identificou seria pior
        # que não registrar), avisa a pessoa a cadastrar em Meus Alimentos.
        if match.source == "estimate":
            estimated = ai.estimate_unknown_food(item["name"])
            if not estimated:
                unresolved.append(item["name"])
                continue
            match = food_matcher.MatchResult(
                name=item["name"].strip().capitalize(),
                calories=estimated["kcal_100g"], protein_g=estimated["protein_100g"],
                carbs_g=estimated["carbs_100g"], fat_g=estimated["fat_100g"],
                grams=100.0, source="ai_estimate", confidence="media",
            )
        # Confere tanto o nome que a IA propôs quanto o nome REAL do alimento
        # casado: a IA às vezes reformula o que a pessoa disse (ex: pessoa
        # disse "danoninho", IA propõe "petit suisse", o nome real casado é
        # "Queijo 'petit suisse' (Danoninho)"), então só olhar pro texto da
        # IA perdia a menção que a pessoa realmente fez.
        candidate_words = [
            w for w in food_matcher.normalize(item["name"] + " " + match.name).split() if len(w) > 3
        ]
        user_named_it = any(w in text_norm_history for w in candidate_words)
        # Mesmo raciocínio acima, mas pra apelido (ex: "cacetinho"): a IA
        # normaliza o nome pro alimento "oficial" (ex: "pão francês") antes
        # de devolver o item, então nem a palavra que a IA propôs nem a do
        # alimento casado batem contra o texto original, que só tem o
        # apelido. Duas descrições que resolvem pra EXATAMENTE a mesma
        # macro-assinatura de _COMMON_FOODS são apelidos do mesmo alimento,
        # mesmo com chaves de nome diferentes (ver food_matcher.common_food_signature).
        if not user_named_it and match.source == "common":
            user_named_it = food_matcher.common_food_signature(text_norm_history) == food_matcher.common_food_signature(item["name"])
        # Checa o nome que o Noo propôs (`item["name"]`) JUNTO com o alimento
        # casado (`match.name`), concatenados na mesma string, não um OR de
        # duas checagens separadas: quando o matcher cai num item comum/
        # estimativa genérica, o nome final pode perder a palavra que
        # denunciava o alérgeno OU perder um "sem X" que a descrição original
        # declarava (ex: "hambúrguer sem pão" casando com o item genérico
        # "Hamburguer", que
        # por padrão conta como glúten). Concatenado, o "sem pão" e o
        # "hamburguer" ficam visíveis juntos pra `matches_allergen` decidir.
        # Aversão ("Não gosto") segue a mesma regra da alergia: a IA não escolhe
        # esse alimento por conta própria, mas se a PESSOA citou, vale.
        blocks = food_matcher.matches_allergen(f"{match.name} {item['name']}", allergies) or (
            match.taco_id is not None and match.taco_id in disliked_ids
        )
        if not user_named_it and blocks:
            if blocked_allergens is not None:
                blocked_allergens.append(match.name)
            continue
        # Registrado porque foi ela quem citou, mas o aviso não pode depender
        # de a IA lembrar de fazê-lo.
        if allergy_warnings is not None and food_matcher.matches_allergen(f"{match.name} {item['name']}", allergies):
            allergy_warnings.append(match.name)
        # Medida caseira das nossas tabelas primeiro; senão, o peso que a IA
        # calculou pra quantidade dita. O padrão do alimento (150g na TACO) só
        # sobra se nenhum dos dois existir: sem isso "1 fio de azeite" virava
        # 150g e "2 long necks" contava uma lata só.
        grams = (
            parse_portion(item["quantity"], food_hint=item["name"])
            or item.get("grams") or match.grams or 100.0
        )
        label = item["quantity"][:60] or None
        if match.taco_id is not None:
            resolved = resolve_food(FoodIn(taco_id=match.taco_id, grams=grams, quantity_label=label))
            if resolved:
                out.append(resolved)
            continue
        # Fora da TACO (item comum ou estimativa): entra como alimento próprio
        # com as macros por 100g que o matcher estimou.
        base = match.grams or 100.0
        ratio = 100.0 / base
        resolved = resolve_food(FoodIn(
            name=match.name[:120], grams=grams, quantity_label=label,
            kcal_100g=round(match.calories * ratio, 1),
            protein_100g=round(match.protein_g * ratio, 1),
            carbs_100g=round(match.carbs_g * ratio, 1),
            fat_100g=round(match.fat_g * ratio, 1),
        ))
        if resolved:
            out.append(resolved)
    return out


# Promessa de fazer depois o que o app já fez (texto sem acento).
_PROMISES_LATER = re.compile(
    r"\b(sera|serao|vai|vou|vamos|irei)\b[^.!?]*?\b(ajust|reajust|redistribu|recalcul|adicion|registr|inclu|"
    r"troc|retir|tir)\w*|\b(assim que|quando) voce comer\b"
)


def _without_later_promises(reply: str) -> str:
    """A resposta da IA sai antes do motor e às vezes diz "o resto do dia será
    ajustado": quando a tela já mudou, essas frases saem."""
    sentences = re.split(r"(?<=[.!?])\s+", reply.strip())
    # Se o motor já aplicou, "quanto/qual a quantidade?" não faz mais sentido:
    # com quantidade pendente nada teria sido aplicado.
    kept = [
        s for s in sentences
        if not _PROMISES_LATER.search(food_matcher.normalize(s))
        and not (s.rstrip().endswith("?") and "quant" in food_matcher.normalize(s))
    ]
    return " ".join(kept) or "Pronto, já ajustei o seu dia."


# Frases em que a IA diz que JÁ mexeu no dia (texto sem acento).
_CLAIMS_DONE = re.compile(
    r"\b(troquei|retirei|tirei|removi|adicionei|inclui|registrei|ajustei|reajustei|reduzi|aumentei|"
    r"substitui|recalculei|anotei|criei|corrigi|desfiz|restaurei|atualizei|coloquei)\b"
)

def _unapplied_reply(reply: str) -> str:
    """Nada foi aplicado no dia, mas a IA narrou no passado ("troquei", "corrigi").
    Fica só o que ela PERGUNTOU; sem pergunta, a resposta honesta é que nada mudou."""
    sentences = re.split(r"(?<=[.!?])\s+", reply.strip())
    questions = [s for s in sentences if s.rstrip().endswith("?")]
    if questions:
        return " ".join(questions) + " Ainda não mudei nada no seu dia."
    return "Não mudei nada no seu dia com isso. Se foi algo com calorias, me diz o que e quanto que eu ajusto."


# "coloca outra verdura", "quero outra opção", "tem outra?": pediu OPÇÕES, não
# disse o que quer no lugar (texto sem acento).
_WANTS_OTHER = re.compile(
    r"(?<![a-z])(troc|mud|colo|poe|bota|quer|quis|tem|suger|prefir)[a-z]*( [a-z]+){0,3} "
    r"(outra|outro|outras|outros) (opcao|opcoes|coisa|verdura|legume|fruta|carboidrato|proteina|"
    r"alimento|bebida|lanche|sabor)|algo diferente|tem outra(?![a-z])"
)

_ONLY_WORD = re.compile(r"(?<![a-z])(apenas|so|somente)(?![a-z])")
# "só mais um", "só 2 a mais": é acréscimo, não o total da refeição.
_EXTRA_WORDS = re.compile(r"(?<![a-z])(a mais|mais (um|uma|\d)|tambem|de novo|outro|outra|extra|repeti)")


# Alguma quantidade dita pela pessoa (texto sem acento). Sem nenhuma, um número
# vindo da IA ("2 unidades", "120g") para um alimento que ela citou é chute.
_SAID_AMOUNT = re.compile(
    r"\d|(?<![a-z])(um|uma|uns|umas|dois|duas|tres|quatro|cinco|seis|sete|oito|nove|dez|meio|meia|metade|"
    r"dobro|pouco|bastante|muito|varios|varias|prato|copo|fatia|colher|pote|xicara|concha|pedaco|porcao|lata|"
    r"taca|scoop|unidade|gramas)(?![a-z])"
)
_DEFAULT_AMOUNT = re.compile(r"^\s*\d")


_ASKS_SUGGESTION = re.compile(r"(?<![a-z])(algo|alguma coisa|sugere|sugira|sugestao|opcao|opcoes)(?![a-z])")


# Falta de um alimento (e não recusa): vale repor na própria refeição.
_MISSING_FOOD = re.compile(r"(?<![a-z])(estou sem|to sem|tou sem|nao tenho|nao tem|acabou|acabaram)(?![a-z])")


# A pessoa contando o que já comeu.
_ALREADY_ATE = re.compile(r"(?<![a-z])(comi|tomei|almocei|jantei|lanchei)(?![a-z])")


# Só o que ainda vai ser comido (mais estrito que `_STILL_TO_EAT`).
_WILL_EAT = re.compile(r"(?<![a-z])(vou|vamos|quero|queria)(?![a-z])")


# A pessoa ainda VAI comer a refeição de que está falando.
_STILL_TO_EAT = re.compile(
    r"(?<![a-z])(vou|vamos|estou sem|to sem|tou sem|nao tenho|nao tem|acabou|acabaram|quero|queria)(?![a-z])"
)
# "bombom de sobremesa na janta": é do jantar, não uma refeição nova.
_DESSERT_OF = re.compile(r"(?<![a-z])(janta|jantar|almoco)(?![a-z])")


def _dessert_meal(label: str, text_norm: str, meals: list[dict]) -> dict | None:
    """A refeição de que a sobremesa faz parte, quando a IA criou uma nova."""
    if food_matcher.normalize(label) not in ("ceia", "sobremesa") or "sobremesa" not in text_norm or "depois" in text_norm:
        return None
    cited = _DESSERT_OF.search(text_norm)
    if not cited:
        return None
    wanted = "almoc" if cited.group(1) == "almoco" else "jant"
    return next((m for m in meals if wanted in food_matcher.normalize(m["name"])), None)


# Quando faltam calorias e as refeições do dia já estão no limite, o Noo oferece
# uma Ceia. A pergunta fica na conversa, e é a própria conversa que diz se a
# próxima mensagem é a resposta (nada novo no banco).
_CEIA_QUESTION = (
    "Suas refeições atuais já estão no limite. Gostaria que eu adicionasse uma nova refeição (Ceia)?"
)
_YES_WORDS = ("sim", "s", "quero", "pode", "claro", "ok", "okay", "adiciona", "adicione", "bora", "manda", "isso",
              "aceito", "topo", "com certeza", "por favor", "uhum", "ta bom", "beleza")
_NO_WORDS = ("nao", "n", "deixa", "melhor nao", "dispenso", "nem", "agora nao", "nao precisa", "nao quero")


def _answer_to_ceia(text_norm: str) -> bool | None:
    """True/False se a mensagem é um sim/não curto, None se é outra coisa."""
    if len(text_norm.split()) > 5:
        return None
    for words, value in ((_NO_WORDS, False), (_YES_WORDS, True)):
        for w in words:
            if text_norm == w or text_norm.startswith(w + " ") or text_norm.startswith(w + ","):
                return value
    return None


def _pantry_ceia(meals: list[dict], targets: dict, user: CurrentUser, prefs: dict, country: str) -> dict | None:
    """Uma ceia com itens da despensa da pessoa, pedida à IA (uma chamada curta)
    e depois ajustada no código para fechar as calorias que faltam. None se não
    há despensa, a IA falhou ou nada do que ela sugeriu serve."""
    kcal, protein, carbs, fat = day_topup.ceia_need(meals, targets)
    if kcal < 60:
        return None
    suggested = ai.suggest_ceia(prefs, kcal, protein, carbs, fat)
    foods = _resolve_added(suggested, prefs, country, "", [], [])
    foods = [f for f in foods if f.get("grams")]
    total = sum(f["calories"] for f in foods)
    if not foods or total <= 0:
        return None
    factor = min(max(kcal / total, 0.5), 1.6)
    foods = [diet_engine._scale_food(f, factor) for f in foods]
    return {"id": f"meal-noo-{len(meals) + 1}", "name": "Ceia", "time": "22:30", "foods": foods}


def _ceia_turn(answer: bool, text: str, day_plan: dict, targets: dict, user: CurrentUser, used: int, limit: int, prefs: dict, country: str) -> dict:
    """Responde o sim ou não da Ceia. O não é de graça. O sim gasta um uso de IA
    (a ceia sai da despensa da pessoa); sem despensa ou com a IA fora, o Noo
    diz que não conseguiu, sem montar uma ceia pronta."""
    day_view = None
    spent = 0
    if not answer:
        reply = "Tudo bem, mantive o dia no limite do que dava para ajustar."
    else:
        meals = day_plan["meals"]
        ceia = None
        if not any("ceia" in food_matcher.normalize(m["name"]) for m in meals):
            ceia = _pantry_ceia(meals, targets, user, prefs, country)
            spent = 1
        if ceia is None:
            reply = (
                "Não consegui montar uma ceia com os itens da sua despensa agora. "
                "Seu dia fica no limite do que dá para ajustar."
            )
        else:
            after = [*meals, ceia]
            day_view = diet_engine.build_day_view(meals, after)
            repository.update_day_plan_meals(user, day_plan["id"], after)
            foods = ", ".join(f"{f['name']} ({f['quantity']})" for f in ceia["foods"])
            kcal = round(sum(f["calories"] for f in ceia["foods"]))
            reply = f"Pronto, adicionei a Ceia às {ceia['time']}: {foods}, cerca de {kcal} kcal."
            gap = _day_gap_note({
                "targets": targets,
                "remaining_calories": targets["calories"] - sum(f["calories"] for m in after for f in m["foods"]),
                "remaining_protein_g": targets["protein_g"] - sum(f["protein_g"] for m in after for f in m["foods"]),
                "remaining_fat_g": targets["fat_g"] - sum(f["fat_g"] for m in after for f in m["foods"]),
            })
            if gap:
                reply += f"\n\n{gap}"
    repository.insert_noo_message(user, "user", text)
    repository.insert_noo_message(user, "assistant", reply, day_view)
    if spent:
        used += 1
        repository.record_ai_use(user, day_plan["id"], used)
    return {"reply": reply, "day": day_view, "targets": targets, "remaining": max(limit - used, 0), "limit": limit}


def _outside_swap(result: dict, swap: dict) -> bool:
    """A carne que entrou numa troca do motor veio da lista dele, e não da despensa?"""
    return any(
        t["meal_name"] == swap["meal"] and swap["replaced_by"] in t["additions"] and t.get("outside_pantry")
        for t in result.get("topup_applied") or []
    )


def _day_gap_note(result: dict) -> str | None:
    """Frase honesta com o que o dia ainda deve/passa da meta depois do ajuste,
    ou None se fechou dentro da tolerância (calorias: diet_engine.calorie_tolerance;
    proteína e gordura: diet_engine.MACRO_TOLERANCE_G, pra cima e pra baixo)."""
    cal = result.get("remaining_calories") or 0
    tolerance = diet_engine.calorie_tolerance(result["targets"]["calories"])
    parts = []
    if abs(cal) > tolerance:
        parts.append(f"{abs(round(cal))} kcal {'abaixo' if cal > 0 else 'acima'} da meta")
    for key, label in (("remaining_protein_g", "proteína"), ("remaining_fat_g", "gordura")):
        gap = result.get(key) or 0
        limit = diet_engine.FAT_TOLERANCE_G if key == "remaining_fat_g" else diet_engine.MACRO_TOLERANCE_G
        if abs(gap) > limit:
            parts.append(f"{abs(round(gap))}g de {label} {'abaixo' if gap > 0 else 'acima'} da meta")
    if not parts:
        return None
    listed = parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} e {parts[-1]}"
    return (
        f"Só um aviso: com essa mudança o dia fechou {listed}. "
        f"Não consegui compensar tudo com o que ainda resta do dia."
    )


@router.get("")
def get_conversation(user: CurrentUser = CurrentUserDep):
    """Conversa de hoje + quanto ainda resta de mensagens.

    `already_eaten_ids`: `None` quando ainda não perguntamos quais refeições
    já rolaram hoje (o front mostra o checklist inicial nesse caso, ver
    components/NooChat.tsx), uma lista (mesmo vazia) quando já perguntamos.
    """
    day_plan = repository.get_or_create_day_plan(user)
    used = (day_plan or {}).get("noo_messages_used") or 0
    limit = limits.daily_ai_limit((day_plan or {}).get("noo_reset_count") or 0)
    return {
        "messages": repository.list_noo_messages_today(user),
        "used": used,
        "limit": limit,
        "remaining": max(limit - used, 0),
        "already_eaten_ids": (day_plan or {}).get("noo_already_eaten"),
    }


class AlreadyEatenIn(BaseModel):
    meal_ids: list[str] = Field(default_factory=list)


@router.put("/already-eaten")
def set_already_eaten(body: AlreadyEatenIn, user: CurrentUser = CurrentUserDep):
    """
    Checklist inicial do Noo: quais refeições a pessoa já comeu hoje, ANTES
    de começar a conversa de verdade (ver components/NooChat.tsx). Não é uma
    mensagem de chat (não consome o limite diário de IA, não é uma chamada de
    IA), só grava a informação determinística que os turnos seguintes do Noo
    (e o motor de rebalanceamento) vão respeitar (ver _run_turn abaixo).

    Une com o que já estava marcado em vez de substituir (mesmo raciocínio de
    `_run_turn`: só ADICIONA conhecimento, nunca destrava de volta uma
    refeição que já tinha sido confirmada como comida).
    """
    day_plan = repository.get_or_create_day_plan(user)
    if day_plan is None:
        raise HTTPException(status_code=409, detail="Monte sua dieta primeiro em /dieta.")
    known_ids = {m["id"] for m in day_plan["meals"]}
    merged = sorted({*(day_plan.get("noo_already_eaten") or []), *(body.meal_ids)} & known_ids)
    repository.update_noo_already_eaten(user, day_plan["id"], merged)
    return {"already_eaten_ids": merged}


@router.post("")
def send_message(body: NooMessageIn, user: CurrentUser = CurrentUserDep):
    """
    Um turno de conversa. Quando o Noo entende que algo mudou no dia, as
    mudanças são aplicadas na hora sobre o plano do dia (nunca na dieta
    template, igual às substituições manuais) e a resposta já volta com o dia
    ajustado e o diff do que mudou.
    """
    with one_at_a_time(user.id, "ia"):
        return _run_turn(body.text, user)


@router.post("/audio")
async def send_audio(file: UploadFile = File(...), user: CurrentUser = CurrentUserDep):
    """
    Mesmo turno de conversa, só que falado: o áudio é transcrito e o texto segue
    EXATAMENTE o mesmo caminho de uma mensagem digitada, inclusive
    consumindo uma mensagem do limite do dia.

    A transcrição vira a mensagem e o áudio fica junto dela (a limpeza do
    banco apaga os dois em até 48h). A resposta devolve `transcript` pro chat
    mostrar o que foi entendido (a pessoa precisa poder conferir e corrigir).
    """
    with one_at_a_time(user.id, "ia"):
        return await _audio_turn(file, user)


async def _audio_turn(file: UploadFile, user: CurrentUser) -> dict:
    # O MediaRecorder do navegador manda o codec junto ("audio/webm;codecs=opus"),
    # o tipo base é o que interessa aqui e é o que o Gemini espera.
    mime = (file.content_type or "").split(";")[0].strip().lower()
    if mime not in _AUDIO_MIME_TYPES:
        raise HTTPException(status_code=400, detail="Formato de áudio não suportado.")

    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Áudio vazio.")
    if len(raw) > _MAX_AUDIO_BYTES:
        raise HTTPException(status_code=400, detail="Áudio muito longo (máximo 2 minutos).")

    # Limite do dia conferido ANTES de transcrever: a transcrição é uma
    # chamada de IA à parte, não faz sentido gastá-la num turno que o
    # _run_turn vai recusar logo depois de qualquer jeito.
    day_plan = repository.get_or_create_day_plan(user)
    if day_plan is None:
        raise HTTPException(status_code=409, detail="Monte sua dieta primeiro em /dieta.")
    limits.check_daily_ai(day_plan)

    try:
        transcript = ai.transcribe_audio(raw, mime)
    except ai.AIError as exc:
        raise HTTPException(
            status_code=502, detail="Não consegui transcrever o áudio agora, tente de novo em instantes.",
        ) from exc
    transcript = transcript.strip()[:1000]
    if not transcript:
        raise HTTPException(status_code=422, detail="Não consegui entender o áudio. Tenta de novo?")

    # O áudio vai junto da mensagem pra pessoa conseguir reouvir o que ela
    # mesma falou (estilo WhatsApp) e conferir contra a transcrição.
    audio_url = f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"
    result = _run_turn(transcript, user, audio=audio_url)
    return {**result, "transcript": transcript, "audio": audio_url}


def _run_turn(text: str, user: CurrentUser, audio: str | None = None) -> dict:
    """
    O turno de conversa em si, compartilhado pelo texto digitado e pelo áudio
    transcrito (ver send_message/send_audio): a partir daqui os dois são
    exatamente a mesma coisa, uma mensagem de texto da pessoa.
    """
    profile = repository.get_profile(user)
    day_plan = repository.get_or_create_day_plan(user)
    if day_plan is None:
        raise HTTPException(status_code=409, detail="Monte sua dieta primeiro em /dieta.")

    used, limit = limits.check_daily_ai(day_plan)

    prefs = repository.get_preferences(user) or {}
    country = (profile or {}).get("country") or "BR"
    targets = _targets_for(profile, day_plan)

    # Resposta ao convite da Ceia: resolvida aqui, sem IA.
    todays = repository.list_noo_messages_today(user)
    if todays and todays[-1]["role"] == "assistant" and _CEIA_QUESTION in todays[-1]["text"]:
        decision = _answer_to_ceia(food_matcher.normalize(text))
        if decision is not None:
            return _ceia_turn(decision, text, day_plan, targets, user, used, limit, prefs, country)

    # Só as mensagens mais recentes vão pra IA: o histórico é texto que a
    # própria conta grava, sem teto ele viraria custo sem limite.
    history = [
        {"role": m["role"], "text": m["text"][:2000]}
        for m in repository.list_noo_messages_today(user)[-40:]
    ] + [{"role": "user", "text": text}]

    # Casa os nomes de refeição que o Noo citou com as refeições reais.
    def find_meal(label: str) -> dict | None:
        """Casa pelo nome normalizado. Tolera o Noo devolver o rótulo da
        tabela inteiro ("Café da manhã (07:00)") em vez de só o nome."""
        key = food_matcher.normalize(label)
        for meal in day_plan["meals"]:
            name = food_matcher.normalize(meal["name"])
            if key == name or key.startswith(name) or name.startswith(key):
                return meal
        return None

    # Refeições já travadas de VERDADE (checklist inicial + turnos anteriores
    # de hoje, ver PUT /already-eaten e o merge logo abaixo), a fonte
    # determinística que o motor de rebalanceamento respeita. Diferente do
    # `already_eaten` que a IA devolve a cada turno (só o que ELA entendeu
    # NESTA mensagem): aqui é o conhecimento ACUMULADO, nunca esquecido entre
    # mensagens, nem quando a pessoa reabre o Noo mais tarde no mesmo dia sem
    # repetir o que já tinha dito.
    stored_eaten_ids = set(day_plan.get("noo_already_eaten") or [])
    meals_by_id = {m["id"]: m for m in day_plan["meals"]}
    already_eaten_names = [meals_by_id[mid]["name"] for mid in stored_eaten_ids if mid in meals_by_id]

    try:
        answer = ai.noo_chat(
            history, day_plan["meals"], targets,
            diet_engine.day_macros(day_plan["meals"]), prefs, already_eaten_names,
        )
    except ai.AIError as exc:
        raise HTTPException(
            status_code=502, detail="Não consegui falar com o Noo agora, tente de novo em instantes.",
        ) from exc

    # A mensagem do usuário só é gravada depois da IA responder: se a chamada
    # falhar, ela não consome uma das mensagens do dia.
    repository.insert_noo_message(user, "user", text, audio=audio)

    def new_meal(name: str, time: str) -> dict:
        """Cria uma refeição que ainda não existe no dia (ver regra 8 do
        prompt do Noo: sobremesa/lanche depois da última refeição planejada,
        por exemplo). Anexada em `day_plan["meals"]` na hora, pra apply_changes
        já enxergar como parte do dia, o desfazer sozinho não a remove, mas o
        próximo dia recomeça da dieta original, sem ela."""
        meal = {"id": f"meal-noo-{len(day_plan['meals']) + 1}", "name": name, "time": time, "foods": []}
        day_plan["meals"].append(meal)
        return meal

    text_norm = food_matcher.normalize(text)
    # Todas as mensagens da PESSOA hoje (não só a atual), pra achar um
    # alimento que ela nomeou faseado: "comi leite integral" numa mensagem e
    # "300ml" na resposta seguinte (quantidade pendente, ver regra 12 do
    # prompt) são a MESMA troca. Usado só pro filtro de alergia em
    # `_resolve_added` (`user_named_it`): olhar só a mensagem atual faria o
    # nome do alimento nunca aparecer nela, e o filtro trataria como se o Noo
    # tivesse escolhido por conta própria, bloqueando um alimento que a
    # PRÓPRIA pessoa nomeou só porque ele chegou em duas mensagens. NÃO troca
    # `text_norm` (usado também pro `meal_mentioned` abaixo): esse outro
    # precisa continuar restrito à mensagem atual, senão uma refeição citada
    # há várias mensagens esvaziaria sem aviso nenhum na hora.
    text_norm_history = food_matcher.normalize(
        " ".join(m["text"] for m in history if m["role"] == "user")
    )
    user_texts = [m["text"] for m in history if m["role"] == "user"]
    only_scope = text_norm
    if (len(text_norm.split()) <= 4 or text_norm.startswith(("na verdade", "errei", "era "))) and len(user_texts) > 1:
        only_scope = f"{food_matcher.normalize(user_texts[-2])} {text_norm}"
    changes: list[dict] = []
    unresolved_foods: list[str] = []
    unresolved_meal_names: list[str] = []
    unmatched_skipped: list[tuple[str, list[str]]] = []  # (refeição, nomes que não casaram com nada)
    already_there: list[tuple[str, str]] = []  # (refeição, alimento) sugerido que já estava nela
    blocked_allergen_foods: list[str] = []
    eaten_allergen_foods: list[str] = []  # citados por ela, registrados com aviso
    # Rede de segurança determinística pra regra 12 do prompt: se QUALQUER
    # refeição desta mensagem tem um item de "added" sem quantidade, a
    # mensagem INTEIRA fica pendente, nenhuma refeição é aplicada ainda,
    # mesmo as que vieram completas. Achado testando ao vivo: sem isso, uma
    # mensagem como "não comi o pão do café e vou comer pizza no jantar"
    # (pizza sem quantidade) aplicava o café na hora e só deixava o jantar
    # pendente, quando a pessoa espera responder a pizza ANTES de qualquer
    # coisa mudar (a `reply` da IA já narra dessa forma, ver regra 13).
    # só fica de fora o pedido de sugestão ("quero algo doce"): aí a porção é do
    # Noo. Não dá pra conferir pelo nome, a IA troca "bife" por "patinho".
    if not _SAID_AMOUNT.search(only_scope) and not _ASKS_SUGGESTION.search(only_scope):
        for change in answer["changes"]:
            for a in change["added"]:
                if _DEFAULT_AMOUNT.match(a["quantity"]):
                    a["quantity"] = ""
    has_pending_quantity = any(
        not a["quantity"].strip() for change in answer["changes"] for a in change["added"]
    )
    # Mesma rede de segurança da regra 15 do prompt: um "added" GRANDE o
    # bastante pra ser a refeição inteira em si (ex: pizza, hambúrguer),
    # numa refeição sem nenhum "skipped" (a IA tratou como PURA adição, não
    # troca), é ambíguo por padrão, a pessoa pode ter dito "comi pizza no
    # jantar" querendo dizer que a pizza FOI o jantar, não que comeu a pizza
    # JUNTO com o jantar inteiro planejado (que dobraria a refeição à toa).
    # Só confia na adição pura quando a MENSAGEM já desambiguou sozinha (ver
    # `_disambiguates_addition_vs_replacement`). Estimativa de calorias aqui
    # é só pra decidir se pergunta, não precisa do match fino de variedade
    # que `_resolve_added` faz de verdade (roda de novo lá embaixo).
    ambiguous_addition: dict | None = None  # {"meal_name", "food_names"} da 1ª refeição ambígua encontrada
    if not has_pending_quantity and not _disambiguates_addition_vs_replacement(text_norm):
        for change in answer["changes"]:
            if change.get("restore") or change["skipped"] or not change["added"]:
                continue
            meal = find_meal(change["meal"])
            if meal is None or not meal["foods"]:
                continue
            meal_calories = sum(f["calories"] for f in meal["foods"])
            if meal_calories < _MIN_MEAL_KCAL_TO_ASK:
                continue  # refeição quase vazia (ex: só café preto): não há o que dobrar
            matches = [food_matcher.find_food(f"{a['quantity']} {a['name']}".strip()) for a in change["added"]]
            # Alimento que a busca determinística não reconhece ("estimate",
            # ver food_matcher.find_food) não tem um número de calorias em
            # que confiar pra essa conta: deixa pro caminho normal decidir
            # (ou vira "não conheço esse alimento" mais abaixo, ou a IA de
            # estimativa resolve). Perguntar "substituiu ou foi além?" com
            # base numa caloria chutada seria pior que não perguntar.
            if any(m.source == "estimate" for m in matches):
                continue
            # pelo peso que ela disse, não pela porção padrão do alimento
            added_calories = sum(
                (m.calories or 0.0) * (a["grams"] / m.grams if a.get("grams") and m.grams else 1.0)
                for m, a in zip(matches, change["added"])
            )
            if added_calories / meal_calories > _AMBIGUOUS_ADDITION_RATIO:
                ambiguous_addition = {
                    "meal_name": meal["name"],
                    "food_names": [a["name"] for a in change["added"]],
                }
                break
    # Pediu "outra opção" sem dizer qual: o alimento só sai quando ela escolher
    # (regra 18 do prompt; a IA às vezes tira na hora mesmo assim).
    wants_options = bool(_WANTS_OTHER.search(only_scope)) and not any(c["added"] for c in answer["changes"])
    is_pending = has_pending_quantity or ambiguous_addition is not None or wants_options
    for change in [] if is_pending else answer["changes"]:
        meal = find_meal(change["meal"]) or _dessert_meal(change["meal"], only_scope, day_plan["meals"])
        newly_created_meal = meal is None
        if newly_created_meal:
            # Refeição nova: só vale a pena criar se há algo de fato pra
            # adicionar (a checagem acima já garante que, se houver, tem
            # quantidade certa).
            if not change["added"]:
                continue
            meal = new_meal(change["meal"], change.get("time") or "")
        # Desfazer ou corrigir: parte do que estava na dieta do dia, sem
        # depender da IA lembrar o que havia na refeição.
        original = next(
            (m["foods"] for m in day_plan.get("original_meals") or [] if m["id"] == meal["id"]), None,
        )
        restore = bool(change.get("restore")) and original is not None
        planned_foods = original if restore else meal["foods"]
        skipped_names, not_found = _match_skipped(planned_foods, change["skipped"])
        # A IA repete numa resposta o que já tinha saído ("tira o frango" de
        # novo ao receber a quantidade): não é item desconhecido.
        gone = [f for f in original or [] if f["name"] not in {x["name"] for x in planned_foods}]
        if not_found and gone:
            _, not_found = _match_skipped(gone, not_found)
        if restore and not_found:
            # O que ela quer tirar pode ser justamente o que entrou depois e
            # já some ao voltar pra refeição original.
            _, not_found = _match_skipped(meal["foods"], not_found)
        if not_found and not restore:
            unmatched_skipped.append((meal["name"], not_found))
        # Corrigir a quantidade ("foram só 2 colheres") sem a IA repetir o que
        # saiu: o que a pessoa já tinha trocado nesta refeição continua fora,
        # senão o plano original reaparece por cima do que ela comeu.
        if restore and change["added"] and not skipped_names and any(f.get("declared") for f in meal["foods"]):
            present = {f["name"] for f in meal["foods"]}
            skipped_names = [f["name"] for f in planned_foods if f["name"] not in present]
        # Rede de segurança determinística: uma refeição sendo esvaziada por
        # completo (tudo em skipped, nada em added) só faz sentido se a
        # pessoa mencionou essa refeição na mensagem atual. Já vimos o Noo
        # "ajudar" esvaziando refeições nunca citadas (ex: lanche e jantar
        # zerados numa mensagem que só falava de café e almoço), o motor
        # determinístico reajusta quantidade de refeição não tocada sozinho,
        # não precisa (e não pode) vir vazia da IA sem menção nenhuma.
        empties_meal = skipped_names and len(skipped_names) == len(planned_foods) and not change["added"]
        meal_words = [w for w in food_matcher.normalize(meal["name"]).split() if len(w) > 3]
        meal_mentioned = any(w in text_norm for w in meal_words)
        if empties_meal and not meal_mentioned:
            continue
        # Defesa: um change sem skipped nem added não pede nada de verdade
        # (não deve vir da IA assim, mas não custa não tocar a refeição à toa).
        had_intent = restore or bool(change["skipped"]) or bool(change["added"])
        if not had_intent:
            continue
        before_unresolved = len(unresolved_foods)
        new_foods = _resolve_added(
            change["added"], prefs, country, text_norm_history, unresolved_foods, blocked_allergen_foods,
            eaten_allergen_foods,
        )
        if len(unresolved_foods) > before_unresolved:
            # Mesma lógica atômica da quantidade vazia: um alimento que nem a
            # TACO nem a IA de estimativa reconheceram trava a troca INTEIRA
            # dessa refeição (nem o "skipped" aplica), até a pessoa cadastrar
            # o alimento em Meus Alimentos. Aplicar só a metade "tira X" e
            # avisar que falta cadastrar Y seria a mesma distorção do dia que
            # a regra da quantidade pendente já evita.
            if newly_created_meal:
                day_plan["meals"].remove(meal)
            unresolved_meal_names.append(meal["name"])
            continue
        # Pediu uma sugestão e a IA devolveu um alimento que a refeição já tem:
        # não muda nada, e a resposta não pode fingir que sim.
        if (
            new_foods and not restore and not change["skipped"] and _ASKS_SUGGESTION.search(only_scope)
            and all(nf["name"] in {f["name"] for f in meal["foods"]} for nf in new_foods)
        ):
            already_there.append((meal["name"], new_foods[0]["name"]))
            continue
        # "Apenas café com 120ml de leite" quer dizer 120ml NO TOTAL, mas o
        # motor soma itens de mesmo nome: com o leite de 200ml planejado e a
        # IA devolvendo "leite 120ml" só em `added`, o dia ficava com 320ml.
        # Quando a pessoa diz o que comeu ("comi 1 iogurte", "apenas 120ml"), um
        # alimento planejado que ela cita de novo é SUBSTITUÍDO pelo que ela
        # disse, a não ser que fale em acréscimo ("a mais", "mais um", "também").
        # Vale só pra mensagem atual (ou pra anterior, quando esta é só a
        # resposta curta de quantidade): um "a mais" dito de manhã não pode
        # trocar o que ela acrescentar à noite. Na correção ("foram só 2 a mais") a
        # IA já diz o que sai, em relação à refeição original.
        if not restore and not _EXTRA_WORDS.search(only_scope):
            for new_food in new_foods:
                for planned in planned_foods:
                    if planned["name"] == new_food["name"] and planned["name"] not in skipped_names:
                        skipped_names.append(planned["name"])
        changes.append({
            "meal_id": meal["id"],
            "skipped_names": skipped_names,
            "new_foods": new_foods,
            **({"restore": True, "base_foods": [dict(f) for f in planned_foods]} if restore else {}),
        })

    # O que a IA entendeu NESTA mensagem some no conhecimento acumulado (nunca
    # substitui, só adiciona, ver docstring de `stored_eaten_ids` acima):
    # persiste só quando há algo novo, pra não gravar à toa em todo turno.
    turn_eaten_ids = {m["id"] for m in (find_meal(n) for n in answer["already_eaten"]) if m}
    merged_eaten_ids = stored_eaten_ids | turn_eaten_ids
    if turn_eaten_ids - stored_eaten_ids:
        repository.update_noo_already_eaten(user, day_plan["id"], sorted(merged_eaten_ids))

    result = None
    day_view = None
    if changes:
        still_to_eat = (
            {c["meal_id"] for c in changes} if _STILL_TO_EAT.search(only_scope) else set()
        )
        stand_ins: list[str] = []
        # quem já contou o que comeu não ganha reposição: ela não comeu aquilo
        if _MISSING_FOOD.search(only_scope) and not _ALREADY_ATE.search(only_scope):
            for change in changes:
                meal = next(m for m in day_plan["meals"] if m["id"] == change["meal_id"])
                if change["new_foods"] or change.get("restore") or meal["id"] in merged_eaten_ids:
                    continue
                for food in [f for f in meal["foods"] if f["name"] in change["skipped_names"]]:
                    substitute = day_topup.stand_in(meal, food, user, only_scope)
                    if substitute:
                        change.setdefault("stand_ins", []).append(substitute)
                        stand_ins.append(
                            f"{substitute['name']} no lugar de {food['name']} ({meal['name']})"
                        )
        result = diet_engine.apply_changes(
            day_plan, changes, list(merged_eaten_ids), targets, still_to_eat_ids=still_to_eat,
        )
        # Se o rebalanceamento normal não fechou a meta de calorias sozinho
        # (ex: teto de crescimento por alimento sem mais espaço, ver
        # diet_engine.calorie_tolerance), tenta um ajuste extra antes de
        # montar a tela, mesma rede de segurança das 3 funções manuais.
        result["user_text"] = only_scope
        result["will_eat"] = bool(_WILL_EAT.search(only_scope))
        day_topup.try_day_topup(result, user, day_plan.get("original_meals"))
        # Dia inteiro + o que mudou item a item, pronto pra tela (a pessoa
        # precisa ver o plano completo, não só um extrato das alterações).
        day_view = diet_engine.build_day_view(day_plan["meals"], result["adjusted_meals"])
        repository.update_day_plan_meals(user, day_plan["id"], result["adjusted_meals"])
        repository.insert_substitution_log(user, day_plan["id"], day_plan["plan_date"], {
            "action": "noo_chat",
            "description": text[:500],
            "meal_id": None,
            "matched_food": None,
            "match_confidence": None,
            "delta_calories": result.get("delta_calories"),
            "remaining_calories": result.get("remaining_calories"),
            "remaining_protein_g": result.get("remaining_protein_g"),
        })

    # Alimento que nem a TACO/extra nem a IA de estimativa nutricional
    # reconheceram: não dá pra aplicar (chutar macros seria pior que não
    # registrar), e a troca INTEIRA daquela refeição ficou pendente (ver
    # lógica atômica acima, mesma coisa da quantidade vazia). A reply da IA
    # já foi gerada assumindo que aplicaria tudo, então o aviso deixa
    # explícito que essa parte específica NÃO aconteceu ainda, pra não soar
    # como um lembrete secundário enquanto o resto já mudou.
    reply = answer["reply"] if result is None else _without_later_promises(answer["reply"])
    # Dia intacto e a IA narrando como se tivesse mexido: a tela contradiria o
    # texto. (Com quantidade pendente o aviso próprio logo abaixo já cuida.)
    if result is None and not has_pending_quantity and _CLAIMS_DONE.search(food_matcher.normalize(reply)):
        reply = _unapplied_reply(reply)
    if already_there and not changes:
        meal_name, food_name = already_there[0]
        reply = (
            f"{food_name} já está no seu {meal_name.lower()}, então não mudei nada. "
            f"Me diz outro alimento que você prefere (uma fruta, algo doce da sua despensa) que eu ajusto."
        )
    # Com quantidade pendente NADA é aplicado, mas a IA às vezes responde
    # "retirei o pão... quanto de hambúrguer?". A tela contradiria o texto.
    if has_pending_quantity and _CLAIMS_DONE.search(food_matcher.normalize(reply)):
        pending = ", ".join(dict.fromkeys(
            a["name"] for change in answer["changes"] for a in change["added"] if not a["quantity"].strip()
        ))
        verb = "vai comer" if _STILL_TO_EAT.search(only_scope) else "comeu"
        reply = f"Antes de mexer no seu dia, me diga: quanto você {verb} de {pending}? Ainda não alterei nada."
    if ambiguous_addition:
        # A `reply` da IA foi gerada sem saber do valor calórico real (ela não
        # recebe números de macro no prompt, só nomes/quantidades), então
        # provavelmente já narra a adição como se fosse só "a mais". Substitui
        # inteira em vez de só anexar: nada foi aplicado (`is_pending` acima
        # travou o turno inteiro), manter o texto antigo junto confundiria
        # sobre o que já mudou.
        names = ", ".join(ambiguous_addition["food_names"])
        reply = (
            f"Antes de mexer no seu dia: {names} entra no lugar do que estava planejado em "
            f"{ambiguous_addition['meal_name']}, ou você vai comer os dois (o que já estava no plano MAIS isso)? Me diga que eu "
            f"ajusto certinho."
        )
    elif unresolved_foods:
        food_names = ", ".join(dict.fromkeys(unresolved_foods))  # sem duplicata, mantém ordem
        meal_names = ", ".join(dict.fromkeys(unresolved_meal_names))
        foods_plural = len(set(unresolved_foods)) > 1
        meals_plural = len(set(unresolved_meal_names)) > 1
        # Se nada entrou, o texto da IA ("registrei o...") é falso por inteiro.
        if not changes:
            reply = ""
        reply += (
            f"\n\nAinda não mudei {'as refeições' if meals_plural else 'a refeição'} de {meal_names} "
            f"porque não conheço {'esses alimentos' if foods_plural else 'esse alimento'} ({food_names}). "
            f"Cadastra {'eles' if foods_plural else 'ele'} em Meus Alimentos que aí sim eu aplico certinho."
        )

    # A `reply` da IA narra "tirei o pão e o ovo" sem saber se o nome que ela
    # usou casou com algum alimento do plano. Quando um nome de `skipped` não
    # casou com nada, o item continua no dia, e dizer isso evita a tela
    # contradizer o texto (achado: o Noo avisou que removeu itens do café que
    # continuaram na lista).
    if unmatched_skipped and not ambiguous_addition:
        parts = [f"{', '.join(names)} ({meal_name})" for meal_name, names in unmatched_skipped]
        reply += (
            f"\n\nAtenção: não encontrei {'; '.join(parts)} no seu plano, então não mexi "
            f"{'nesses itens' if sum(len(n) for _, n in unmatched_skipped) > 1 else 'nesse item'}. "
            f"Me diga o nome como aparece na dieta que eu removo."
        )

    # Mesmo raciocínio do aviso acima: a `reply` foi gerada pela IA achando
    # que ia incluir CADA ingrediente que ela mesma escolheu pra decompor um
    # prato (ex: "vou considerar frango, farinha, ovo e óleo" pra uma torta),
    # sem saber ainda que um deles bate com alergia cadastrada. Sem esse
    # aviso, a pessoa lia que a farinha entrou no cálculo quando na verdade
    # foi barrada, informação errada bem mais sensível que "não conheço esse
    # alimento" (aqui é sobre a segurança dela).
    if blocked_allergen_foods:
        names = ", ".join(dict.fromkeys(blocked_allergen_foods))
        plural = len(set(blocked_allergen_foods)) > 1
        reply += (
            f"\n\nUma coisa: não incluí {'esses itens' if plural else 'esse item'} ({names}) no ajuste "
            f"porque {'batem' if plural else 'bate'} com uma alergia, intolerância ou aversão sua cadastrada."
        )

    if eaten_allergen_foods and result is not None:
        names = ", ".join(dict.fromkeys(eaten_allergen_foods))
        reply += (
            f"\n\nAtenção: {names} está na sua lista de alergias e intolerâncias. "
            f"Registrei porque você informou."
        )

    # A `reply` da IA sai ANTES do motor rodar, então costuma prometer "mantive
    # suas metas" mesmo quando, depois do rebalanceamento e do ajuste extra, o
    # dia ainda fechou fora (ex: almoço inteiro pulado, sem refeição suficiente
    # pra compensar). Quando sobra lacuna de verdade, diz o número real em vez
    # de deixar a promessa da IA como a última palavra.
    if result is not None and not ambiguous_addition:
        # Último recurso do ajuste de macros (diet_engine.tighten_macros): com
        # todas as porções já no piso, tirou um alimento inteiro pra fechar a
        # meta. A `reply` da IA não sabe disso, então conta aqui.
        removed = (result or {}).get("removed_for_macros") or []
        traded = [r for r in removed if r.get("replaced_by")]
        removed = [r for r in removed if not r.get("replaced_by")]
        if traded:
            items = "; ".join(f"{r['food']} por {r['replaced_by']} ({r['meal']})" for r in traded)
            reply += f"\n\nPra manter suas metas, também troquei: {items}. Se preferir outro ajuste, me diga."
        # O que o motor acrescentou sozinho também aparece na resposta (o que
        # entrou numa troca já foi contado acima).
        swapped_in = {(r["meal"], r["replaced_by"]) for r in traded}
        present = {(m["name"], f["name"]) for m in result["adjusted_meals"] for f in m["foods"]}
        added = list(dict.fromkeys(
            f"{name} ({t['meal_name']})"
            for t in result.get("topup_applied") or [] for name in t["additions"]
            if (t["meal_name"], name) not in swapped_in and (t["meal_name"], name) in present
        ))
        if added:
            reply += f"\n\nPra fechar o dia, acrescentei: {'; '.join(added)}."
        outside = [x for x in day_topup.outside_pantry_foods(result) if x in added]
        outside += [f"{r['replaced_by']} ({r['meal']})" for r in traded if _outside_swap(result, r)]
        if outside:
            reply += (
                f"\n\nFora da sua despensa: {'; '.join(dict.fromkeys(outside))}. Entrou só para fechar as metas "
                f"do dia. Se você não tiver ou não quiser, me diga que eu ajusto de outro jeito."
            )
        if removed:
            items = "; ".join(f"{r['food']} ({r['meal']})" for r in removed)
            reply += (
                f"\n\nPra fechar calorias, proteína e gordura dentro da meta, também tirei: {items}. "
                f"Se preferir outro ajuste, me diga."
            )
        if result.get("extra_egg"):
            reply += f"\n\nPra fechar o dia, coloquei mais 1 ovo ({result['extra_egg']})."
        if stand_ins:
            reply += f"\n\nPra repor, coloquei: {'; '.join(stand_ins)}."
        reshaped = []
        for change in changes:
            if not change.get("restore") or change["skipped_names"] or change["new_foods"]:
                continue
            planned = {f["name"]: f.get("grams") for f in change["base_foods"]}
            for meal in result["adjusted_meals"]:
                if meal["id"] == change["meal_id"] and {f["name"]: f.get("grams") for f in meal["foods"]} != planned:
                    reshaped.append(meal["name"])
        if reshaped:
            reply += (
                f"\n\n{', '.join(reshaped)}: voltei os alimentos planejados, com porções ajustadas "
                f"pra compensar o resto do seu dia."
            )
        gap_note = _day_gap_note(result)
        if gap_note:
            reply += f"\n\n{gap_note}"
        if (result.get("remaining_calories") or 0) >= day_topup.CEIA_MIN_MISSING_KCAL and not any(
            "ceia" in food_matcher.normalize(m["name"]) for m in result["adjusted_meals"]
        ):
            reply += f"\n\n{_CEIA_QUESTION}"

    reply = reply.strip()

    # O snapshot do dia é guardado junto da resposta pra conversa reabrir
    # mostrando exatamente o que a pessoa viu quando o ajuste foi feito.
    repository.insert_noo_message(user, "assistant", reply, day_view)
    new_used = used + 1
    repository.record_ai_use(user, day_plan["id"], new_used)
    return {
        "reply": reply,
        "day": day_view,
        "targets": (result or {}).get("targets"),
        "remaining": max(limit - new_used, 0),
        "limit": limit,
    }


@router.delete("")
def reset_noo(user: CurrentUser = CurrentUserDep):
    """
    "Reiniciar Noo": limpa a conversa do dia E desfaz todos os ajustes feitos
    hoje, voltando a dieta pra porção original (ver repository.reset_day_plan).
    Pode ser feito quantas vezes a pessoa quiser, mas só rende +1 mensagem no
    limite diário até um teto por plano (NÃO devolve as mensagens já gastas,
    ver repository.record_ai_use, senão reiniciar viraria um jeito de furar o
    limite).
    """
    repository.delete_noo_messages_today(user)
    day_plan = repository.get_or_create_day_plan(user)
    reset_count = 0
    used = 0
    if day_plan is not None:
        original = day_plan.get("original_meals") or day_plan["meals"]
        reset_count = (day_plan.get("noo_reset_count") or 0) + 1
        repository.reset_day_plan(user, day_plan["id"], original, reset_count)
        used = day_plan.get("noo_messages_used") or 0
    limit = limits.daily_ai_limit(reset_count)
    return {"ok": True, "remaining": max(limit - used, 0), "limit": limit}
