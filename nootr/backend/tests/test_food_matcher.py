import pytest
from backend.app.data.taco import load_taco_foods
from backend.app.services import food_matcher as fm


def _raw_name(taco_id: int) -> str:
    """Nome original da TACO (não o `display_name`, que é editável em taco_display_names.csv)."""
    return {f.id: f for f in load_taco_foods()}[taco_id].name


def test_matches_allergen_true_for_direct_mention():
    assert fm.matches_allergen("Amendoim, torrado, salgado", ["amendoim"])
    assert fm.matches_allergen("Paçoca, amendoim", ["Amendoim"])  # case/acento não importam


def test_matches_allergen_false_when_unrelated():
    assert not fm.matches_allergen("Arroz, tipo 1, cozido", ["amendoim", "camarão"])


def test_matches_allergen_respects_free_of_claim_in_name():
    # Regressão: o filtro bloqueava justamente os produtos feitos PRA quem tem
    # a restrição, porque o nome cita o alérgeno ("Pão de forma SEM glúten"
    # contém a substring "glúten"). Na prática isso esvaziava a refeição, que
    # ficava só com o item alergênico que sobrou (ver /aprovar).
    assert not fm.matches_allergen("Pão de forma sem glúten", ["glúten"])
    assert not fm.matches_allergen("Leite zero lactose", ["lactose"])
    assert not fm.matches_allergen("Macarrão sem glúten", ["glúten"])
    assert not fm.matches_allergen("Iogurte 0% lactose", ["lactose"])


def test_matches_allergen_knows_foods_that_contain_the_allergen():
    # A alergia raramente aparece no nome do alimento: "lactose" não está em
    # "Queijo mozarela" nem "glúten" em "Macarrão". Sem o mapa de alérgenos a
    # checagem determinística não bloqueava nada de útil.
    assert fm.matches_allergen("Queijo, mozarela", ["lactose"])
    assert fm.matches_allergen("Leite integral", ["lactose"])
    assert fm.matches_allergen("Doce de leite", ["lactose"])
    assert fm.matches_allergen("Macarrão cozido", ["glúten"])
    assert fm.matches_allergen("Pão francês", ["glúten"])
    assert fm.matches_allergen("Camarão cozido", ["frutos do mar"])


def test_matches_allergen_ignores_lookalikes():
    # Bebida vegetal é "leite" só no nome, não tem lactose (ver taco_extra.csv).
    assert not fm.matches_allergen("Leite de coco", ["lactose"])
    assert not fm.matches_allergen("Leite de amêndoas", ["lactose"])
    assert not fm.matches_allergen("Arroz branco", ["glúten"])
    assert not fm.matches_allergen("Peito de Frango", ["glúten", "lactose"])


def test_matches_allergen_false_without_allergies():
    assert not fm.matches_allergen("Amendoim, torrado, salgado", [])


def test_matches_allergen_generic_bucket_foods_default_to_gluten():
    # Achado testando ao vivo: itens genéricos de _COMMON_FOODS (fallback
    # quando nem TACO nem item comum específico casam) são pão/massa de
    # trigo por padrão, mas seus nomes finais não citam "trigo"/"pão"
    # (ex: "torta" vira só "Torta"). Sem essas palavras na lista de glúten,
    # o filtro deixava passar exatamente os pratos que caem nesse bucket.
    for name in ("Torta", "Empada", "Coxinha", "Hamburguer", "Cachorro quente", "Sanduiche natural"):
        assert fm.matches_allergen(name, ["glúten"]), name


def test_matches_allergen_generic_bucket_foods_default_to_ovo():
    # Mesmo raciocínio do teste acima, mas pra ovo: massas/receitas batidas
    # (panqueca, waffle, crepe, brownie, bolo, donut) levam ovo por padrão,
    # mas o nome genérico do bucket não cita "ovo".
    for name in ("Panqueca", "Waffle", "Crepe", "Brownie", "Bolo", "Donut"):
        assert fm.matches_allergen(name, ["ovo"]), name
    # Controle: "sem ovo" declarado explicitamente ainda libera.
    assert not fm.matches_allergen("Bolo sem ovo", ["ovo"])


