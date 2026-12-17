"""
Casa uma descrição em texto livre (ex: "comi um hambúrguer") com um alimento
e devolve as macros estimadas.

A TACO é uma tabela de alimentos in natura/preparações caseiras, não cobre
itens de rede de fast-food/industrializados. Por isso mantemos uma tabela de
itens comuns fora do plano (`_COMMON_FOODS`, valores por porção típica) que é
consultada antes da TACO. Quando nada bate, caímos para uma estimativa
genérica ancorada na refeição original, para nunca travar o fluxo.
"""
import re
import unicodedata
from functools import lru_cache
from dataclasses import dataclass
from typing import Callable

from backend.app.data.taco import TacoFood, load_taco_foods
from backend.app.services.nutrition import scale_food
from backend.app.services.portion import parse_portion
from backend.app.services.portion import _WORD_QTY  # reuso das quantidades por extenso

# nome (normalizado) -> (kcal, protein_g, carbs_g, fat_g, gramas_da_porcao) por
# PORÇÃO típica (não por 100g), "gramas_da_porcao" é o peso de referência
# dessa porção (comentado antes item a item), usado pra escalar quando a
# pessoa informa um peso explícito (ex: "25g de chocolate" escala a partir
# da barra de 50g, em vez de tratar o "25" como "quantas porções", ver
# find_food). Itens de fast-food/lanche/industrializados que a TACO não cobre bem.
_COMMON_FOODS: dict[str, tuple[float, float, float, float, float]] = {
    # lanches / fast-food
    "cheeseburger": (520, 26, 36, 28, 150),
    "x tudo": (700, 35, 45, 42, 350),
    "x salada": (480, 24, 35, 26, 220),
    "x burguer": (450, 22, 35, 24, 180),
    "hamburguer": (450, 22, 35, 24, 150),
    "cachorro quente": (300, 11, 32, 14, 150),
    "hot dog": (300, 11, 32, 14, 150),
    "hotdog": (300, 11, 32, 14, 150),
    "misto quente": (300, 14, 28, 15, 120),
    "sanduiche natural": (250, 12, 30, 8, 150),
    "pizza": (280, 12, 33, 11, 100),           # por fatia
    "batata frita": (330, 4, 42, 16, 150),     # porção média
    "nuggets": (280, 14, 18, 17, 100),         # ~6 unidades
    "lasanha": (400, 20, 35, 20, 350),         # porção
    "macarronada": (400, 12, 60, 12, 350),
    "macarrao": (400, 12, 60, 12, 350),
    "feijoada": (500, 28, 30, 28, 400),
    "strogonoff": (400, 25, 18, 25, 300),
    "tapioca": (200, 4, 40, 3, 150),
    "crepe": (350, 12, 30, 18, 150),
    "temaki": (350, 15, 45, 12, 180),
    "sushi": (45, 2, 7, 1, 30),                # por peça
    # salgados
    "pao de queijo": (110, 3, 10, 6, 40),      # unidade
    "coxinha": (250, 9, 22, 14, 90),
    "quibe": (200, 9, 12, 12, 70),
    "esfiha": (180, 8, 20, 7, 60),
    "esfirra": (180, 8, 20, 7, 60),
    "pastel": (280, 7, 25, 17, 90),
    "empada": (280, 6, 24, 17, 80),
    "pao frances": (150, 5, 30, 1, 50),
    "cacetinho": (150, 5, 30, 1, 50),  # apelido bem comum de "pão francês"
    # doces / sobremesas
    "sorvete": (220, 4, 28, 10, 120),          # 2 bolas
    "milkshake": (450, 9, 68, 15, 300),
    "chocolate": (260, 3, 28, 15, 50),         # barra ~50g
    "brigadeiro": (90, 1, 12, 4, 20),
    "bolo": (300, 4, 45, 12, 80),              # fatia
    "torta": (300, 8, 30, 17, 100),            # fatia
    "brownie": (240, 3, 30, 12, 60),
    "donut": (250, 4, 30, 13, 60),
    "waffle": (300, 6, 40, 13, 80),
    "panqueca": (250, 8, 30, 11, 100),
    "biscoito recheado": (150, 2, 22, 6, 30),
    # bebidas / snacks
    "refrigerante": (140, 0, 36, 0, 350),      # lata 350ml
    "suco": (120, 0, 30, 0, 200),              # copo
    "cerveja": (150, 1, 12, 0, 350),           # lata 350ml
    "salgadinho": (150, 2, 16, 9, 50),
    "pipoca": (120, 2, 15, 6, 30),
}

# Preparações preferidas / evitadas ao desempatar resultados da TACO quando a
# consulta NÃO especifica o preparo (ex: "frango" deve preferir cozido a frito).
_PREP_PREFERRED = {
    "cozido", "cozida", "grelhado", "grelhada", "assado", "assada",
    "cru", "crua", "natural", "refogado", "refogada",
}
_PREP_DISFAVORED = {
    "frito", "frita", "fritas", "conserva", "salgada", "salgado",
    "torrada", "torrado", "defumado", "defumada", "milanesa",
}
# A TACO (e agora a Tucunduva) não é consistente na concordância de gênero do
# particípio ("Alcatra, grelhado" vs "Linguiça, grelhada", cada fonte/prato
# concorda como achou melhor). Sem isso, "alcatra grelhada" não bate como
# match exato/parcial contra um candidato "grelhado" (ou vice-versa), e pior:
# o desempate de preparo (_rank_key) neutraliza a preferência quando a query
# especifica um preparo, contando com o match de token pra já ter escolhido
# certo, o que falha silenciosamente pra esse par. "Torrada" fica de fora
# (também é substantivo, "uma torrada" o alimento, canonizar sem contexto
# quebraria essa busca).
_PREP_GENDER_CANON = {
    "grelhada": "grelhado", "assada": "assado", "cozida": "cozido",
    "crua": "cru", "refogada": "refogado", "frita": "frito", "fritas": "frito",
    "salgada": "salgado", "defumada": "defumado",
    # "Empanado" vira "milanesa" (não "frito"): "milanesa" já é o termo LITERAL
    # que a TACO usa no nome/display desses pratos ("Frango à milanesa"), então
    # canonizar pra ele faz a busca casar meme sem perder a distinção de que é
    # um prato EMPANADO (com farinha de trigo), não só frito sem farinha.
    # Canonizar pra "frito" (tentativa anterior) colava "peixe empanado" em
    # "Peixe frito" (Pescada sem empanar, TACO id 308) em vez de "Peixe à
    # milanesa" (Cação empanado de verdade, id 281), porque os dois ganhavam
    # "frito" no nome e o desempate por nome-mais-curto favorecia o errado,
    # escondendo o próprio glúten do empanado atrás de um peixe sem farinha.
    "empanado": "milanesa", "empanada": "milanesa",
    "empanados": "milanesa", "empanadas": "milanesa",
}


def _canon_prep(token: str) -> str:
    return _PREP_GENDER_CANON.get(token, token)
# Categorias da TACO que quase nunca são comidas cruas (ver _rank_key).
_EATEN_COOKED = ("Carnes", "Pescados", "Leguminosas", "Cereais", "Ovos")
# Miúdos/vísceras: raramente o que a pessoa quer dizer com o nome genérico do
# animal (ex: "frango" != "coração de frango"). Só penaliza se a query não citar.
_OFFAL = {
    "coracao", "figado", "moela", "miolo", "miolos", "lingua",
    "rim", "rins", "bucho", "sangue", "tripa", "dobradinha",
}
# Sabores de chá da TACO, só desempatam a favor da variedade específica se a
# pessoa pedir de verdade (ver _is_excluded).
_TEA_FLAVORS = {"mate", "preto", "doce"}
# Variedades/qualificadores menos comuns, só fazem sentido se a pessoa pediu
# explicitamente (ex: "arroz" sozinho deve preferir tipo 1, não integral;
# "feijão" sozinho deve preferir carioca/preto, não broto/jalo/rajado).
_VARIETY_DISFAVORED = {
    "integral", "integrais", "broto", "jalo", "rajado", "roxo", "fradinho", "guandu",
    "condensado", "fermentado", "cabra", "coco", "achocolatado", "po",
    # partes de frango, sem especificar, o padrão em dieta é peito
    "coxa", "sobrecoxa", "asa",
    # "ovo" sozinho é sempre de galinha, não de codorna, e é sempre o ovo
    # inteiro, não a clara ou a gema isoladas (isso não varia por país, por
    # isso não fica pro desempate via IA).
    "codorna", "clara", "gema",
    # "mistura para X" é o produto cru/em pó pra preparar, quem fala "bolo"
    # quer dizer o bolo pronto, não a mistura em pó pra fazer um.
    "mistura",
}



