"""
Camada de acesso a dados do Nootr (Supabase/PostgREST).

Todas as funções recebem o `CurrentUser` (que carrega o access_token) e operam
sob o RLS do usuário. O `user_id` é sempre derivado do usuário autenticado,
nunca do corpo do request.

Modelo: `profiles` (plano + dados corporais), `diets` (templates montados pelo
usuário, uma única ou até 7, uma por dia da semana),
`day_plans` (cópia materializada e ajustável do dia, onde as substituições
vivem) e `substitution_logs` (auditoria). A dieta NÃO é provisionada
automaticamente: usuário novo começa vazio e monta a própria dieta.
"""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from backend.app.auth import CurrentUser
from backend.app import supabase_client

# "Dia" pro usuário é o dia civil no Brasil, não UTC (o servidor roda em UTC
# na VPS): sem isso, o dia viraria às 21h de Brasília (meia-noite UTC), não
# à meia-noite real, confundindo streak, limite diário do Noo e o reset da
# dieta do dia. TODO: quando o app tiver uso relevante fora do Brasil, trocar
# por um fuso por usuário (profile.country); hoje a TACO em si só cobre o
# Brasil, então um fuso fixo é a base certa.
_TZ = ZoneInfo("America/Sao_Paulo")

# E o dia vira às 3h, não à meia-noite: quem janta tarde (perto da meia-noite)
# ainda quer registrar um ajuste daquela refeição como parte do MESMO dia, não
# de um dia novo que mal começou.
_DAY_ROLLOVER_HOUR = 3


def _app_date(now: datetime) -> date:
    return (now - timedelta(hours=_DAY_ROLLOVER_HOUR)).date()

_PROFILE_FIELDS = "user_id,full_name,billing_cycle,country,sex,age,weight_kg,height_cm,activity_level,formula,target_calories,protein_pct,carbs_pct,fat_pct,macro_mode,protein_g_per_kg,fat_g_per_kg,ai_diet_generated_at"
_PREFERENCES_FIELDS = "user_id,allergies,dislikes,likes,pantry,notes,meal_count,meal_times,meal_names"
_DIET_FIELDS = "id,name,weekday,daily_calories,daily_protein_g,daily_carbs_g,daily_fat_g,meals,status,source_meals"
_ADMIN_DIET_FIELDS = _DIET_FIELDS + ",user_id,created_at"
_DAY_PLAN_FIELDS = (
    "id,diet_id,plan_date,name,daily_calories,daily_protein_g,daily_carbs_g,daily_fat_g,"
    "meals,previous_meals,original_meals,noo_messages_used,noo_reset_count,noo_already_eaten"
)
_CUSTOM_FOOD_FIELDS = "id,user_id,name,kcal_100g,protein_100g,carbs_100g,fat_100g,fiber_100g,sodium_100mg,portion_g,status,created_at"
_RECIPE_FIELDS = "id,user_id,name,ingredients,status,created_at"


def today_iso() -> str:
    return _app_date(datetime.now(_TZ)).isoformat()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def today_weekday() -> int:
    """0=segunda ... 6=domingo (convenção usada na coluna diets.weekday)."""
    return _app_date(datetime.now(_TZ)).weekday()


# ---------- profiles ----------

def get_profile(user: CurrentUser) -> dict | None:
    rows = supabase_client.select(
        "profiles",
        user.token,
        {"select": _PROFILE_FIELDS, "user_id": f"eq.{user.id}", "limit": "1"},
    )
    return rows[0] if rows else None


def upsert_profile(user: CurrentUser, patch: dict) -> dict:
    return supabase_client.upsert(
        "profiles",
        user.token,
        {"user_id": user.id, **patch},
        on_conflict="user_id",
    )


def delete_own_account(user: CurrentUser) -> None:
    """
    Apaga a conta inteira (direito de exclusão da LGPD): todas as tabelas com
    dado do usuário (profiles, diets, day_plans, preferences, custom_foods,
    recipes, noo_messages, substitution_logs) e o próprio login (auth.users).
    Função SECURITY DEFINER (migration add_delete_own_account_function): só
    apaga o UID de quem chama (`auth.uid()`, do token repassado), nunca
    recebe um user_id do corpo do request.
    """
    supabase_client.rpc("delete_own_account", user.token, {})