def test_matches_allergen_known_brand_items_default_to_their_real_allergens():
    # Achado testando ao vivo: itens de marca (McDonald's) ficam ATÔMICOS de
    # propósito na decomposição (ver _FOOD_DECOMPOSITION_RULES em gemini.py,
    # "NÃO decomponha" pra item de rede por nome específico), então nunca
    # passam pelas palavras-chave genéricas de glúten/lactose, o nome da
    # marca não cita "pão"/"queijo". "Big Mac" não batia com glúten nenhum
    # antes desse fix, um sanduíche de pão passando batido pra quem tem
    # celíaquia/alergia a glúten registrada.
    for name in ("Big Mac", "Cheseburguer Mc Donald's", "Burguer Mc Donald's",
                 "Mc Chicken (Mc Donald's)", "Quarteirão (Mc Donald's)", "Me Fish (Mc Donald's)"):
        assert fm.matches_allergen(name, ["glúten"]), name
    for name in ("Big Mac", "Cheseburguer Mc Donald's", "Quarteirão (Mc Donald's)"):
        assert fm.matches_allergen(name, ["lactose"]), name
    # Controle: item da mesma marca sem alérgeno conhecido (batata frita) não
    # deve ser bloqueado só por citar "Mc Donald's".
    assert not fm.matches_allergen("Batata frita - Mc Donald's", ["glúten"])


def test_matches_allergen_respects_free_of_claim_via_synonym():
    # Achado testando ao vivo: "hambúrguer sem pão" (a pessoa tirou o pão de
    # propósito) casava com o item genérico "Hamburguer", que por padrão
    # conta como glúten (ver teste acima). "sem pão" declara ausência de
    # glúten tanto quanto "sem glúten" mesmo, ninguém fala do segundo jeito
    # na prática, então tratar só o literal "sem glúten" bloqueava um prato
    # que a própria pessoa já tinha excluído a fonte do alérgeno.
    assert not fm.matches_allergen("Hamburguer sem pão", ["glúten"])
    assert not fm.matches_allergen("Cachorro quente sem pão, só a salsicha", ["glúten"])
    # Controle: sem o "sem pão", o mesmo alimento genérico continua bloqueado.
    assert fm.matches_allergen("Hamburguer", ["glúten"])


def test_hamburger_patty_alone_matches_taco_not_the_full_sandwich_bucket():
    # Achado testando ao vivo, mais fundo que o "sem pão" isolado: quando a
    # pessoa exclui o pão, a IA decompõe o prato SEM um item de pão separado
    # (não sobra texto "sem pão" em lugar nenhum), e nomeia o disco de carne
    # "carne de hambúrguer" (ver _FOOD_DECOMPOSITION_RULES em gemini.py). Essa
    # frase CONTÉM "hamburguer" e casava com o bucket genérico de
    # _COMMON_FOODS (sanduíche inteiro, 450kcal/150g, pressupõe pão), em vez
    # de cair na TACO, que tem o item exato pra só a carne ("Hambúrguer,
    # bovino, grelhado", ids 415-417, sem pão nenhum). Bloqueava por glúten
    # (errado, a carne não tem) E inflava a nutrição (450kcal de sanduíche
    # completo pra 150g de carne pura).
    m = fm.find_food("150g carne de hamburguer")
    assert m.source == "taco"
    assert m.taco_id in (415, 416, 417)
    assert not fm.matches_allergen(m.name, ["glúten"])
    # Controle: o sanduíche inteiro (com pão) continua caindo no bucket
    # genérico e continua bloqueado por glúten.
    full = fm.find_food("1 hamburguer")
    assert full.source == "common"
    assert fm.matches_allergen(full.name, ["glúten"])


def test_common_food_match():
    m = fm.find_food("comi um cheeseburger")
    assert m.source == "common"
    assert m.name == "Cheeseburger"
    assert m.calories == 520.0