@dataclass
class MatchResult:
    name: str
    calories: float
    protein_g: float
    carbs_g: float
    fat_g: float
    grams: float | None
    source: str  # "common" | "taco" | "estimate"
    confidence: str  # "alta" | "media" | "baixa"
    taco_id: int | None = None  # preenchido quando source == "taco"


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9 ]", " ", text)


def _singular(token: str) -> str:
    """Singularização leve PT: 'ovos'->'ovo', 'fatias'->'fatia', 'pães'->'pão' (aprox)."""
    if len(token) > 4 and token.endswith("oes"):  # ex: feijoes -> feijao
        return token[:-3] + "ao"
    if len(token) > 3 and token.endswith("aes"):  # ex: paes -> pao
        return token[:-3] + "ao"
    if len(token) > 4 and token.endswith(("res", "zes")):  # ex: hamburgueres -> hamburguer
        return token[:-2]
    if len(token) > 4 and token.endswith("eis"):  # ex: pasteis -> pastel
        return token[:-3] + "el"
    if len(token) > 4 and token.endswith("ais"):  # ex: animais -> animal
        return token[:-3] + "al"
    if len(token) > 4 and token.endswith("ns"):  # ex: jovens -> jovem
        return token[:-2] + "m"
    if len(token) > 3 and token.endswith("s"):
        return token[:-1]
    return token


# Temperos puros (sem uso relevante como alimento por si só), se aparecerem
# JUNTO de outra palavra na busca (ex: "peito de frango com açafrão"), são
# ignorados pra não desviar o casamento pra um prato pronto que leve o mesmo
# tempero (ex: "Frango, com açafrão"). Isolados (busca só "açafrão"), continuam
# valendo normalmente.
_SEASONING_WORDS = {"acafrao", "oregano", "cominho", "canela", "louro", "colorau", "curcuma"}

# Conectores sem valor de busca, "com" em particular é perigoso: se sobrar
# sozinho na query (ex: depois de remover um tempero de "... com açafrão"),
# ele bate por acaso com qualificadores de outros alimentos (ex: "com pele").
# NÃO inclui "sem": esse carrega negação relevante (distingue "sem pele").
_STOPWORDS = {"com", "para", "por", "uma", "um", "dos", "das"}

# "Colher de sopa"/"colher de chá" são MEDIDA (colher grande/pequena), não o
# alimento "sopa"/"chá" de verdade. Sem tirar a frase inteira, "sopa"/"chá"
# sobravam como token e competiam de igual pra igual com o nome real do
# alimento buscado: "1 colher de sopa de ketchup" casava com "Sopa de
# cebola" em vez de "Catchup (Ketchup)", porque "sopa" bate em várias
# entradas da TACO e "ketchup" é uma palavra só, sem margem pra perder o
# empate. Não filtra "sopa"/"chá" fora dessa frase (ex: busca só "sopa"
# continua achando sopa de verdade). "colher" sozinho (sem "de sopa/chá",
# ex: "1 colher de manteiga") nunca é o nome de um alimento, também sai.
_MEASURE_PHRASE_RE = re.compile(r"\bcolher(es)?\s+de\s+(sopa|cha)\b")
_MEASURE_WORDS = {"colher", "colheres"}


def tokens(text: str) -> set[str]:
    normalized = _MEASURE_PHRASE_RE.sub(" ", normalize(text))
    toks = {_canon_prep(_singular(t)) for t in normalized.split() if len(t) > 2}
    toks -= _STOPWORDS
    toks -= _MEASURE_WORDS
    if len(toks) > 1:
        without_seasoning = toks - _SEASONING_WORDS
        if without_seasoning:
            return without_seasoning
    return toks


_MIN_PARTIAL_LEN = 4  # abaixo disso, "cha" vira substring de "charque" à toa


def score_match(query_tokens: set[str], candidate_norm: str) -> int:
    """Pontuação simples (usada também pelo diet_engine): contagem de tokens que batem."""
    candidate_tokens = {_canon_prep(t) for t in candidate_norm.split()}
    return sum(
        1 for t in query_tokens
        if t in candidate_tokens or (len(t) >= _MIN_PARTIAL_LEN and any(t in c for c in candidate_tokens))
    )