# ---------- preferences ----------

def get_preferences(user: CurrentUser) -> dict | None:
    rows = supabase_client.select(
        "preferences",
        user.token,
        {"select": _PREFERENCES_FIELDS, "user_id": f"eq.{user.id}", "limit": "1"},
    )
    return rows[0] if rows else None


def upsert_preferences(user: CurrentUser, patch: dict) -> dict:
    return supabase_client.upsert(
        "preferences",
        user.token,
        {"user_id": user.id, **patch},
        on_conflict="user_id",
    )


# ---------- diets ----------

def list_diets(user: CurrentUser) -> list[dict]:
    # "approved" só, uma dieta gerada por IA aguardando revisão (ver
    # insert_pending_diet) nunca aparece como "a dieta do usuário" enquanto
    # não passa pela fila em /aprovar.
    return supabase_client.select(
        "diets",
        user.token,
        {"select": _DIET_FIELDS, "user_id": f"eq.{user.id}", "status": "eq.approved", "order": "weekday.asc.nullsfirst"},
    )


def get_diet_by_slot(user: CurrentUser, weekday: int | None) -> dict | None:
    # `order` + `limit=1` é necessário mesmo esperando 1 dieta por slot: sem
    # ORDER BY, um LIMIT 1 com mais de uma linha batendo o filtro (ex: uma
    # duplicata que sobrou de uma corrida entre saves concorrentes) devolve
    # QUALQUER uma das linhas, sem garantia nenhuma, podendo trazer uma
    # dieta velha de volta depois da pessoa já ter salvo uma nova. Mais
    # recente primeiro cobre o caso normal (nunca há duplicata) sem mudar
    # nada, e dá um resultado previsível (a mais recente) quando há.
    params = {
        "select": _DIET_FIELDS, "user_id": f"eq.{user.id}", "status": "eq.approved",
        "order": "created_at.desc", "limit": "1",
    }
    params["weekday"] = "is.null" if weekday is None else f"eq.{weekday}"
    rows = supabase_client.select("diets", user.token, params)
    return rows[0] if rows else None


def has_pending_diet(user: CurrentUser) -> bool:
    """Há dieta gerada por IA aguardando revisão? O usuário não consegue ler a
    linha (RLS), só saber que ela existe."""
    return bool(supabase_client.rpc("has_pending_diet", user.token, {}))


def insert_pending_diet(user: CurrentUser, payload: dict) -> None:
    """
    Insere uma dieta gerada por IA aguardando revisão (weekday=None,
    status=pending_review), SEM o upsert-por-slot de `save_diet`: não pode
    sobrescrever a dieta aprovada que já existe nesse slot enquanto a
    revisão não termina, as duas coexistem até a aprovação substituir a
    antiga (ver admin_approve_diet). O banco só aceita uma geração por conta
    e marca `ai_diet_generated_at` junto.
    """
    supabase_client.insert(
        "diets",
        user.token,
        {"user_id": user.id, "weekday": None, "status": "pending_review", **payload},
        returning=False,
    )


def save_diet(user: CurrentUser, weekday: int | None, payload: dict) -> dict:
    """Cria ou substitui a dieta do slot (base ou dia da semana)."""
    existing = get_diet_by_slot(user, weekday)
    if existing:
        return supabase_client.update(
            "diets",
            user.token,
            {"id": f"eq.{existing['id']}", "user_id": f"eq.{user.id}"},
            payload,
        )
    return supabase_client.insert(
        "diets",
        user.token,
        {"user_id": user.id, "weekday": weekday, **payload},
    )


def delete_diet(user: CurrentUser, diet_id: str) -> None:
    supabase_client.delete(
        "diets",
        user.token,
        {"id": f"eq.{diet_id}", "user_id": f"eq.{user.id}"},
    )


def delete_all_diets(user: CurrentUser) -> None:
    """Apaga todas as dietas do usuário (todos os slots, base e dias da semana),
    inclusive uma geração ainda em revisão, que o RLS não deixa apagar direto."""
    supabase_client.rpc("delete_all_my_diets", user.token, {})