def test_cacetinho_matches_pao_frances():
    # Achado testando ao vivo: "cacetinho" é apelido bem comum de "pão
    # francês", sem esse sinônimo "pão cacetinho" caía num match genérico da
    # TACO (não bate com "pao frances" por substring, ver _match_common) em
    # vez do peso real de referência (~50g/unidade).
    m = fm.find_food("comi um pão cacetinho")
    assert m.source == "common"
    assert m.grams == 50.0


def test_search_taco_ignores_colher_de_sopa_as_a_food_word():
    # Achado testando ao vivo: "colher de sopa"/"colher de chá" é MEDIDA, não
    # o alimento "sopa"/"chá". Sem tirar a frase inteira antes de tokenizar,
    # "sopa" sobrava como token e competia com o nome real do alimento:
    # "1 colher de sopa de ketchup" casava com "Sopa de cebola" em vez de
    # "Catchup (Ketchup)", porque "sopa" bate em várias entradas da TACO e
    # "ketchup"/"orégano" são palavras únicas sem margem pra vencer o empate
    # (pior ainda pra tempero: ver _SEASONING_WORDS, que já removia o próprio
    # nome do tempero quando sobrava só "colher"+"sopa"+tempero).
    for food, expected_word in (("ketchup", "ketchup"), ("oregano", "oregano")):
        plain = fm.search_taco(food, limit=1)
        with_colher = fm.search_taco(f"1 colher de sopa {food}", limit=1)
        assert plain and with_colher
        assert plain[0].id == with_colher[0].id, (food, plain[0].name, with_colher[0].name)
    # Controle: "sopa"/"chá" como o próprio alimento (sem "colher de" antes)
    # continuam achando sopa/chá de verdade, a frase só é removida nesse
    # contexto específico.
    assert "sopa" in fm.normalize(fm.search_taco("sopa de legumes", limit=1)[0].name)
    assert "cha" in fm.normalize(fm.search_taco("cha preto", limit=1)[0].name)


def test_search_taco_finds_food_by_curated_display_name_not_just_raw_name():
    # Achado testando ao vivo: o filtro de candidato do search_taco olhava só
    # `food.name` (o nome original da TACO, ex: "Cação, posta, com farinha de
    # trigo, frita"), nunca `food.display_name` (o nome curado que o app de
    # fato mostra, ex: "Peixe à milanesa", taco_display_names.csv). Pra esse
    # item específico o nome curado troca tanto a espécie ("cação" -> "peixe")
    # quanto o preparo ("com farinha de trigo, frita" -> "à milanesa"), sem
    # nenhum token em comum com o original, então "peixe empanado"/"peixe a
    # milanesa" nunca encontrava esse alimento (zero pontos no filtro),
    # mesmo pontuando bem no desempate (que já considerava os dois nomes) se
    # chegasse até lá.
    for query in ("peixe empanado", "peixe a milanesa", "frango empanado"):
        results = fm.search_taco(query, limit=5)
        assert any("milanesa" in fm.normalize(f.display_name) for f in results), (query, results)


def test_matches_allergen_blocks_milanesa_and_empanado_as_gluten():
    # Achado testando ao vivo: "Frango à milanesa"/"Peixe à milanesa" (TACO,
    # empanado com farinha de trigo de verdade, ver raw name em
    # test_search_taco_finds_food_by_curated_display_name_not_just_raw_name)
    # não batiam em nenhuma palavra-chave de `_ALLERGEN_FOODS["gluten"]`
    # ("milanesa" não estava na lista), deixando passar glúten de verdade pra
    # quem tem a alergia.
    assert fm.matches_allergen("Frango à milanesa", ["gluten"])
    assert fm.matches_allergen("Peixe à milanesa", ["gluten"])
    assert fm.matches_allergen("frango empanado", ["gluten"])
    m = fm.find_food("frango empanado")
    assert m is not None
    assert fm.matches_allergen(m.name, ["gluten"])
    # Controle: o "empanado" da query não pode virar "frito" genérico e casar
    # com um peixe frito SEM farinha (ex: "Peixe frito", filé de pescada
    # simplesmente frito), que perderia o glúten de propósito e também erraria
    # a macro (a crosta de farinha/ovo tem calorias e carboidrato a mais).
    fish = fm.find_food("peixe empanado")
    assert fish is not None
    assert "milanesa" in fm.normalize(fish.name)
    assert fm.matches_allergen(fish.name, ["gluten"])