def _rank_key(query_tokens: set[str], food: TacoFood, preferred: set[int] = frozenset()) -> tuple:
    """
    Chave de ordenação (maior = melhor via negação nos desempates).
    - preferência do usuário: se o alimento está na despensa/gosta do perfil,
      vence qualquer desempate de variedade (ex: query genérica "banana" com
      "Banana, nanica" na despensa do usuário prefere nanica a figo/prata);
    - match: tokens exatos valem o dobro de tokens por substring, considera
      tanto o nome original da TACO quanto o nome de exibição curado (um
      apelido comum, tipo "Castanha do pará", pode não bater com o nome
      científico original "Castanha-do-Brasil");
    - preparo: preferido > neutro > evitado (só quando a query não cita preparo);
    - variedade: penaliza qualificador que a pessoa não pediu (ex: "integral",
      "com pele", variedades incomuns de feijão), evita defaults arbitrários;
    - especificidade: nomes mais curtos (menos palavras) ganham;
    - estável por id.
    """
    preferred_match = 1 if food.id in preferred else 0
    name_words = normalize(food.name).split()
    display_words = normalize(food.display_name).split()
    cand_tokens = {_canon_prep(w) for w in name_words} | {_canon_prep(w) for w in display_words}
    exact = sum(1 for t in query_tokens if t in cand_tokens)
    partial = sum(
        1 for t in query_tokens
        if t not in cand_tokens and len(t) >= _MIN_PARTIAL_LEN and any(t in c for c in cand_tokens)
    )
    match_score = exact * 2 + partial

    # Um candidato cujo nome de exibição é EXATAMENTE a query (nem mais, nem
    # menos palavras) é o que a pessoa quis dizer de verdade, bate acima de
    # um nome composto mais longo que só contém as mesmas palavras "no meio"
    # (ex: "fruta" deve preferir um item chamado só "Fruta" a "Fruta-pão").
    # TAMBÉM: se o nome é uma palavra só E essa palavra está na query (mesmo que
    # a query tenha mais palavras depois, como "2 frutas médias"), ganha, porque
    # a pessoa falou claramente o alimento, e a query tem só contexto extra.
    # Ignora conectores curtos ("de") na comparação, sem isso, "pão de forma"
    # nunca batia exato contra o display "Pão de forma" (a query não tem "de",
    # que é filtrado por ser palavra curta) e caía num empate de desempate por
    # id com qualquer outro "pão ... forma" que também citasse "forma".
    display_tokens_full = {w for w in display_words if len(w) > 2}
    exact_full_match = 0
    if display_tokens_full == query_tokens:
        exact_full_match = 1
    elif len(display_tokens_full) == 1 and next(iter(display_tokens_full)) in query_tokens:
        exact_full_match = 1

    # O ingrediente principal da TACO é a primeira palavra do nome ORIGINAL
    # (convenção da tabela, ex: "Frango, peito..."). Se ela está na query, é
    # forte sinal de que é o alimento em si, não um derivado que só cita o
    # ingrediente ("Linguiça, frango...").
    head_match = 1 if name_words and name_words[0] in query_tokens else 0

    query_specifies_prep = bool(query_tokens & (_PREP_PREFERRED | _PREP_DISFAVORED))
    # "Ovo" sozinho nunca quer dizer cru, é sempre cozido/mexido na dieta.
    # "cru" está em _PREP_PREFERRED pensando em vegetais/saladas; sem essa
    # exceção, "Ovo, de galinha, inteiro, cru" venceria "...cozido" por padrão.
    is_raw_egg_default = name_words[:1] == ["ovo"] and "cru" in cand_tokens
    # "Cru" é bom padrão pra salada e fruta, não pra carne, peixe e grão: quem
    # diz "alcatra" ou "grão de bico" comeu isso pronto.
    # Aveia é o grão que se come cru.
    is_raw_cooked_food = (
        "cru" in cand_tokens and food.category.startswith(_EATEN_COOKED) and name_words[:1] != ["aveia"]
    )
    if query_specifies_prep:
        prep_rank = 0
    elif is_raw_egg_default or is_raw_cooked_food:  # ver raw_penalty abaixo
        prep_rank = 2
    elif cand_tokens & _PREP_DISFAVORED:
        prep_rank = 2
    elif cand_tokens & _PREP_PREFERRED:
        prep_rank = 0
    else:
        prep_rank = 1

    # Miúdos são fortemente despreferidos como default do nome genérico do animal.
    # "Miolo de alcatra" é o corte nobre, não miolo (víscera).
    offal = cand_tokens & _OFFAL
    if "alcatra" in cand_tokens:
        offal -= {"miolo"}
    offal_penalty = 1 if offal and not (query_tokens & _OFFAL) else 0

    variety_penalty = 0
    disfavored_hit = cand_tokens & _VARIETY_DISFAVORED
    # "Integral" é o padrão do LEITE no Brasil (leite integral = leite comum),
    # ao contrário de arroz/pão, onde integral é a variedade especial, não
    # penaliza esse caso específico.
    is_default_whole_milk = name_words[:1] == ["leite"] and disfavored_hit == {"integral"}
    if disfavored_hit and not (query_tokens & _VARIETY_DISFAVORED) and not is_default_whole_milk:
        variety_penalty = 1
    bigrams = set(zip(name_words, name_words[1:])) | set(zip(display_words, display_words[1:]))
    if ("com", "pele") in bigrams and "pele" not in query_tokens:
        variety_penalty = 1
    # "Frango" sem especificar a peça deve preferir peito (mais comum em
    # dieta), sem isso, "frango inteiro" venceria só por não estar na lista
    # de partes desfavorecidas (coxa/asa/sobrecoxa já são, mas "inteiro" não
    # pode ser desfavorecido de forma genérica: ovo usa "inteiro" como padrão
    # correto). Penaliza só quando o alimento é frango e nenhuma parte foi
    # pedida.
    if (
        name_words[:1] == ["frango"]
        and "inteiro" in cand_tokens
        and not (query_tokens & {"inteiro", "peito", "coxa", "sobrecoxa", "asa"})
    ):
        variety_penalty = 1
    # "Pão" sozinho não pode ser "pão de queijo", é um produto bem diferente
    # (feito de polvilho, sem glúten) que só ganhava aqui porque "assado" bate
    # em _PREP_PREFERRED (irrelevante pra pão: toda descrição de pão da TACO
    # "é assada", isso não é uma escolha de preparo real como em carnes).
    if name_words[:1] == ["pao"] and "queijo" in cand_tokens and "queijo" not in query_tokens:
        variety_penalty = 1

    # Ordena por: match desc, preferência do usuário, nome-igual-à-query,
    # ingrediente-principal, sem-miúdo, sem-variedade-não-pedida, preparo asc,
    # nº de palavras (nome original) asc, id asc.
    # Cru vale menos que o mesmo alimento pronto mesmo quando só o cru começa
    # pelo nome pedido ("Picanha ... (crua)" x "Carne, bovina, picanha, grelhada").
    raw_penalty = 1 if is_raw_cooked_food and not query_specifies_prep else 0

    return (
        match_score, preferred_match, -raw_penalty, exact_full_match, head_match,
        -offal_penalty, -variety_penalty, -prep_rank, -len(name_words), -food.id,
    )


# Alimentos em que a primeira palavra É o alimento e o resto só qualifica:
# "óleo de coco" não é coco, "iogurte de soja" não é soja.
_KIND_WORDS = {"iogurte", "oleo", "biscoito", "manteiga", "queijo", "leite", "farinha", "whey", "sopa"}
# Em laticínio, "de soja"/"vegano" muda o produto: sem a versão certa na base,
# melhor estimar do que registrar o de vaca.
_PLANT_WORDS = {"coco", "soja", "amendoa", "aveia", "castanha", "arroz", "vegetal", "vegano", "vegana"}
_DAIRY_KINDS = {"iogurte", "leite", "queijo", "manteiga", "whey", "oleo"}


def _is_other_kind(food: TacoFood, query: str) -> bool:
    phrase = _MEASURE_PHRASE_RE.sub(" ", normalize(query))  # "colher de sopa" não é sopa
    words = [_singular(w) for w in phrase.split() if len(w) > 2 and not w[0].isdigit()]
    words = [w for w in words if w not in _MEASURE_TOKENS and w not in _MEASURE_WORDS]
    if not words or words[0] not in _KIND_WORDS:
        return False
    kind = words[0]
    candidate = {_singular(w) for w in normalize(f"{food.name} {food.display_name}").split()}
    if kind not in candidate:
        return True
    if kind in _DAIRY_KINDS:
        plant = _PLANT_WORDS & set(words[1:])
        if plant & {"vegetal", "vegano", "vegana"}:
            return not (candidate & _PLANT_WORDS)
        return bool(plant) and not (plant & candidate)
    return False


def _is_excluded(food: TacoFood, query_tokens: set[str]) -> bool:
    """
    Exclusão total (não só desempate) pra candidatos que só batem por palavras
    genéricas coincidentes, mas nunca são o que a query realmente quer dizer.
    "Cereais, mistura para vitamina, trigo, cevada e aveia" é um produto
    industrializado específico: "vitamina de frutas"/"vitamina com aveia" (a
    bebida caseira de fruta batida com leite) bate 2 palavras nele (vitamina +
    aveia) e venceria no match_score mesmo com desempate contra, só um filtro
    duro resolve. Só entra na disputa se a query citar de verdade trigo/cevada.
    """
    name_tokens = set(normalize(food.name).split())
    if {"trigo", "cevada"} <= name_tokens and not ({"trigo", "cevada"} & query_tokens):
        return True
    # "Bife à cavalo" é um prato específico (bife + ovo frito), é o ÚNICO
    # item da TACO com a palavra "bife" no nome, então sem essa exclusão ele
    # vencia SEMPRE que a pessoa dizia só "bife" (sem pedir "cavalo" de
    # verdade). Só entra na disputa se a query citar "cavalo" explicitamente;
    # caso contrário "bife" cai no sinônimo genérico de carne bovina (ver
    # search_taco), que escolhe o corte mais comum ou um favorito do usuário.
    if {"bife", "cavalo"} <= name_tokens and "cavalo" not in query_tokens:
        return True
    # A TACO só tem chá com sabor específico (mate/preto/erva-doce), nenhuma
    # tem esse sabor, então "chá" sozinho SEMPRE batia num deles à toa (o
    # primeiro por id). Sem o sabor pedido, nenhuma variedade específica entra
    # na disputa; "chá" sozinho cai no fallback sintético de 0 kcal (ver
    # find_food) em vez de uma variedade arbitrária.
    if "cha" in name_tokens and (name_tokens & _TEA_FLAVORS) and not (query_tokens & _TEA_FLAVORS):
        return True
    # "Vitamina de banana" é a bebida, não a fruta: sem uma "vitamina" de
    # verdade na base, cai na estimativa em vez de registrar uma banana.
    if "vitamina" in query_tokens and "vitamina" not in name_tokens:
        return True
    return False