def get_diet(user: CurrentUser, diet_id: str) -> dict | None:
    rows = supabase_client.select(
        "diets", user.token,
        {"select": _DIET_FIELDS, "id": f"eq.{diet_id}", "user_id": f"eq.{user.id}", "limit": "1"},
    )
    return rows[0] if rows else None


def restore_diet(user: CurrentUser, diet_id: str, meals: list[dict], totals: dict) -> dict:
    """
    Devolve a dieta à versão que o Nootr entregou (`source_meals`, gravado na
    aprovação, ver admin_approve_diet). `source_meals` NÃO é apagado: o
    usuário pode editar de novo e restaurar de novo quantas vezes quiser.
    """
    return supabase_client.update(
        "diets",
        user.token,
        {"id": f"eq.{diet_id}", "user_id": f"eq.{user.id}"},
        {
            "meals": meals,
            "daily_calories": round(totals["calories"]),
            "daily_protein_g": round(totals["protein_g"]),
            "daily_carbs_g": round(totals["carbs_g"]),
            "daily_fat_g": round(totals["fat_g"]),
        },
    )


def diet_for_today(user: CurrentUser) -> dict | None:
    """Dieta do dia da semana atual, com fallback para a única."""
    diet = get_diet_by_slot(user, today_weekday())
    if diet:
        return diet
    return get_diet_by_slot(user, None)


# ---------- day plans ----------

def get_day_plan(user: CurrentUser, plan_date: str | None = None) -> dict | None:
    plan_date = plan_date or today_iso()
    rows = supabase_client.select(
        "day_plans",
        user.token,
        {"select": _DAY_PLAN_FIELDS, "user_id": f"eq.{user.id}", "plan_date": f"eq.{plan_date}", "limit": "1"},
    )
    return rows[0] if rows else None


def get_or_create_day_plan(user: CurrentUser, plan_date: str | None = None) -> dict | None:
    """
    Plano do dia (materializado). Na primeira consulta do dia, cria uma cópia
    da dieta aplicável (dia da semana → base). Devolve None se o usuário ainda
    não montou nenhuma dieta, o chamador decide o estado vazio.
    """
    plan_date = plan_date or today_iso()
    existing = get_day_plan(user, plan_date)
    # Sem `diet_id` a cópia está velha (ver mark_day_plan_stale, e o banco
    # também solta o vínculo quando a dieta é apagada).
    stale = existing is not None and "diet_id" in existing and existing["diet_id"] is None
    if existing and not stale:
        return existing

    diet = diet_for_today(user)
    if diet is None:
        return existing

    if existing:
        return _refresh_day_plan(user, existing, diet)

    try:
        return supabase_client.insert(
            "day_plans",
            user.token,
            {
                "user_id": user.id,
                "plan_date": plan_date,
                **_day_plan_copy(diet),
            },
        )
    except supabase_client.SupabaseError as exc:
        # Corrida entre requisições concorrentes na primeira consulta do dia
        # (ex: a página abre e dispara /diets/today e /noo juntas): as duas
        # veem "não existe ainda" no SELECT acima antes de qualquer uma
        # commitar o INSERT, a segunda perde pra constraint única
        # (day_plans_user_id_plan_date_key, código Postgres 23505) e recebia
        # esse erro cru em vez do dia normal. Quem perdeu só busca de novo o
        # que a outra já criou, em vez de propagar o 409.
        if exc.status_code == 409 and "23505" in exc.detail:
            return get_day_plan(user, plan_date)
        raise


def _day_plan_copy(diet: dict) -> dict:
    """O que o plano do dia copia da dieta."""
    return {
        "diet_id": diet["id"],
        "name": diet["name"],
        "daily_calories": diet["daily_calories"],
        "daily_protein_g": diet["daily_protein_g"],
        "daily_carbs_g": diet["daily_carbs_g"],
        "daily_fat_g": diet["daily_fat_g"],
        "meals": diet["meals"],
        # Porção original de cada alimento no dia, nunca reescrita depois
        # (ver diet_engine._cap_total_growth): sem isso, o teto de
        # crescimento de porção comparava contra o estado da ÚLTIMA
        # mensagem/ajuste, e sucessivos ajustes no mesmo dia inflavam um
        # alimento bem além do razoável mesmo cada um respeitando o teto.
        "original_meals": diet["meals"],
    }