def test_common_food_count_multiplies():
    m = fm.find_food("comi 3 coxinhas")
    assert m.source == "common"
    assert m.calories == 750.0  # 3 x 250


def test_common_food_count_cap():
    # Contagem é limitada a 10 para evitar exageros de parsing.
    m = fm.find_food("comi 99 coxinhas")
    assert m.calories == 2500.0  # 10 x 250


def test_common_food_explicit_grams_scales_down():
    # "25g" é peso explícito, não "25 porções", barra de chocolate é 50g
    # de referência, então 25g deve dar metade das calorias.
    m = fm.find_food("comi 25g de chocolate")
    assert m.source == "common"
    assert m.calories == 130.0
    assert m.grams == 25.0


def test_common_food_explicit_grams_space_separated():
    # Caso que gerava 2600kcal: "25 g" (espaço) era lido como o número "25"
    # multiplicando a porção inteira, em vez de peso explícito de 25g.
    m = fm.find_food("comi 25 g de chocolate")
    assert m.source == "common"
    assert m.calories == 130.0
    assert m.grams == 25.0


def test_generic_bife_prefers_common_cut_over_bife_a_cavalo():
    # "Bife à cavalo" é o único item com "bife" no nome, sem pedir "cavalo"
    # de propósito, "bife" sozinho deve cair num corte bovino genérico.
    m = fm.find_food("bife")
    assert m.source == "taco"
    assert "cavalo" not in _raw_name(m.taco_id).lower()


def test_bife_a_cavalo_still_matches_when_asked():
    m = fm.find_food("bife a cavalo")
    assert m.source == "taco"
    assert "cavalo" in _raw_name(m.taco_id).lower()


def test_generic_bife_prefers_user_favorite():
    foods = load_taco_foods()
    patinho = next(f for f in foods if "patinho" in f.name.lower() and "grelhad" in f.name.lower())
    m = fm.find_food("bife", preferred={patinho.id})
    assert m.taco_id == patinho.id


def test_massa_encontra_macarrao():
    # "Massa" é como a maioria fala "macarrão" no dia a dia, mas nenhum item
    # "Macarrão, ..." da TACO tem a palavra "massa" no nome, sem o sinônimo,
    # buscar "massa" só acharia "Lasanha, massa..."/"Pastel, massa...".
    results = fm.search_taco("massa")
    names = [r.name.lower() for r in results]
    assert any("macarrao" in n or "macarrão" in n for n in names)


def test_cha_sem_sabor_e_item_generico_zero_kcal():
    # Nenhuma variedade de chá da TACO tem 0 sabor, sem pedir mate/preto/
    # erva-doce, "chá" sozinho não pode bater em nenhuma delas por acaso (era
    # o caso: "cha" batia como substring de "Charque"). Usa o item genérico
    # "Chá" curado em taco_extra.csv (id 9025), precisa ter taco_id de
    # verdade pra funcionar também na importação de dieta (diets.py usa
    # search_taco diretamente, não find_food).
    m = fm.find_food("chá")
    assert m.source == "taco"
    assert m.name == "Chá"
    assert m.calories == 0.0


def test_cha_com_sabor_ainda_bate_na_taco():
    m = fm.find_food("chá mate")
    assert m.source == "taco"
    assert "mate" in _raw_name(m.taco_id).lower()


def test_taco_head_ingredient_preferred():
    # "frango" deve casar um item cujo ingrediente principal é frango,
    # não um derivado (linguiça/coração de frango). Checa o nome ORIGINAL da
    # TACO (via taco_id), não o display_name, esse é editável pelo usuário
    # em taco_display_names.csv e não deve quebrar o teste de ranking.
    m = fm.find_food("frango", anchor_kcal=300)
    assert m.source == "taco"
    assert _raw_name(m.taco_id).lower().startswith("frango")


def test_taco_preparation_from_query():
    m = fm.find_food("frango grelhado", anchor_kcal=300)
    assert "grelhado" in _raw_name(m.taco_id).lower()