# Itens da base que são INGREDIENTE DE PREPARO, não alimento de refeição:
# ninguém come um tablete de fermento ou uma colher de amido puro. Eles só
# aparecem numa sugestão automática por acidente de matching, quando a IA
# propõe algo que a base não tem e a busca cai no parente mais próximo (ex:
# "levedura nutricional", substituto vegano comum de queijo, casa com
# "Fermento, biológico, LEVEDURA, tablete"; "caldo de legumes" casa com
# "Caldo de carne em tablete"). Bloqueado só em sugestão AUTOMÁTICA da IA; a
# busca manual do usuário continua achando normalmente, ele sabe o que quer.
_INGREDIENT_ONLY_TACO_IDS = frozenset({
    42,   # Amido de milho (cru)
    324,  # Caldo de carne em tablete
    325,  # Caldo de galinha em tablete
    513,  # Fermento em pó
    514,  # Fermento biológico tablete
    515,  # Gelatina em pó
    517,  # Sal grosso
})


def is_ingredient_only(taco_id: int | None) -> bool:
    """True se o alimento é ingrediente de preparo (ver
    _INGREDIENT_ONLY_TACO_IDS), que nunca deve entrar numa dieta montada
    automaticamente pela IA."""
    return taco_id is not None and taco_id in _INGREDIENT_ONLY_TACO_IDS


def preferred_taco_ids(names: list[str] | None) -> set[int]:
    """
    Resolve uma lista de nomes de preferência (gosto/despensa do perfil,
    escolhidos via busca na TACO, ver /nootr/foods/search) pros taco_ids
    correspondentes. Nomes que não batem em nada são ignorados silenciosamente
    (não travam o resto do matching).
    """
    if not names:
        return set()
    ids = set()
    for name in names:
        match = search_taco(name, limit=1)
        if match:
            ids.add(match[0].id)
    return ids


def disliked_taco_ids(prefs: dict | None) -> set[int]:
    """taco_ids dos alimentos de "Aversão / Não gosto" (escolhidos pela busca da
    TACO no Perfil). Comparar por id, e não por nome, é o que faz um "Banana,
    prata" cadastrado bloquear a "Banana prata" do plano, que tem outro nome de
    exibição. Alimentos que a pessoa citou de próprio punho passam por cima
    disso (ver noo._resolve_added), é a mesma regra da alergia."""
    return preferred_taco_ids((prefs or {}).get("dislikes") or [])


# Nome genérico -> alimento que a pessoa quer dizer com ele. Sem isto o ranking
# por palavras escolhia, por desempate arbitrário, algo bem diferente: "coca" ->
# Coca-Cola Light, "batata" -> batata baroa, "milho" -> amido de milho cru
# (541 kcal), "leite" -> desnatado. Só vale quando a consulta é EXATAMENTE o
# nome (fora número e medida): "coca zero" ou "batata doce" seguem o ranking.
_GENERIC_NAMES: dict[frozenset[str], int] = {
    frozenset({"coca"}): 480,
    frozenset({"coca", "cola"}): 480,
    frozenset({"guarana"}): 481,
    frozenset({"batata"}): 91,
    frozenset({"batata", "cozido"}): 91,
    frozenset({"milho"}): 9552,
    frozenset({"leite"}): 9334,
    frozenset({"contra", "file"}): 346,
    frozenset({"contrafile"}): 346,
    frozenset({"carne"}): 346,
    frozenset({"bife"}): 346,
    # a busca soma "carne" a todo "bife" (ver search_taco)
    frozenset({"bife", "carne", "grelhado"}): 346,
    frozenset({"bife", "carne", "bovino"}): 346,
    frozenset({"bife", "carne", "boi"}): 346,
    frozenset({"carne", "bovino"}): 346,
    frozenset({"carne", "bovina"}): 346,
    frozenset({"bife", "carne", "frango"}): 410,
    frozenset({"bife", "carne"}): 346,
    frozenset({"pao"}): 53,
    frozenset({"nescau"}): 491,
    frozenset({"aipim"}): 129,
    frozenset({"macaxeira"}): 129,
    frozenset({"angu"}): 62,  # sem isto "angu" casava com "caranguejo"
    frozenset({"frango", "frito"}): 401,
    frozenset({"pernil"}): 435,
    # "Filé de frango" é o peito grelhado, não o empanado.
    frozenset({"file", "frango"}): 410,
    frozenset({"file", "frango", "grelhado"}): 410,
    frozenset({"pescada"}): 9561,
    frozenset({"file", "pescada"}): 9561,
    frozenset({"queijo", "branco"}): 9008,
    frozenset({"pure", "batata"}): 91,
    frozenset({"geleia"}): 9302,
    frozenset({"geleia", "morango"}): 9302,
    frozenset({"geleia", "uva"}): 9302,
}
_MEASURE_TOKENS = {
    "unidade", "fatia", "copo", "lata", "pote", "prato", "pedaco", "porcao", "xicara",
    "concha", "grama", "litro", "garrafa",
    # tamanho não muda o alimento ("bife médio" continua sendo bife, não charque)
    "medio", "media", "pequeno", "pequena", "grande",
}


def _generic_food(query_tokens: set[str], query: str) -> TacoFood | None:
    names = frozenset(t for t in query_tokens if t not in _MEASURE_TOKENS and not t[0].isdigit())
    food_id = _GENERIC_NAMES.get(names)
    # "Pó" tem 2 letras e não vira token: sem isto "leite em pó" era leite líquido.
    if "po" in normalize(query).split() and "leite" in names:
        powdered = {frozenset({"leite"}): 459, frozenset({"leite", "integral"}): 459,
                    frozenset({"leite", "desnatado"}): 456}
        food_id = powdered.get(names)
    if food_id is None:
        return None
    return next((f for f in load_taco_foods() if f.id == food_id), None)


def search_taco(
    query: str, limit: int = 5, preferred: set[int] = frozenset(),
    tie_resolver: Callable[[str, list[TacoFood]], TacoFood | None] | None = None,
) -> list[TacoFood]:
    """
    `tie_resolver`, se informado, é chamado quando o topo do ranking tem um
    EMPATE de verdade, mesma pontuação em tudo que reflete conhecimento real
    do alimento (match, preferência do usuário, preparo, variedade indesejada,
    miúdo, ingrediente principal), e só os critérios ESTRUTURAIS/arbitrários
    (nome mais curto, id menor) que decidiriam. Esses dois últimos não dizem
    nada sobre qual variedade é mais comum de verdade (ex: "Azeite, de oliva,
    extra virgem" perde de "Azeite, de dendê" só por ter um nome mais longo,
    o que é irrelevante), por isso são ignorados na hora de decidir se é um
    empate "de verdade". Recebe a query e os candidatos empatados, devolve
    qual usar (ou None pra manter o desempate padrão). Deixa a decisão "qual
    é a variedade mais comum" pra quem chama (normalmente perguntando pra IA,
    com o país do usuário), ver `services/ai.build_country_tie_resolver`.
    """
    query_tokens = tokens(query)
    if not query_tokens:
        return []
    # "Bife" sozinho não bate em nada além do prato "Bife à cavalo" (excluído
    # acima quando não pedido), sem sinônimo, "bife"/"bife a role"/"bife de
    # fígado" não achariam NENHUM corte de carne bovina genérico. Com "carne"
    # embutido, cai no mesmo ranking de "carne" (favorito do usuário desempata
    # primeiro; sem favorito, o corte mais comum vence por padrão).
    if "bife" in query_tokens:
        query_tokens = query_tokens | {"carne"}
    # "Massa" é como a maioria diz "macarrão" no dia a dia, mas nenhum item da
    # TACO chamado "Macarrão, ..." tem a palavra "massa" no nome (só "Lasanha,
    # massa..." e "Pastel, massa..." têm), sem o sinônimo, buscar "massa"
    # nunca encontraria macarrão de jeito nenhum.
    if "massa" in query_tokens:
        query_tokens = query_tokens | {"macarrao"}
    # O filtro de candidato olha nome ORIGINAL e nome de exibição curado (não só
    # o original): achado testando ao vivo com "peixe empanado" pra "Peixe à
    # milanesa" (nome original real "Cação, posta, com farinha de trigo,
    # frita", TACO id 281), cujo nome curado troca TANTO a espécie ("cação" ->
    # "peixe") quanto o preparo ("com farinha de trigo, frita" -> "à
    # milanesa"). Filtrando só pelo nome original, o candidato nunca passava
    # (score_match = 0, zero token em comum), mesmo pontuando bem no
    # desempate (`_rank_key`, que já considera os dois nomes) se chegasse até
    # lá, então nunca aparecia na busca. Qualquer alimento com nome curado
    # bem diferente do original tinha esse mesmo risco.
    scored = [
        (_rank_key(query_tokens, food, preferred), food)
        for food in load_taco_foods()
        if (
            score_match(query_tokens, normalize(food.name)) > 0
            or score_match(query_tokens, normalize(food.display_name)) > 0
        )
        and not _is_excluded(food, query_tokens)
        and not _is_other_kind(food, query)
    ]
    scored.sort(key=lambda pair: pair[0], reverse=True)

    generic = _generic_food(query_tokens, query)
    # Favorito/despensa da própria pessoa continua vencendo o padrão genérico.
    if generic is not None and not (scored and scored[0][1].id in preferred):
        rest = [food for _, food in scored if food.id != generic.id]
        return [generic, *rest][:limit]

    if tie_resolver and len(scored) > 1:
        top_key = scored[0][0]
        tied = [food for key, food in scored if key[:-2] == top_key[:-2]]
        if len(tied) > 1:
            chosen = tie_resolver(query, tied)
            if chosen is not None and chosen.id != scored[0][1].id:
                scored = [pair for pair in scored if pair[1].id != chosen.id]
                scored.insert(0, (top_key, chosen))

    return [food for _, food in scored[:limit]]