def mark_day_plan_stale(user: CurrentUser, plan_date: str) -> None:
    """
    A dieta que vale no dia mudou. Em vez de apagar o plano do dia (o que zerava
    o contador de mensagens do Noo e apagava o histórico de substituições, preso
    a ele em cascata), só solta o vínculo: a próxima leitura copia a dieta nova
    pra mesma linha.
    """
    existing = get_day_plan(user, plan_date)
    if existing is None:
        return
    supabase_client.update(
        "day_plans",
        user.token,
        {"id": f"eq.{existing['id']}", "user_id": f"eq.{user.id}"},
        {"diet_id": None, "previous_meals": None},
    )


def _refresh_day_plan(user: CurrentUser, stale: dict, diet: dict) -> dict:
    """Copia a dieta atual pro plano do dia, preservando os contadores do Noo."""
    eaten = stale.get("noo_already_eaten")
    if eaten is not None:
        # Os ids são pela posição da refeição, que pode ter mudado: casa pelo nome.
        names = {m.get("name") for m in stale.get("meals") or [] if m.get("id") in eaten}
        eaten = [m["id"] for m in diet["meals"] if m.get("name") in names]
    return supabase_client.update(
        "day_plans",
        user.token,
        {"id": f"eq.{stale['id']}", "user_id": f"eq.{user.id}"},
        {**_day_plan_copy(diet), "previous_meals": None, "noo_already_eaten": eaten},
    )


def day_plan_dates(user: CurrentUser, since: str) -> list[str]:
    """
    Datas (ISO) em que o usuário teve plano do dia materializado a partir de
    `since`. O plano nasce na primeira vez que a pessoa abre a dieta do dia
    (ver get_or_create_day_plan), então cada data aqui é um dia em que ela
    de fato usou o app, que é o sinal da sequência de check-in.
    """
    rows = supabase_client.select(
        "day_plans",
        user.token,
        {"select": "plan_date", "user_id": f"eq.{user.id}",
         "plan_date": f"gte.{since}", "order": "plan_date.desc"},
    )
    return [r["plan_date"] for r in rows if r.get("plan_date")]


def update_day_plan_meals(
    user: CurrentUser, day_plan_id: str, meals: list[dict], previous_meals: list[dict] | None = None,
) -> dict:
    """
    Grava o plano do dia ajustado. `previous_meals` guarda como o dia estava
    ANTES deste ajuste, o que habilita o "desfazer" (ver undo_day_plan): é um
    passo só, pra corrigir um registro que saiu errado, não um histórico.
    """
    payload: dict = {"meals": meals}
    if previous_meals is not None:
        payload["previous_meals"] = previous_meals
    return supabase_client.update(
        "day_plans",
        user.token,
        {"id": f"eq.{day_plan_id}", "user_id": f"eq.{user.id}"},
        payload,
    )


def undo_day_plan(user: CurrentUser, day_plan_id: str, previous_meals: list[dict]) -> dict:
    """
    Volta o plano do dia pro estado anterior ao último ajuste e limpa o
    snapshot, então o desfazer não se acumula: depois de desfazer uma vez não
    há mais o que desfazer até o próximo ajuste.
    """
    return supabase_client.update(
        "day_plans",
        user.token,
        {"id": f"eq.{day_plan_id}", "user_id": f"eq.{user.id}"},
        {"meals": previous_meals, "previous_meals": None},
    )


# ---------- custom foods (alimentos adicionados manualmente pelo usuário) ----------
# Ficam permanentes na conta do usuário (reaproveitáveis em qualquer refeição/dieta,
# via busca) e nascem "pending", revisão manual decide se entram na TACO geral
# (ver taco_extra.csv). O usuário já pode usar o próprio item livremente enquanto
# aguarda: o status é só informativo pra ele, não bloqueia nada.

def list_custom_foods(user: CurrentUser) -> list[dict]:
    return supabase_client.select(
        "custom_foods",
        user.token,
        {"select": _CUSTOM_FOOD_FIELDS, "user_id": f"eq.{user.id}", "order": "created_at.desc"},
    )