def test_taco_uses_parsed_portion():
    m = fm.find_food("150g de arroz")
    assert m.source == "taco"
    assert m.grams == 150.0


def test_estimate_fallback_low_confidence():
    m = fm.find_food("xyzabc inexistente", anchor_kcal=400)
    assert m.source == "estimate"
    assert m.confidence == "baixa"
    assert m.calories == 400.0


def test_tie_resolver_called_only_on_genuine_tie():
    # "frango grelhado" já tem um vencedor claro (match_score maior por
    # "grelhado" bater), não é um empate de verdade, o resolver não deve
    # nem ser chamado.
    calls = []

    def resolver(query, tied):
        calls.append((query, [f.id for f in tied]))
        return None

    fm.search_taco("frango grelhado", limit=1, tie_resolver=resolver)
    assert calls == []


def test_tie_resolver_can_override_default_pick():
    # "azeite" empata entre "de oliva" e "de dendê" (mesma pontuação em tudo
    # menos o id), o resolver deve ser chamado com os dois, e sua escolha
    # deve vencer mesmo não sendo a de menor id.
    tied_ids = set()

    def resolver(query, tied):
        tied_ids.update(f.id for f in tied)
        # escolhe de propósito o de MAIOR id, pra provar que a escolha do
        # resolver (não o desempate padrão por id) que decide.
        return max(tied, key=lambda f: f.id)

    default = fm.search_taco("azeite", limit=1)[0]
    resolved = fm.search_taco("azeite", limit=1, tie_resolver=resolver)[0]

    assert len(tied_ids) >= 2
    assert resolved.id == max(tied_ids)
    assert resolved.id != default.id or default.id == max(tied_ids)


def test_tie_resolver_none_keeps_default():
    # Se o resolver não souber decidir (devolve None), mantém o desempate padrão.
    default = fm.search_taco("azeite", limit=1)[0]
    resolved = fm.search_taco("azeite", limit=1, tie_resolver=lambda q, tied: None)[0]
    assert resolved.id == default.id


def test_matches_allergen_blocks_farinha_de_rosca_as_gluten():
    # Achado testando ao vivo: quando a IA decompõe um prato empanado/à
    # milanesa em ingredientes (ex: "peixe à milanesa" -> peixe cru + farinha
    # de rosca + ovo + óleo, em "Vou comer algo diferente"), o item "Farinha
    # de rosca" sozinho é sempre farinha de TRIGO torrada moída, mas não
    # batia em nenhuma palavra-chave de `_ALLERGEN_FOODS["gluten"]` ("trigo"
    # sozinho não é substring de "rosca", e "farinha de trigo" é a frase
    # exata, não bate com "farinha de rosca"), passando reto pro alérgico a
    # glúten mesmo com a barreira ativa.
    assert fm.matches_allergen("Farinha de rosca", ["gluten"])
    assert fm.matches_allergen("farinha de rosca (empanado)", ["glúten"])


# Lista verificada manualmente (ver comentário de cada teste): 3 fontes de
# proteína mais o "Ovo de galinha" (que vale como proteína e como gordura), 4 de
# carboidrato e 4 de gordura ("Castanha do pará" também), total 11, cumprindo o
# mínimo de pantry_gap (PANTRY_MIN_TOTAL=10, PANTRY_MIN_BY_MACRO protein=3/carb=4/fat=2).
_FULL_PANTRY = [
    "Peito de Frango", "Carne bovina magra grelhada", "Atum em conserva",
    "Arroz branco", "Batata doce", "Pão francês", "Macarrão cozido",
    "Azeite de oliva extravirgem", "Abacate",
    "Ovo de galinha", "Castanha do pará",
]


def test_pantry_gap_empty_when_minimum_met():
    assert fm.pantry_gap(_FULL_PANTRY) == {}