# Frases que CONTÊM a chave de `_COMMON_FOODS` mas significam só uma PARTE do
# prato composto, não o prato inteiro (ex: "carne de hambúrguer" é só o disco
# de carne, não o sanduíche com pão+carne+queijo que `_COMMON_FOODS["hamburguer"]`
# representa). Sem essa exceção, a decomposição da IA (que já tira o pão
# quando a pessoa pede "sem pão", ver _FOOD_DECOMPOSITION_RULES em gemini.py)
# ainda casava a carne sozinha com o sanduíche inteiro: inflava a nutrição
# (450kcal do sanduíche pra só a carne) E bloqueava por glúten um prato que
# já tinha excluído o pão de propósito. Cai pra busca na TACO, que tem o item
# certo ("Hambúrguer, bovino, grelhado", só carne, sem pão).
#
# Mesma ideia pro PÃO de hambúrguer (achado ao vivo: o Noo pediu os
# ingredientes de um hambúrguer caseiro, a pessoa disse "pão de hambúrguer" e o
# pão casou com o sanduíche inteiro, 270 kcal, somando ao disco de carne que
# ela já tinha dito) e pro hambúrguer de frango/peru, que a TACO/extras têm.
_COMMON_FOOD_EXCEPTIONS = {
    "hamburguer": [
        "carne de hamburguer", "disco de hamburguer", "hamburguer sem pao",
        "pao de hamburguer", "paes de hamburguer", "pao para hamburguer", "pao do hamburguer",
        "hamburguer de frango", "hamburguer de peru",
        # Receita padrão cadastrada em taco_extra.csv (carne ou frango).
        "hamburguer caseiro",
        # Hambúrguer vegetal não é o sanduíche de carne.
        "hamburguer de grao", "hamburguer de soja", "hamburguer de lentilha", "hamburguer de feijao",
        "hamburguer vegetal", "hamburguer vegano", "hamburguer de cogumelo",
    ],
}


def _match_common(query: str) -> tuple[str, tuple[float, float, float, float, float], float] | None:
    """Devolve (nome, macros_por_porção, quantidade) do item comum encontrado."""
    query_norm = normalize(query)
    # As chaves e as exceções são escritas no singular ("pao frances"), mas a
    # pessoa fala no plural ("2 paes franceses", "3 coxinhas"): compara também
    # contra o texto singularizado palavra a palavra, senão todo plural caía
    # na busca genérica da TACO e casava com outro alimento.
    query_sing = " ".join(_singular(t) for t in query_norm.split())
    # "Massa" sozinha é o prato de macarrão, não a massa crua de trigo da TACO.
    if query_sing.strip() == "massa":
        query_norm = query_sing = "macarrao"
    # Checa chaves mais específicas (mais longas) primeiro para evitar que uma
    # chave curta "roube" o match de uma composta (ex: "x tudo" vs "x salada").
    # Palavra inteira ("empadão" não é "empada"), e vale a que vem PRIMEIRO no
    # texto, que é o alimento em si: "bolo de chocolate" é bolo, "sorvete de
    # chocolate" é sorvete.
    found: list[tuple[int, int, str]] = []
    for name in _COMMON_FOODS:
        name_sing = " ".join(_singular(t) for t in name.split())
        # A cauda cobre o plural que _singular não desfaz ("franceses" -> "francese").
        hit = (re.search(rf"\b{name_sing}(?:es|s|e)?\b", query_sing)
               or re.search(rf"\b{name}(?:es|s)?\b", query_norm)
               or re.search(rf"\b{name}e?\b", query_sing))
        if not hit:
            continue
        exceptions = _COMMON_FOOD_EXCEPTIONS.get(name, ())
        if any(exc in query_norm or exc in query_sing for exc in exceptions):
            continue
        found.append((hit.start(), -len(name), name))
    if not found:
        return None
    name = min(found)[2]
    return name, _COMMON_FOODS[name], _extract_count(query_norm, name)


def common_food_signature(text: str) -> tuple[float, float, float, float, float] | None:
    """Tupla de macros por porção típica (ver _COMMON_FOODS) que bate em
    `text`, ou None. Duas descrições diferentes que resolvem pra essa MESMA
    tupla são apelidos do mesmo alimento (ex: "cacetinho" e "pão francês"),
    mesmo com chaves de nome diferentes. Público pra quem precisa comparar se
    o texto ORIGINAL da pessoa (que pode usar um apelido) se refere ao mesmo
    alimento comum que a IA já resolveu com outra palavra, ver
    routes/nootr/noo._resolve_added (`user_named_it`): a IA às vezes
    normaliza um apelido pro nome "oficial" antes de devolver o item, o que
    fazia a checagem de segurança contra alergia (que exige a PRÓPRIA pessoa
    ter nomeado o alimento) perder a menção literal dela."""
    match = _match_common(text)
    return match[1] if match else None


def _extract_count(query_norm: str, name: str) -> float:
    """Quantidade que precede o nome do item comum (ex: '3 coxinhas' -> 3). Padrão 1."""
    toks = query_norm.split()
    first = name.split()[0]
    # Casa singular/plural: "coxinhas" começa com "coxinha".
    idx = next((
        i for i, t in enumerate(toks) if t == first or t.startswith(first) or _singular(t) == first
    ), None)
    if idx is None:
        return 1.0
    for j in range(idx - 1, max(-1, idx - 4), -1):
        tok = toks[j]
        if re.fullmatch(r"\d+", tok):
            return min(float(tok), 10.0)  # limita para evitar exageros de parsing
        if tok in _WORD_QTY:
            return float(_WORD_QTY[tok])
    return 1.0


@lru_cache(maxsize=1)
def _base_names() -> frozenset[str]:
    return frozenset(" ".join(normalize(f.display_name).split()) for f in load_taco_foods())


def _is_base_name(description: str) -> bool:
    return " ".join(normalize(description).split()) in _base_names()


def _reference_grams(food: TacoFood) -> float:
    """Porção de referência quando ninguém disse quanto. 150g serve pra comida
    de prato, mas 150g de azeite são 1326 kcal e de castanha, quase 1000."""
    if food.category.startswith("Gorduras"):
        return 10.0
    if food.kcal and food.kcal >= 350:
        return 30.0
    return 150.0