def search_custom_foods(user: CurrentUser, query: str, limit: int = 8) -> list[dict]:
    escaped = query.replace(",", " ").replace("*", " ")
    return supabase_client.select(
        "custom_foods",
        user.token,
        {
            "select": _CUSTOM_FOOD_FIELDS,
            "user_id": f"eq.{user.id}",
            "name": f"ilike.*{escaped}*",
            "limit": str(limit),
        },
    )


def insert_custom_food(user: CurrentUser, payload: dict) -> dict:
    return supabase_client.insert(
        "custom_foods",
        user.token,
        {"user_id": user.id, "status": "pending", **payload},
    )


def update_custom_food(user: CurrentUser, food_id: str, payload: dict) -> dict | None:
    """
    Edita um alimento do próprio usuário. Volta pra "pending": um alimento já
    aprovado é visível pra todos, então o conteúdo novo precisa de nova
    revisão. Devolve None se o alimento não existe ou não é dele.
    """
    try:
        return supabase_client.update(
            "custom_foods",
            user.token,
            {"id": f"eq.{food_id}", "user_id": f"eq.{user.id}"},
            {**payload, "status": "pending"},
        )
    except IndexError:
        return None


def delete_custom_food(user: CurrentUser, food_id: str) -> None:
    supabase_client.delete(
        "custom_foods",
        user.token,
        {"id": f"eq.{food_id}", "user_id": f"eq.{user.id}"},
    )


def search_global_custom_foods(user: CurrentUser, query: str, limit: int = 8) -> list[dict]:
    """
    Alimentos customizados aprovados de OUTROS usuários, a policy RLS
    "custom_foods_select_approved_global" libera a leitura cross-user só pra
    linhas com status=approved (ver list_global_recipes acima pro mesmo padrão).
    """
    escaped = query.replace(",", " ").replace("*", " ")
    return supabase_client.select(
        "custom_foods",
        user.token,
        {
            "select": _CUSTOM_FOOD_FIELDS,
            "status": "eq.approved",
            "user_id": f"neq.{user.id}",
            "name": f"ilike.*{escaped}*",
            "limit": str(limit),
        },
    )


# ---------- receitas (pratos compostos salvos pelo usuário) ----------
# Pratos que a pessoa monta manualmente e salva pra reaproveitar depois (ver
# /receitas), nascem `pending` até um admin aprovar (ver routes/nootr/admin.py
# e /aprovar) pra virarem visíveis pra outros usuários também.

def list_recipes(user: CurrentUser) -> list[dict]:
    return supabase_client.select(
        "recipes",
        user.token,
        {"select": _RECIPE_FIELDS, "user_id": f"eq.{user.id}", "order": "created_at.desc"},
    )


def insert_recipe(user: CurrentUser, name: str, ingredients: list[dict]) -> dict:
    return supabase_client.insert(
        "recipes",
        user.token,
        # Nasce "pending", só aparece pra outros usuários depois de aprovada
        # em /aprovar (ver routes/nootr/admin.py), mesmo padrão de custom_foods.
        {"user_id": user.id, "name": name, "ingredients": ingredients, "status": "pending"},
    )


def update_recipe(user: CurrentUser, recipe_id: str, name: str, ingredients: list[dict]) -> dict | None:
    """Edita uma receita própria. Volta pra "pending" (ver update_custom_food).
    Devolve None se a receita não existe ou não é do usuário."""
    try:
        return supabase_client.update(
            "recipes",
            user.token,
            {"id": f"eq.{recipe_id}", "user_id": f"eq.{user.id}"},
            {"name": name, "ingredients": ingredients, "status": "pending"},
        )
    except IndexError:
        return None


def delete_recipe(user: CurrentUser, recipe_id: str) -> None:
    supabase_client.delete(
        "recipes",
        user.token,
        {"id": f"eq.{recipe_id}", "user_id": f"eq.{user.id}"},
    )


def list_global_recipes(user: CurrentUser) -> list[dict]:
    """
    Receitas aprovadas de QUALQUER usuário (exceto as próprias, já listadas
    separadamente em list_recipes), a policy RLS "recipes_select_approved_global"
    libera a leitura cross-user só pra linhas com status=approved.
    """
    return supabase_client.select(
        "recipes",
        user.token,
        {
            "select": _RECIPE_FIELDS,
            "status": "eq.approved",
            "user_id": f"neq.{user.id}",
            "order": "created_at.desc",
        },
    )