def test_pantry_gap_reports_missing_categories_and_total():
    # Só as 3 fontes de proteína: falta carboidrato, gordura e o total.
    gap = fm.pantry_gap(_FULL_PANTRY[:3])
    assert gap == {"carb": 4, "fat": 2, "total": 7}
    # Sem nenhum item: falta tudo.
    assert fm.pantry_gap([]) == {"protein": 3, "carb": 4, "fat": 2, "total": 10}


def test_pantry_counts_split_by_dominant_macro():
    assert fm.pantry_counts(_FULL_PANTRY) == {"total": 11, "protein": 4, "carb": 4, "fat": 4}
    assert fm.pantry_counts([]) == {"total": 0, "protein": 0, "carb": 0, "fat": 0}


def test_egg_counts_as_both_protein_and_fat_source():
    assert fm.pantry_counts(["Ovo de galinha"]) == {"total": 1, "protein": 1, "carb": 0, "fat": 1}
    # Outras fontes de proteína com gordura, pela mesma regra das substituições.
    for name in ("Queijo mussarela", "Iogurte natural", "Tofu"):
        counts = fm.pantry_counts([name])
        assert counts["protein"] == 1 and counts["fat"] == 1, name
    # Quem não passa na regra de proteína conta só no macro dominante.
    assert fm.pantry_counts(["Amendoim"]) == {"total": 1, "protein": 0, "carb": 0, "fat": 1}
    assert fm.pantry_counts(["Feijão carioca cozido"]) == {"total": 1, "protein": 0, "carb": 1, "fat": 0}
    # Uma fonte de proteína pura não ganha gordura nem carboidrato.
    assert fm.pantry_counts(["Peito de Frango"]) == {"total": 1, "protein": 1, "carb": 0, "fat": 0}


def test_pantry_gap_needs_four_carbs_and_two_fats():
    # Com um carboidrato a menos, ou só uma gordura, não passa.
    no_fourth_carb = [n for n in _FULL_PANTRY if n != "Macarrão cozido"]
    assert fm.pantry_gap(no_fourth_carb) == {"carb": 1}
    no_second_fat = [n for n in _FULL_PANTRY if n not in ("Ovo de galinha", "Castanha do pará", "Abacate")]
    assert fm.pantry_gap(no_second_fat) == {"fat": 1, "total": 2}


def test_hamburger_bun_is_the_bun_not_the_whole_sandwich():
    # Achado ao vivo: "pão de hambúrguer" (ingrediente de um hambúrguer caseiro)
    # casava com o sanduíche pronto de _COMMON_FOODS (270 kcal) e somava ao
    # disco de carne que a pessoa já tinha dito.
    for query in ("pão de hambúrguer", "1 pão de hambúrguer", "2 pães de hambúrguer", "pao de hamburguer brioche"):
        match = fm.find_food(query)
        assert match.name == "Pão de hambúrguer", query
        assert match.source == "taco"


def test_chicken_and_turkey_burger_use_their_own_entries():
    assert "frango" in fm.find_food("hambúrguer de frango").name.lower()
    assert "peru" in fm.find_food("hambúrguer de peru").name.lower()


def test_plain_hamburger_still_means_the_ready_sandwich():
    assert fm.find_food("comi um hamburguer").name == "Hamburguer"


def test_plural_paes_resolves_to_the_right_bread():
    # "paes" não singularizava pra "pao", e "3 pães de queijo" caía em queijo.
    assert fm.find_food("3 pães de queijo").name == "Pao de queijo"


def _plural_phrase(key: str) -> str:
    def word(w: str) -> str:
        if w in ("de", "da", "do", "com", "e", "x", "a", "o", "sem"):
            return w
        if w == "pao":
            return "paes"
        if w.endswith("ao"):
            return w[:-2] + "oes"
        if w.endswith(("r", "z")):
            return w + "es"
        if w.endswith("m"):
            return w[:-1] + "ns"
        if w.endswith("l"):
            return w[:-1] + "is"
        return w if w.endswith("s") else w + "s"

    return " ".join(word(w) for w in key.split())