def find_food(
    description: str, anchor_kcal: float | None = None, preferred: set[int] = frozenset(),
    tie_resolver: Callable[[str, list[TacoFood]], TacoFood | None] | None = None,
    exact_anchor: bool = False,
) -> MatchResult:
    """
    Estima as macros do alimento descrito.
    `anchor_kcal`, quando informado, ancora a quantidade (gramas) de itens da
    TACO à refeição sendo substituída, na ausência de porção explícita no texto.
    `preferred`: taco_ids da despensa/gosta do usuário (ver preferred_taco_ids)
, desempata a favor do que a pessoa já tem/gosta. `tie_resolver`: ver
    search_taco, desempata empates de verdade (ex: "azeite" -> pergunta pra
    IA se é o de oliva ou de dendê, considerando o país do usuário).

    `exact_anchor`: quando `anchor_kcal` vem de uma quantidade REAL já
    conhecida (ex: "Estou em falta" ancorando no alimento que a própria
    refeição tinha, não um chute), pula o piso/teto de porção (30-600g)
    normalmente aplicado a uma estimativa. Sem isso, um alimento denso em
    quantidade pequena de verdade (ex: 15g de azeite, 133kcal) virava 30g
    (o piso) só porque 15g "parece pouco", dobrando a caloria à toa; o piso
    faz sentido pra estimativa (não sugerir "3g" de algo chutado), não pra
    uma quantidade que já sabemos que é essa mesmo.
    """
    # Nome IGUAL a um alimento da base ("Macarrão cozido", da despensa) é esse
    # alimento, não o item genérico que só contém a palavra.
    # ("pão francês" e "macarrão" continuam itens comuns: o nome é a própria chave.)
    own_name = " ".join(normalize(description).split())
    common = None if own_name not in _COMMON_FOODS and _is_base_name(description) else _match_common(description)
    if common:
        name, (kcal, protein, carbs, fat, default_grams), count = common
        # Peso explícito (ex: "25g de chocolate") escala proporcionalmente a
        # partir da porção de referência, em vez de contar como "quantas
        # porções", sem isso "25 g" era lido como o número "25" precedendo o
        # nome e virava um multiplicador (25 porções, capado em 10).
        explicit_grams = parse_portion(description)
        if explicit_grams is not None:
            factor = explicit_grams / default_grams
            grams = round(explicit_grams, 1)
        elif anchor_kcal and kcal:
            # Sugestão pra repor um alimento: acompanha as calorias dele.
            factor = anchor_kcal / kcal
            grams = round(default_grams * factor, 1)
        else:
            factor = count
            grams = round(default_grams * count, 1)
        return MatchResult(
            name=name.capitalize(),
            calories=round(kcal * factor, 1), protein_g=round(protein * factor, 1),
            carbs_g=round(carbs * factor, 1), fat_g=round(fat * factor, 1),
            grams=grams, source="common", confidence="alta",
        )

    matches = search_taco(description, limit=1, preferred=preferred, tie_resolver=tie_resolver)
    if matches:
        food = matches[0]
        parsed_grams = parse_portion(description)
        if parsed_grams is not None:
            grams = parsed_grams
        elif anchor_kcal and food.kcal:
            raw_grams = anchor_kcal / food.kcal * 100
            # O piso de 30g dobrava a caloria de alimento denso (azeite).
            floor = min(30.0, _reference_grams(food) / 2)
            grams = raw_grams if exact_anchor else max(floor, min(600.0, raw_grams))
        else:
            grams = _reference_grams(food)
        scaled = scale_food(food, grams)
        return MatchResult(
            name=scaled["name"], calories=scaled["calories"], protein_g=scaled["protein_g"],
            carbs_g=scaled["carbs_g"], fat_g=scaled["fat_g"], grams=grams,
            source="taco", confidence="alta" if len(tokens(description)) > 1 else "media",
            taco_id=food.id,
        )

    # Nenhuma correspondência: estimativa genérica ancorada na refeição original.
    kcal = anchor_kcal or 500.0
    return MatchResult(
        name=description.strip().capitalize(), calories=round(kcal, 1),
        protein_g=round(kcal * 0.15 / 4, 1), carbs_g=round(kcal * 0.5 / 4, 1),
        fat_g=round(kcal * 0.35 / 9, 1), grams=None, source="estimate", confidence="baixa",
    )


_PROFILE_DOMINANCE = 0.4  # macro precisa ser >=40% das calorias pra "dominar" o perfil


def macro_profile(calories: float, protein_g: float, carbs_g: float, fat_g: float) -> str:
    """
    Classifica um alimento pelo macro que domina suas calorias: 'protein' |
    'carb' | 'fat' | 'balanced' (nenhum domina, ex: prato misto). Usado em
    "Estou em falta" pra filtrar a despensa por itens do mesmo "papel" na
    refeição (ex: arroz em falta -> sugere outros carboidratos da despensa).
    """
    if calories <= 0:
        return "balanced"
    shares = {
        "protein": protein_g * 4 / calories,
        "carb": carbs_g * 4 / calories,
        "fat": fat_g * 9 / calories,
    }
    macro, share = max(shares.items(), key=lambda kv: kv[1])
    return macro if share >= _PROFILE_DOMINANCE else "balanced"


def missing_role(calories: float, protein_g: float, carbs_g: float, fat_g: float) -> str:
    """Papel de um alimento em falta. Quem serve de fonte de proteína repõe
    como proteína, mesmo tendo mais calorias de gordura (ovo, queijo, iogurte):
    pelo macro dominante, ovo em falta trazia abacate como sugestão."""
    if protein_g >= 5 and fills_same_role("protein", calories, protein_g, carbs_g, fat_g):
        return "protein"
    return macro_profile(calories, protein_g, carbs_g, fat_g)


# Gordura de cozinha com nome de leite: não repõe leite nem lanche.
_NOT_DRINKS = ("leite de coco", "creme de leite", "leite condensado", "chantilly")


def fits_as_replacement(wanted: str, candidate: str) -> bool:
    """Barreiras de bom senso entre o que falta e o que se sugere no lugar.
    Leite se repõe com leite ou iogurte."""
    asked, name = normalize(wanted), normalize(candidate)
    if any(n in name and n not in asked for n in _NOT_DRINKS):
        return False
    if asked.split()[:1] == ["leite"] and not any(n in asked for n in _NOT_DRINKS):
        return name.startswith(("leite", "iogurte", "bebida"))
    return True


_ROLE_LABELS = {"protein": "proteína", "carb": "carboidrato", "fat": "gordura"}


def role_label(profile: str) -> str:
    """Nome do macro em português, "" quando o alimento não tem um papel claro."""
    return _ROLE_LABELS.get(profile, "")


def fills_same_role(profile: str, calories: float, protein_g: float, carbs_g: float, fat_g: float) -> bool:
    """
    O candidato serve pra repor um alimento de perfil `profile`? Proteína pede
    fonte de proteína: ao menos 25% das calorias vindas dela e não menos que o
    carboidrato (aceita ovo e queijo, que têm muita gordura; recusa arroz,
    ervilha e feijão). Carboidrato e gordura pedem o mesmo macro dominante.
    Sem papel claro ("balanced"), vale qualquer um.
    """
    if profile == "protein":
        if calories <= 0:
            return False
        return protein_g * 4 / calories >= 0.25 and protein_g >= carbs_g
    if profile in ("carb", "fat"):
        return macro_profile(calories, protein_g, carbs_g, fat_g) == profile
    return True


# Mínimo de itens na despensa/favoritos (onboarding e /perfil, ver
# routes/nootr/preferences.py): sem isso, o coringa e as sugestões de
# substituição não têm de onde escolher (ex: conta nova sem nenhum item
# cadastrado nunca recebe um coringa, mesmo quando a refeição precisaria).
PANTRY_MIN_TOTAL = 10
PANTRY_MIN_BY_MACRO = {"protein": 3, "carb": 4, "fat": 2}