# ---------- feedback ("Fale com a gente") ----------

def insert_feedback(user: CurrentUser, kind: str, message: str) -> None:
    supabase_client.insert(
        "feedback", user.token, {"user_id": user.id, "kind": kind, "message": message}, returning=False
    )


# ---------- admin (fila de aprovação global, ver routes/nootr/admin.py) ----------
# Sem filtro de user_id no select/update: a policy RLS "*_admin_all" (liberada
# só quando auth.email() é o email fixo do admin) é quem garante o acesso
# cross-user, não o código Python, o backend continua nunca usando a
# service key (repassa o token do próprio admin, como em qualquer outra rota).

def admin_emails_for(admin: CurrentUser, user_ids: list[str]) -> dict[str, str]:
    """
    Mapa user_id -> email pra exibir na fila de aprovação (ver
    app/aprovar/page.tsx), em vez do uuid puro. Usa a função
    `admin_user_emails` (migration replace_admin_user_emails_view_with_function),
    SECURITY DEFINER com search_path fixo, só devolve linhas quando quem
    consulta é o próprio admin (mesmo gate auth.email() das policies
    *_admin_all), nunca a service key. Antes era uma VIEW sobre auth.users
    (sinalizada pelos advisors do Supabase como "Security Definer View" e
    "Exposed Auth Users"), uma função com grants restritos a `authenticated`
    e sem acesso de anon é o padrão recomendado pra esse tipo de leitura.
    """
    ids = sorted({uid for uid in user_ids if uid})
    if not ids:
        return {}
    rows = supabase_client.rpc("admin_user_emails", admin.token, {"ids": ids})
    return {r["user_id"]: r["email"] for r in rows}


def admin_get_profile(admin: CurrentUser, user_id: str) -> dict | None:
    """
    Perfil de qualquer usuário, usado só pelo "Refazer" da dieta pendente (ver
    admin.py regenerate_pending_diet), depende da policy SELECT-only
    `profiles_admin_select` (migration add_admin_select_profiles_preferences),
    o admin nunca precisa escrever no perfil de outra pessoa.
    """
    rows = supabase_client.select(
        "profiles", admin.token, {"select": _PROFILE_FIELDS, "user_id": f"eq.{user_id}", "limit": "1"},
    )
    return rows[0] if rows else None


def admin_get_preferences(admin: CurrentUser, user_id: str) -> dict | None:
    """Preferências de qualquer usuário, mesmo uso/policy que admin_get_profile acima."""
    rows = supabase_client.select(
        "preferences", admin.token, {"select": _PREFERENCES_FIELDS, "user_id": f"eq.{user_id}", "limit": "1"},
    )
    return rows[0] if rows else None


def admin_list_feedback(admin: CurrentUser) -> list[dict]:
    """Os 100 mais recentes, de todo mundo (policy feedback_select)."""
    return supabase_client.select(
        "feedback",
        admin.token,
        {"select": "id,user_id,kind,message,created_at", "order": "created_at.desc", "limit": "100"},
    )


def admin_delete_feedback(admin: CurrentUser, feedback_id: str) -> None:
    supabase_client.delete("feedback", admin.token, {"id": f"eq.{feedback_id}"})


def admin_list_pending_recipes(admin: CurrentUser) -> list[dict]:
    return supabase_client.select(
        "recipes",
        admin.token,
        {"select": _RECIPE_FIELDS, "status": "eq.pending", "order": "created_at.desc"},
    )


def admin_update_recipe_status(admin: CurrentUser, recipe_id: str, status: str) -> dict:
    return supabase_client.update(
        "recipes", admin.token, {"id": f"eq.{recipe_id}"}, {"status": status},
    )


def admin_list_pending_custom_foods(admin: CurrentUser) -> list[dict]:
    return supabase_client.select(
        "custom_foods",
        admin.token,
        {"select": _CUSTOM_FOOD_FIELDS, "status": "eq.pending", "order": "created_at.desc"},
    )