def test_every_common_food_resolves_the_same_in_the_plural():
    # Os plurais têm que cair no MESMO alimento do singular, nunca em outro
    # (achado: "2 pães franceses" caía em "Pão caseiro", "3 pães de queijo" em
    # queijo mussarela).
    for key in fm._COMMON_FOODS:
        single = fm.find_food(key)
        plural = fm.find_food(f"2 {_plural_phrase(key)}")
        assert (plural.name, plural.source) == (single.name, single.source), key


@pytest.mark.parametrize("query,expected", [
    ("2 pães franceses", "Pao frances"),
    ("3 pães de queijo", "Pao de queijo"),
    ("2 pães de forma", "Pão de forma"),
    ("2 pastéis", "Pastel"),
    ("2 hambúrgueres caseiros", "Hambúrguer caseiro (carne)"),
])
def test_plural_examples(query, expected):
    assert fm.find_food(query).name == expected


def test_homemade_burger_items_follow_the_standard_recipe():
    # Receita padrão (300g): pão de hambúrguer 60g, 120g de patinho cru ou peito
    # de frango cru, 15g ketchup, 15g mostarda, 20g cebola, 20g tomate, 30g
    # alface e 1 fatia (20g) de mussarela. Valores por 100g, ver taco_extra.csv.
    beef = fm.find_food("hambúrguer caseiro")
    chicken = fm.find_food("hambúrguer caseiro de frango")
    assert (beef.name, chicken.name) == ("Hambúrguer caseiro (carne)", "Hambúrguer caseiro (frango)")
    assert beef.source == chicken.source == "taco"
    taco = {f.id: f for f in load_taco_foods()}
    beef_row, chicken_row = taco[9559], taco[9560]
    assert round(beef_row.kcal * 3) == 458 and round(chicken_row.kcal * 3) == 441
    assert round(beef_row.protein_g * 3) == 37 and round(beef_row.fat_g * 3) == 15


def test_homemade_burger_blocks_gluten_and_lactose_but_not_egg():
    for name in ("Hambúrguer caseiro (carne)", "Hambúrguer caseiro (frango)"):
        assert fm.matches_allergen(name, ["glúten"])
        assert fm.matches_allergen(name, ["lactose"])
        assert not fm.matches_allergen(name, ["ovo"])


# ---- seletor pronto de alergias/intolerâncias do Perfil ----

def test_dairy_key_blocks_every_dairy_product_including_zero_lactose():
    # "Laticínios" é todo derivado do leite, até o "zero lactose" (a chave
    # "Lactose" libera esses, "Laticínios" não).
    for name in ("Leite zero lactose", "Queijo mussarela sem lactose", "Iogurte natural zero lactose",
                 "Queijo, mozarela", "Manteiga", "Cream cheese", "Yakult", "Whey protein"):
        assert fm.matches_allergen(name, ["Laticínios"]), name
    assert not fm.matches_allergen("Leite zero lactose", ["Lactose"])
    assert fm.matches_allergen("Queijo, mozarela", ["Lactose"])


def test_dairy_key_does_not_block_plant_milks():
    for name in ("Leite de coco", "Leite de amêndoas", "Leite de aveia", "Bebida de soja sem açúcar"):
        assert not fm.matches_allergen(name, ["Laticínios"]), name


def test_fish_and_shellfish_are_separate_choices():
    fish = ["Salmão grelhado", "Atum", "Corvina do mar, crua", "Cação, posta, cozida", "Pintado, grelhado", "Lambari"]
    shellfish = ["Camarão cozido", "Lula", "Ostra (crua)", "Caranguejo, cozido", "Mexilhão (cru)"]
    for name in fish:
        assert fm.matches_allergen(name, ["Peixes"]), name
        assert not fm.matches_allergen(name, ["Frutos do mar"]), name
    for name in shellfish:
        assert fm.matches_allergen(name, ["Frutos do mar"]), name
        assert not fm.matches_allergen(name, ["Peixes"]), name


def test_every_seafood_item_in_the_base_is_covered_by_fish_or_shellfish():
    # Guarda contra palavra-chave faltando: nada da categoria "Pescados e frutos
    # do mar" pode escapar das duas opções juntas.
    missing = [
        f.name for f in load_taco_foods()
        if "Pescados" in f.category
        and not any(
            fm.matches_allergen(n, [choice])
            for n in (f.name, f.display_name or f.name) for choice in ("Peixes", "Frutos do mar")
        )
    ]
    assert missing == []