def pantry_counts(pantry_names: list[str]) -> dict[str, int]:
    """Quantos itens da despensa/favoritos são fonte de proteína, carboidrato e
    gordura, mais o total. Cada item conta no macro que domina suas calorias
    (`macro_profile`) e, se também serve de fonte de proteína
    (`fills_same_role`, a mesma regra das substituições), conta como proteína:
    ovo, queijo, iogurte e tofu valem como gordura E proteína. Itens sem macro
    dominante só entram no total."""
    counts = {"protein": 0, "carb": 0, "fat": 0}
    for name in pantry_names:
        food = find_food(name)
        macros = (food.calories, food.protein_g, food.carbs_g, food.fat_g)
        dominant = macro_profile(*macros)
        if dominant in counts:
            counts[dominant] += 1
        if dominant != "protein" and fills_same_role("protein", *macros):
            counts["protein"] += 1
    return {"total": len(pantry_names), **counts}


def pantry_gap(pantry_names: list[str]) -> dict[str, int]:
    """
    Compara `pantry_counts` com o mínimo (`PANTRY_MIN_TOTAL`/`PANTRY_MIN_BY_MACRO`).
    Devolve um dict só com o que FALTA (chave "total" e/ou
    "protein"/"carb"/"fat"), vazio quando o mínimo já está cumprido.
    """
    counts = pantry_counts(pantry_names)
    gap = {
        macro: minimum - counts[macro]
        for macro, minimum in PANTRY_MIN_BY_MACRO.items()
        if counts[macro] < minimum
    }
    if counts["total"] < PANTRY_MIN_TOTAL:
        gap["total"] = PANTRY_MIN_TOTAL - counts["total"]
    return gap


# Alergia/intolerância -> alimentos que a contêm mesmo sem citá-la no nome.
# Sem isso a checagem é só substring e não bloqueia nada de útil: "lactose"
# não aparece no nome "Queijo mozarela", "glúten" não aparece em "Macarrão".
# Cada chave é comparada normalizada (sem acento), então "gluten" cobre
# "glúten". Não pretende ser uma base completa de alérgenos e reações
# cruzadas, cobre os alérgenos comuns que o usuário cadastra no onboarding.
_ALLERGEN_FOODS = {
    "lactose": [
        "leite", "queijo", "iogurte", "manteiga", "requeijao", "creme de leite",
        "nata", "coalhada", "doce de leite", "leite condensado", "chantilly",
        "sorvete", "mussarela", "mozarela", "ricota", "catupiry", "whey",
        "milkshake", "cheeseburger",
        # Derivados do leite que a TACO/extras listam sem "leite" nem "queijo" no
        # nome (achado ao varrer a categoria "Leite e derivados" da base).
        "cream cheese", "bebida lactea", "chamyto", "yakult", "danette", "kefir",
        "leite fermentado", "petit suisse", "chantili",
        # Receita padrão (pão, carne, queijo mussarela...) de taco_extra.csv.
        "hamburguer caseiro",
        # Itens de marca da TACO (ver comentário equivalente em "gluten"):
        # o nome não cita "queijo" mas o sanduíche real tem.
        "big mac", "cheseburguer", "quarteirao",
    ],
    "gluten": [
        "trigo", "pao", "macarrao", "farinha de trigo", "cevada", "centeio",
        "malte", "biscoito", "bolacha", "bolo", "torrada", "cuscuz", "cerveja",
        "semola", "lasanha", "pizza", "salgadinho", "empanado", "empanada",
        "empanados", "empanadas",
        # "Farinha de rosca" é farinha de trigo torrada moída (sempre glúten,
        # nunca outra farinha), achado testando ao vivo: quando a IA decompõe
        # um prato empanado/à milanesa em ingredientes (peixe cru + farinha de
        # rosca + ovo + óleo, em vez do item curado único da TACO), o item
        # "Farinha de rosca" sozinho não batia em "trigo" nem em "farinha de
        # trigo" (frase exata, "rosca" não é "trigo"), passando reto pro
        # alérgico a glúten.
        "farinha de rosca",
        # "À milanesa" é empanado com farinha de trigo (ver _PREP_GENDER_CANON
        # acima), mas o nome de exibição curado (taco_display_names.csv) diz só
        # "Frango à milanesa"/"Peixe à milanesa", nunca cita "farinha"/"trigo"/
        # "empanado", achado testando ao vivo com "frango empanado" pra alergia
        # a glúten: casava com "Frango à milanesa" e não era bloqueado.
        "milanesa",
        # Nomes genéricos de `_COMMON_FOODS` (o fallback de item comum) que
        # são massa/farinha de trigo por padrão, mas cujo nome final NÃO
        # contém "trigo"/"farinha" (ex: "torta" vira só "Torta" depois de
        # casado, perdendo a massa por trás). Sem isso o filtro deixava
        # passar exatamente os pratos que caem nesse bucket genérico.
        "torta", "empada", "pastel", "coxinha", "quibe", "esfiha", "esfirra",
        "waffle", "crepe", "panqueca", "donut", "brownie", "nuggets",
        "cheeseburger", "hamburguer", "x tudo", "x salada", "x burguer",
        "cachorro quente", "hot dog", "hotdog", "sanduiche natural",
        # Itens de marca (McDonald's) da TACO: ficam ATÔMICOS de propósito
        # (ver _FOOD_DECOMPOSITION_RULES em gemini.py, "NÃO decomponha" pra
        # item de rede por nome específico), então nunca passam pelas
        # palavras-chave genéricas acima (o nome da marca não cita "pão").
        # Todos levam pão, sem exceção conhecida.
        "big mac", "cheseburguer", "burguer mc donald", "mc chicken",
        "quarteirao", "me fish",
    ],
    "amendoim": ["amendoim", "pacoca", "pasta de amendoim"],
    "ovo": [
        "ovo", "clara", "gema", "maionese", "omelete",
        # Mesmo raciocínio da lista de glúten: itens genéricos de
        # _COMMON_FOODS que levam ovo na massa/receita padrão, mas cujo nome
        # final não cita "ovo" (ex: "panqueca" vira só "Panqueca").
        "panqueca", "waffle", "crepe", "brownie", "bolo", "donut",
    ],
    "soja": ["soja", "shoyu", "tofu", "missô"],
    "frutos do mar": [
        "camarao", "lagosta", "siri", "caranguejo", "marisco", "ostra",
        "mexilhao", "polvo", "lula", "vieira",
    ],
    "peixe": [
        "peixe", "atum", "sardinha", "salmao", "bacalhau", "tilapia", "merluza", "pescada",
        # Peixes da TACO que a lista antiga não pegava (varredura da categoria
        # "Pescados e frutos do mar"): cação, corimbatá, corvina, lambari...
        "cacao", "corimba", "corvina", "lambari", "manjuba", "pescadinha", "pintado", "tucunare",
        "arenque", "linguado", "caviar", "dourada", "abadejo", "haddock", "anchova", "truta",
        "tainha", "pacu", "tambaqui", "robalo", "badejo", "cavalinha",
    ],
    "castanha": ["castanha", "noz", "amendoa", "avela", "pistache", "macadamia"],
    "frutose": ["mel", "xarope de milho"],
}

# Chaves do seletor pronto de alergias/intolerâncias do Perfil (ver
# components/AllergyPicker.tsx). "Laticínios" é TODO derivado do leite,
# inclusive o "zero lactose" (por isso a mesma lista da lactose, mas sem a
# isenção de "sem lactose", que só vale pra chave "lactose"), e "Oleaginosas"
# são as nozes e castanhas (a chave antiga "castanha" segue valendo pra quem
# já digitou).
_ALLERGEN_FOODS["laticinios"] = list(_ALLERGEN_FOODS["lactose"])
_ALLERGEN_FOODS["oleaginosas"] = [*_ALLERGEN_FOODS["castanha"], "nozes"]