def admin_update_custom_food_status(admin: CurrentUser, food_id: str, status: str) -> dict:
    return supabase_client.update(
        "custom_foods", admin.token, {"id": f"eq.{food_id}"}, {"status": status},
    )


def admin_list_pending_diets(admin: CurrentUser) -> list[dict]:
    return supabase_client.select(
        "diets",
        admin.token,
        {"select": _ADMIN_DIET_FIELDS, "status": "eq.pending_review", "order": "created_at.asc"},
    )


def admin_get_diet(admin: CurrentUser, diet_id: str) -> dict | None:
    rows = supabase_client.select(
        "diets", admin.token, {"select": _ADMIN_DIET_FIELDS, "id": f"eq.{diet_id}", "limit": "1"},
    )
    return rows[0] if rows else None


def admin_update_diet_meals(admin: CurrentUser, diet_id: str, meals: list[dict], totals: dict) -> dict:
    return supabase_client.update(
        "diets", admin.token, {"id": f"eq.{diet_id}"},
        {
            "meals": meals,
            "daily_calories": round(totals["calories"]),
            "daily_protein_g": round(totals["protein_g"]),
            "daily_carbs_g": round(totals["carbs_g"]),
            "daily_fat_g": round(totals["fat_g"]),
        },
    )


def admin_approve_diet(admin: CurrentUser, diet_id: str) -> dict | None:
    """
    Aprova a dieta pendente e promove ela a "a" dieta ativa do slot, remove
    qualquer outra dieta aprovada que já ocupasse o mesmo slot (user_id +
    weekday) pra não haver ambiguidade sobre qual vale (ver insert_pending_diet:
    a pendente nasce numa linha própria, sem sobrescrever a aprovada antiga).

    Devolve None se a dieta não existe, pra rota responder 404 em vez de
    fingir sucesso (o frontend tira o item da fila ao receber 200).
    """
    diet = admin_get_diet(admin, diet_id)
    if diet is None:
        return None
    weekday_filter = "is.null" if diet.get("weekday") is None else f"eq.{diet['weekday']}"
    supabase_client.delete(
        "diets", admin.token,
        {"user_id": f"eq.{diet['user_id']}", "weekday": weekday_filter, "status": "eq.approved"},
    )
    # Guarda a versão entregue como `source_meals`: o usuário edita `meals`
    # à vontade depois e continua podendo voltar pra essa (ver restore_diet).
    return supabase_client.update(
        "diets", admin.token, {"id": f"eq.{diet_id}"},
        {"status": "approved", "source_meals": diet["meals"]},
    )


def admin_reject_diet(admin: CurrentUser, diet_id: str) -> None:
    supabase_client.delete("diets", admin.token, {"id": f"eq.{diet_id}"})


def insert_substitution_log(user: CurrentUser, day_plan_id: str, plan_date: str, payload: dict) -> dict:
    return supabase_client.insert(
        "substitution_logs",
        user.token,
        {
            "user_id": user.id,
            "day_plan_id": day_plan_id,
            "plan_date": plan_date,
            "action": payload["action"],
            "description": payload["description"],
            "meal_id": payload.get("meal_id"),
            "matched_food": payload.get("matched_food"),
            "match_confidence": payload.get("match_confidence"),
            "delta_calories": payload.get("delta_calories"),
            "remaining_calories": payload.get("remaining_calories"),
            "remaining_protein_g": payload.get("remaining_protein_g"),
        },
    )


# ---------- buscas de IA em "Outras opções" ----------

def list_ai_searches(user: CurrentUser, plan_date: str) -> list[dict]:
    """Buscas já feitas no dia, em ordem. A tabela só aceita inserir e ler, então
    o limite não pode ser zerado."""
    return supabase_client.select(
        "ai_search_logs",
        user.token,
        {"select": "food_key,results", "user_id": f"eq.{user.id}",
         "plan_date": f"eq.{plan_date}", "order": "created_at.asc"},
    )


def insert_ai_search(user: CurrentUser, plan_date: str, food_key: str, results: list[dict]) -> None:
    supabase_client.insert(
        "ai_search_logs",
        user.token,
        {"user_id": user.id, "plan_date": plan_date, "food_key": food_key, "results": results},
    )


# ---------- Noo (chat) ----------