def test_tree_nuts_key_blocks_nuts_but_not_peanut():
    for name in ("Castanha-do-pará", "Castanha de caju", "Noz pecã", "Nozes", "Amêndoa", "Avelã"):
        assert fm.matches_allergen(name, ["Oleaginosas"]), name
    for name in ("Amendoim", "Arroz", "Pasta de amendoim"):
        assert not fm.matches_allergen(name, ["Oleaginosas"]), name
    assert fm.matches_allergen("Amendoim", ["Amendoim"])


def test_gluten_and_lactose_choices_still_work_as_before():
    assert fm.matches_allergen("Macarrão cozido", ["Glúten"])
    assert not fm.matches_allergen("Pão de forma sem glúten", ["Glúten"])
    assert fm.matches_allergen("Queijo, mozarela", ["Lactose"])


# ---- dietas vegetarianas na lista de restrições ----

_MEAT_AND_FISH = [
    "Frango grelhado", "Carne bovina, patinho, cru", "Linguiça, porco, frita", "Presunto", "Bacon",
    "Salmão grelhado", "Camarão cozido", "Quibe, frito", "Bife à milanesa de coxão mole", "Gelatina",
    "Hambúrguer caseiro (carne)", "Estrogonofe de carne", "Feijoada", "Nuggets",
]
_PLANT_FOODS = [
    "Arroz branco", "Feijão carioca", "Quibebe", "Pão de hambúrguer", "Hambúrguer de soja",
    "Carne vegetal", "Couve, manteiga, crua", "Soja, queijo (tofu)", "Banana prata", "Azeite de oliva",
]


def test_ovolactovegetarian_blocks_meat_fish_and_shellfish_but_not_eggs_or_dairy():
    for name in _MEAT_AND_FISH:
        assert fm.matches_allergen(name, ["Ovolactovegetariano"]), name
    for name in _PLANT_FOODS + ["Ovo de galinha", "Queijo, mozarela", "Leite integral", "Iogurte natural"]:
        assert not fm.matches_allergen(name, ["Ovolactovegetariano"]), name


def test_strict_vegetarian_also_blocks_eggs_and_dairy_but_not_plant_milks():
    for name in _MEAT_AND_FISH + ["Ovo de galinha", "Queijo, mozarela", "Leite integral", "Manteiga", "Maionese"]:
        assert fm.matches_allergen(name, ["Vegetariano"]), name
    for name in _PLANT_FOODS + ["Leite de coco", "Leite de aveia", "Bebida de soja sem açúcar"]:
        assert not fm.matches_allergen(name, ["Vegetariano"]), name


def test_vegetarian_diets_cover_every_meat_and_fish_item_in_the_base():
    # Guarda contra palavra-chave faltando, e contra marcar verdura/fruta/castanha por engano.
    foods = load_taco_foods()
    for key in ("Ovolactovegetariano", "Vegetariano"):
        escaped = [
            f.name for f in foods
            if ("Carnes" in f.category or "Pescados" in f.category)
            and not any(fm.matches_allergen(n, [key]) for n in (f.name, f.display_name or f.name))
        ]
        assert escaped == [], (key, escaped)
        wrongly_blocked = [
            f.name for f in foods
            if any(c in f.category for c in ("Verduras", "Frutas", "Leguminosas", "Nozes", "Gorduras"))
            and not any(w in f.name.lower() for w in ("manteiga, com sal", "manteiga, sem sal", "pão, de queijo"))
            and any(fm.matches_allergen(n, [key]) for n in (f.name, f.display_name or f.name))
        ]
        assert wrongly_blocked == [], (key, wrongly_blocked)


def test_couve_manteiga_is_a_vegetable_not_dairy():
    assert not fm.matches_allergen("Couve, manteiga, crua", ["Lactose"])
    assert not fm.matches_allergen("Couve, manteiga, crua", ["Laticínios"])
    assert fm.matches_allergen("Manteiga, com sal", ["Lactose"])