# Dietas vegetarianas, escolhidas na mesma lista de restrições do Perfil. A
# lista de carnes foi conferida contra a categoria "Carnes e derivados" da base
# (ver os testes). "galinha" e "coxa" ficam de fora de propósito: "Ovo de
# galinha" não é carne, e frango/sobrecoxa já cobrem o resto.
_MEAT_TERMS = [
    "carne", "bovin", "frango", "porco", "suin", "linguica", "salsicha", "presunto", "mortadela",
    "salame", "bacon", "peru", "pato", "cordeiro", "ovino", "caprino", "cabrito", "coelho", "figado",
    "coracao", "moela", "charque", "costela", "picanha", "alcatra", "fraldinha", "patinho",
    "contrafile", "mignon", "acem", "lagarto", "maminha", "cupim", "musculo", "paio", "lombo", "pernil",
    "torresmo", "bisteca", "chuleta", "bife", "coxao", "quibe", "kafta", "almondega", "hamburguer", "nuggets", "coxinha",
    "sobrecoxa", "apresuntado", "blanquet", "galeto", "rabada", "dobradinha", "mocoto", "buchada",
    "feijoada", "strogonoff", "estrogonofe", "banha", "toucinho", "tutano", "caldo de galinha",
    # Gelatina e geleia de mocotó são de origem animal (colágeno).
    "gelatina",
]
# Ovolactovegetariano come ovos e laticínios, mas nada de carne, peixe e frutos do mar.
_ALLERGEN_FOODS["ovolactovegetariano"] = [
    *_MEAT_TERMS, *_ALLERGEN_FOODS["peixe"], *_ALLERGEN_FOODS["frutos do mar"],
]
# "Vegetariano" (estrito): além disso, nada de ovos nem laticínios.
_ALLERGEN_FOODS["vegetariano"] = [
    *_ALLERGEN_FOODS["ovolactovegetariano"], *_ALLERGEN_FOODS["ovo"], *_ALLERGEN_FOODS["laticinios"],
]

def is_meat_or_fish(name: str) -> bool:
    """Carne, frango, peixe ou fruto do mar (ovo e laticínio não contam). Uma
    refeição leva UMA dessas fontes: ninguém come atum junto com patinho."""
    return matches_allergen(name, ["ovolactovegetariano"])


# Nome no plural/singular ou como aparece na tela -> chave acima.
_ALLERGY_KEY_ALIASES = {
    "peixes": "peixe",
    "laticinio": "laticinios",
    "oleaginosa": "oleaginosas",
}

# Alimentos cujo nome CONTÉM um termo da lista acima mas que não têm o
# alérgeno de verdade, as bebidas vegetais são "leite" só no nome (ver
# data/taco_extra.csv, adicionadas justamente porque a TACO não as cobre).
_ALLERGEN_EXCEPTIONS = {
    "lactose": ["leite de coco", "leite de amendoa", "leite de aveia", "leite de castanha",
                "leite de arroz", "leite de soja", "bebida de soja", "leite vegetal"],
    # "carne de hamburguer" é o disco de carne bovina da TACO (ids 415-417,
    # nome de exibição curado "Carne de Hambúrguer cru/frito/grelhado"), não
    # o sanduíche com pão que a palavra "hamburguer" normalmente indica (ver
    # _ALLERGEN_FOODS["gluten"], adicionada pra pegar o item GENÉRICO de
    # _COMMON_FOODS que pressupõe pão). É carne pura, sem glúten nenhum.
    "gluten": ["pao de queijo", "pao de tapioca", "carne de hamburguer"],
}
# Leite vegetal não é laticínio: mesmas exceções da lactose.
_ALLERGEN_EXCEPTIONS["laticinios"] = _ALLERGEN_EXCEPTIONS["lactose"]
# Itens de origem vegetal que o nome faria parecer carne (ou que citam a própria
# palavra "vegetariano"): hambúrguer de soja, quibebe (abóbora), o pão de
# hambúrguer, "carne vegetal"...
_PLANT_BASED_NAMES = [
    "vegetariano", "vegetal", "vegano", "vegana", "de soja", "de jaca", "de palmito",
    "quibebe", "pao de hamburguer", "tofu",
]
# "Couve, manteiga" é uma verdura, não manteiga (lista compartilhada com a lactose).
_ALLERGEN_EXCEPTIONS["laticinios"].append("couve")
_ALLERGEN_EXCEPTIONS["ovolactovegetariano"] = list(_PLANT_BASED_NAMES)
_ALLERGEN_EXCEPTIONS["vegetariano"] = [*_PLANT_BASED_NAMES, *_ALLERGEN_EXCEPTIONS["laticinios"]]

# "Sem glúten", "zero lactose", "0% lactose": o nome do alimento afirma a
# AUSÊNCIA do alérgeno, o oposto do que a busca por substring concluiria.
# Sem isso o filtro bloqueia justamente os produtos feitos pra quem tem a
# restrição (era o caso de "Pão de forma sem glúten" e "Leite zero lactose").
_FREE_OF_PATTERNS = (
    r"sem\s+{term}", r"zero\s+{term}", r"0\s*%?\s*(?:de\s+)?{term}",
    r"isento\s+(?:de\s+)?{term}", r"livre\s+(?:de\s+)?{term}", r"nao\s+contem\s+{term}",
)

# Jeitos de declarar ausência do alérgeno sem citar o nome dele: ninguém diz
# "hambúrguer sem glúten" quando quer dizer que tirou o pão, diz "hambúrguer
# sem pão" mesmo. Sem isso, alimentos genéricos que viraram alérgenos por
# tabela (ver _ALLERGEN_FOODS["gluten"]: hamburguer, cachorro quente,
# sanduiche natural etc, todos "pão" por padrão) bloqueavam mesmo quando a
# própria descrição já excluía a fonte do alérgeno.
_FREE_OF_ALT_TERMS = {
    "gluten": ["pao"],
}


def _declares_free_of(name_norm: str, allergy_norm: str) -> bool:
    """O nome/descrição afirma não conter o alérgeno ("sem glúten", ou um
    jeito equivalente de dizer isso, ver `_FREE_OF_ALT_TERMS`)?"""
    terms = (allergy_norm, *_FREE_OF_ALT_TERMS.get(allergy_norm, ()))
    return any(
        re.search(p.format(term=re.escape(t)), name_norm)
        for t in terms for p in _FREE_OF_PATTERNS
    )


def matches_allergen(food_name: str, allergies: list[str]) -> bool:
    """
    Checagem determinística (não depende da IA seguir a instrução do prompt)
    aplicada como última barreira antes de qualquer sugestão AUTOMÁTICA da IA
    (geração de dieta, coringa, ajuste de fim de dia, "buscar outros
    alimentos", decomposição de prato no Noo, ver routes/nootr/noo._resolve_added)
    chegar no usuário. A escolha manual direta
    (picker de alimento por busca) não passa por aqui, é a própria pessoa
    escolhendo o alimento exato, não a IA interpretando/decompondo por ela.

    Casa o nome (normalizado, sem acento) contra a alergia cadastrada, contra
    os alimentos que a contêm (`_ALLERGEN_FOODS`, ex: "lactose" bloqueia
    "Queijo mozarela") e respeitando tanto as exceções (`_ALLERGEN_EXCEPTIONS`,
    ex: "Leite de coco" não tem lactose) quanto os produtos que declaram a
    ausência no próprio nome (`_declares_free_of`, ex: "Pão de forma sem
    glúten"). Não é uma base completa de alérgenos: industrializados que não
    citam o ingrediente no nome e reações cruzadas não são cobertos.
    """
    if not allergies:
        return False
    name_norm = normalize(food_name)

    for allergy in allergies:
        allergy_norm = normalize(allergy).strip()
        if not allergy_norm:
            continue
        allergy_norm = _ALLERGY_KEY_ALIASES.get(allergy_norm, allergy_norm)
        # "Pão de forma SEM glúten" é seguro justamente pra quem tem a alergia.
        if _declares_free_of(name_norm, allergy_norm):
            continue
        exceptions = _ALLERGEN_EXCEPTIONS.get(allergy_norm, ())
        if any(exc in name_norm for exc in exceptions):
            continue
        terms = (allergy_norm, *_ALLERGEN_FOODS.get(allergy_norm, ()))
        if any(term in name_norm for term in terms):
            return True
    return False