_NOO_FIELDS = "id,role,text,changes,audio,created_at"


def record_ai_use(user: CurrentUser, day_plan_id: str, uses: int) -> dict:
    """
    Grava quantos usos de IA o dia já gastou (Noo e ajustes manuais, ver
    services/limits.DAILY_AI_USES). Guardado em
    `day_plans.noo_messages_used`, não contado a partir das linhas de
    `noo_messages`, porque "Reiniciar Noo" (ver reset_day_plan) limpa a
    conversa visível mas NÃO pode devolver mensagens já gastas, senão
    reiniciar viraria um jeito de furar o limite diário.
    """
    return supabase_client.update(
        "day_plans",
        user.token,
        {"id": f"eq.{day_plan_id}", "user_id": f"eq.{user.id}"},
        {"noo_messages_used": uses},
    )


def reset_day_plan(user: CurrentUser, day_plan_id: str, original_meals: list[dict], reset_count: int) -> dict:
    """
    "Reiniciar Noo": volta o dia pra porção ORIGINAL (antes de qualquer ajuste
    hoje, ver `original_meals`) e limpa o snapshot de desfazer (não há mais
    "último ajuste" pra desfazer depois de um reset completo). `reset_count`
    é o número de vezes que a pessoa já reiniciou hoje, usado só pra calcular
    o bônus de mensagens (ver limits.NOO_RESET_BONUS_CAP), não afeta
    `noo_messages_used`. Também zera `noo_already_eaten` pra `None`: a
    conversa recomeça do zero, então o Noo pergunta de novo quais refeições
    já rolaram hoje (ver routes/nootr/noo.py, checklist inicial).
    """
    return supabase_client.update(
        "day_plans",
        user.token,
        {"id": f"eq.{day_plan_id}", "user_id": f"eq.{user.id}"},
        {
            "meals": original_meals, "previous_meals": None, "noo_reset_count": reset_count,
            "noo_already_eaten": None,
        },
    )


def update_noo_already_eaten(user: CurrentUser, day_plan_id: str, meal_ids: list[str]) -> dict:
    """
    Grava quais refeições do dia a pessoa já confirmou ter comido (checklist
    inicial do Noo, ver routes/nootr/noo.py). Guardado à parte da conversa em
    si (`noo_messages`), porque precisa sobreviver mesmo se a pessoa reabrir
    o Noo mais tarde no mesmo dia sem ter mandado nenhuma mensagem ainda
    (`[]` nesta coluna já significa "perguntado, nada marcado", diferente de
    `None` = "ainda não perguntado", ver a migração da coluna).
    """
    return supabase_client.update(
        "day_plans",
        user.token,
        {"id": f"eq.{day_plan_id}", "user_id": f"eq.{user.id}"},
        {"noo_already_eaten": meal_ids},
    )


def list_noo_messages_today(user: CurrentUser) -> list[dict]:
    """Conversa do dia, em ordem cronológica (o chat reabre onde parou)."""
    return supabase_client.select(
        "noo_messages",
        user.token,
        {"select": _NOO_FIELDS, "user_id": f"eq.{user.id}",
         "msg_date": f"eq.{today_iso()}", "order": "created_at.asc"},
    )


def insert_noo_message(
    user: CurrentUser, role: str, text: str, changes: list | None = None,
    audio: str | None = None,
) -> dict:
    """`audio`: data URL base64 do audio falado, so nas mensagens que vieram
    por voz (ver POST /nootr/noo/audio), pra pessoa reouvir na conversa. A
    limpeza agendada no banco (job apagar-conversas-noo) apaga mensagens e
    audios com mais de 48h."""
    return supabase_client.insert(
        "noo_messages",
        user.token,
        {"user_id": user.id, "msg_date": today_iso(), "role": role, "text": text,
         "changes": changes, "audio": audio},
    )


def delete_noo_messages_today(user: CurrentUser) -> None:
    """Limpa a conversa do dia. O limite diário NÃO é devolvido: ele conta
    chamadas de IA já feitas, não mensagens visíveis na tela."""
    supabase_client.delete(
        "noo_messages",
        user.token,
        {"user_id": f"eq.{user.id}", "msg_date": f"eq.{today_iso()}"},
    )
