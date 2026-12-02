-- Endurecimento de seguranca do banco do Nootr.
--
-- Premissa: o backend grava com o token do PROPRIO usuario (nunca a service
-- key). Logo, tudo que o app consegue gravar o usuario tambem consegue gravar
-- direto pela API do Supabase. Por isso as regras vivem aqui, no banco.

-- ============ quem e admin (por id, nao por e-mail) ============
create schema if not exists private;
revoke all on schema private from public, anon;
grant usage on schema private to authenticated, service_role;

create table if not exists private.admins (
  user_id uuid primary key references auth.users(id) on delete cascade
);
alter table private.admins enable row level security;
revoke all on private.admins from public, anon, authenticated;

insert into private.admins (user_id)
select id from auth.users where email = 'contatonutrirbrasil@gmail.com'
on conflict do nothing;

create or replace function private.is_admin() returns boolean
language sql stable security definer set search_path = ''
as $$ select exists (select 1 from private.admins where user_id = (select auth.uid())) $$;
revoke all on function private.is_admin() from public, anon;
grant execute on function private.is_admin() to authenticated, service_role;

-- Verdadeiro so pra usuario comum (SQL interno, jobs e admin passam direto).
create or replace function private.is_end_user() returns boolean
language sql stable set search_path = ''
as $$ select (select auth.uid()) is not null and not private.is_admin() $$;
revoke all on function private.is_end_user() from public, anon;
grant execute on function private.is_end_user() to authenticated, service_role;

create or replace function public.admin_user_emails(ids uuid[])
returns table(user_id uuid, email text)
language sql security definer set search_path = ''
as $$
  select id, email from auth.users
  where private.is_admin() and id = any(ids);
$$;

-- ============ nova tabela: buscas de IA em "Outras opcoes" ============
create table if not exists public.ai_search_logs (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  plan_date date not null,
  food_key text not null check (char_length(food_key) between 1 and 120),
  results jsonb not null default '[]'::jsonb
    check (jsonb_typeof(results) = 'array' and octet_length(results::text) <= 20000),
  created_at timestamptz not null default now()
);
create index if not exists ai_search_logs_user_date on public.ai_search_logs (user_id, plan_date);
alter table public.ai_search_logs enable row level security;

-- ============ privilegios: minimo necessario, nada pra anonimo ============
revoke all on all tables in schema public from anon, authenticated;
grant select, insert, update         on public.profiles          to authenticated;
grant select, insert, update         on public.preferences       to authenticated;
grant select, insert, update, delete on public.diets             to authenticated;
grant select, insert, update         on public.day_plans         to authenticated;
grant select, insert                 on public.substitution_logs to authenticated;
grant select, insert, delete         on public.noo_messages      to authenticated;
grant select, insert, update, delete on public.custom_foods      to authenticated;
grant select, insert, update, delete on public.recipes           to authenticated;
grant select, insert                 on public.ai_search_logs    to authenticated;

alter default privileges in schema public revoke all on tables from anon, authenticated;
alter default privileges in schema public revoke execute on functions from anon, authenticated;

-- ============ policies (recriadas do zero, so para logados) ============
do $$
declare r record;
begin
  for r in select policyname, tablename from pg_policies where schemaname = 'public' loop
    execute format('drop policy %I on public.%I', r.policyname, r.tablename);
  end loop;
end $$;

create policy profiles_select on public.profiles for select to authenticated
  using (user_id = (select auth.uid()) or (select private.is_admin()));
create policy profiles_insert on public.profiles for insert to authenticated
  with check (user_id = (select auth.uid()));
create policy profiles_update on public.profiles for update to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));

create policy preferences_select on public.preferences for select to authenticated
  using (user_id = (select auth.uid()) or (select private.is_admin()));
create policy preferences_insert on public.preferences for insert to authenticated
  with check (user_id = (select auth.uid()));
create policy preferences_update on public.preferences for update to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));

-- Dieta aguardando revisao nao e visivel nem alteravel pelo proprio usuario.
create policy diets_select on public.diets for select to authenticated
  using ((user_id = (select auth.uid()) and status = 'approved') or (select private.is_admin()));
create policy diets_insert on public.diets for insert to authenticated
  with check (user_id = (select auth.uid()) or (select private.is_admin()));
create policy diets_update on public.diets for update to authenticated
  using ((user_id = (select auth.uid()) and status = 'approved') or (select private.is_admin()))
  with check ((user_id = (select auth.uid()) and status = 'approved') or (select private.is_admin()));
create policy diets_delete on public.diets for delete to authenticated
  using ((user_id = (select auth.uid()) and status = 'approved') or (select private.is_admin()));

create policy day_plans_select on public.day_plans for select to authenticated
  using (user_id = (select auth.uid()));
create policy day_plans_insert on public.day_plans for insert to authenticated
  with check (user_id = (select auth.uid()));
create policy day_plans_update on public.day_plans for update to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));

create policy substitution_logs_select on public.substitution_logs for select to authenticated
  using (user_id = (select auth.uid()));
create policy substitution_logs_insert on public.substitution_logs for insert to authenticated
  with check (user_id = (select auth.uid()));

create policy noo_messages_select on public.noo_messages for select to authenticated
  using (user_id = (select auth.uid()));
create policy noo_messages_insert on public.noo_messages for insert to authenticated
  with check (user_id = (select auth.uid()));
create policy noo_messages_delete on public.noo_messages for delete to authenticated
  using (user_id = (select auth.uid()));

create policy ai_search_logs_select on public.ai_search_logs for select to authenticated
  using (user_id = (select auth.uid()));
create policy ai_search_logs_insert on public.ai_search_logs for insert to authenticated
  with check (user_id = (select auth.uid()));

create policy custom_foods_select on public.custom_foods for select to authenticated
  using (user_id = (select auth.uid()) or status = 'approved' or (select private.is_admin()));
create policy custom_foods_insert on public.custom_foods for insert to authenticated
  with check (user_id = (select auth.uid()) or (select private.is_admin()));
create policy custom_foods_update on public.custom_foods for update to authenticated
  using (user_id = (select auth.uid()) or (select private.is_admin()))
  with check (user_id = (select auth.uid()) or (select private.is_admin()));
create policy custom_foods_delete on public.custom_foods for delete to authenticated
  using (user_id = (select auth.uid()) or (select private.is_admin()));

create policy recipes_select on public.recipes for select to authenticated
  using (user_id = (select auth.uid()) or status = 'approved' or (select private.is_admin()));
create policy recipes_insert on public.recipes for insert to authenticated
  with check (user_id = (select auth.uid()) or (select private.is_admin()));
create policy recipes_update on public.recipes for update to authenticated
  using (user_id = (select auth.uid()) or (select private.is_admin()))
  with check (user_id = (select auth.uid()) or (select private.is_admin()));
create policy recipes_delete on public.recipes for delete to authenticated
  using (user_id = (select auth.uid()) or (select private.is_admin()));

-- ============ regras que a policy sozinha nao expressa ============

-- Alimentos e receitas: so o admin aprova. Qualquer gravacao do usuario volta
-- pra "pending". Tetos generosos contra inundacao da fila de revisao.
create or replace function private.guard_shared_content() returns trigger
language plpgsql set search_path = ''
as $$
declare total int;
begin
  if not private.is_end_user() then return new; end if;
  new.status := 'pending';
  if tg_op = 'UPDATE' then
    new.user_id := old.user_id;
    new.created_at := old.created_at;
    return new;
  end if;
  new.created_at := now();
  if tg_table_name = 'recipes' then
    select count(*) into total from public.recipes where user_id = new.user_id;
    if total >= 5 and not exists (
      select 1 from public.profiles where user_id = new.user_id and plan = 'pro'
    ) then
      raise exception 'limite de receitas do plano Basic' using errcode = '42501';
    end if;
    if total >= 200 then raise exception 'limite de receitas' using errcode = '42501'; end if;
  else
    select count(*) into total from public.custom_foods where user_id = new.user_id;
    if total >= 300 then raise exception 'limite de alimentos' using errcode = '42501'; end if;
  end if;
  return new;
end $$;

drop trigger if exists custom_foods_guard on public.custom_foods;
create trigger custom_foods_guard before insert or update on public.custom_foods
  for each row execute function private.guard_shared_content();
drop trigger if exists recipes_guard on public.recipes;
create trigger recipes_guard before insert or update on public.recipes
  for each row execute function private.guard_shared_content();

-- Dietas: status nao muda pela mao do usuario, a geracao gratuita e uma so e
-- dieta por dia da semana e do Pro.
create or replace function private.guard_diet() returns trigger
language plpgsql set search_path = ''
as $$
begin
  if not private.is_end_user() then return new; end if;
  if tg_op = 'UPDATE' then
    new.user_id := old.user_id;
    new.status := old.status;
    new.created_at := old.created_at;
    return new;
  end if;
  new.created_at := now();
  if new.status = 'pending_review' then
    update public.profiles set ai_diet_generated_at = now()
      where user_id = new.user_id and plan = 'pro' and ai_diet_generated_at is null;
    if not found then
      raise exception 'geracao de dieta indisponivel' using errcode = '42501';
    end if;
  elsif new.weekday is not null and not exists (
    select 1 from public.profiles where user_id = new.user_id and plan = 'pro'
  ) then
    raise exception 'dieta por dia da semana e do plano Pro' using errcode = '42501';
  end if;
  return new;
end $$;

drop trigger if exists diets_guard on public.diets;
create trigger diets_guard before insert or update on public.diets
  for each row execute function private.guard_diet();

-- Perfil: a marca de "ja usou a geracao gratuita" nao volta atras.
create or replace function private.guard_profile() returns trigger
language plpgsql set search_path = ''
as $$
begin
  if not private.is_end_user() then return new; end if;
  new.user_id := old.user_id;
  if old.ai_diet_generated_at is not null then
    new.ai_diet_generated_at := old.ai_diet_generated_at;
  end if;
  return new;
end $$;

drop trigger if exists profiles_guard on public.profiles;
create trigger profiles_guard before update on public.profiles
  for each row execute function private.guard_profile();

-- Plano do dia: contadores do Noo comecam em zero e so aumentam.
create or replace function private.guard_day_plan() returns trigger
language plpgsql set search_path = ''
as $$
begin
  if not private.is_end_user() then return new; end if;
  if tg_op = 'INSERT' then
    if new.plan_date < current_date - 2 or new.plan_date > current_date + 1 then
      raise exception 'data do plano fora do intervalo' using errcode = '42501';
    end if;
    new.noo_messages_used := 0;
    new.noo_reset_count := 0;
    new.created_at := now();
  else
    new.user_id := old.user_id;
    new.plan_date := old.plan_date;
    new.created_at := old.created_at;
    new.noo_messages_used := greatest(old.noo_messages_used, new.noo_messages_used);
    new.noo_reset_count := least(greatest(old.noo_reset_count, new.noo_reset_count), old.noo_reset_count + 1);
  end if;
  if new.diet_id is not null
     and (tg_op = 'INSERT' or new.diet_id is distinct from old.diet_id)
     and not exists (select 1 from public.diets where id = new.diet_id and user_id = new.user_id) then
    raise exception 'dieta invalida' using errcode = '42501';
  end if;
  return new;
end $$;

drop trigger if exists day_plans_guard on public.day_plans;
create trigger day_plans_guard before insert or update on public.day_plans
  for each row execute function private.guard_day_plan();

create or replace function private.guard_substitution_log() returns trigger
language plpgsql set search_path = ''
as $$
begin
  if not private.is_end_user() then return new; end if;
  select plan_date into new.plan_date from public.day_plans
    where id = new.day_plan_id and user_id = new.user_id;
  if not found then
    raise exception 'plano do dia invalido' using errcode = '42501';
  end if;
  new.created_at := now();
  return new;
end $$;

drop trigger if exists substitution_logs_guard on public.substitution_logs;
create trigger substitution_logs_guard before insert on public.substitution_logs
  for each row execute function private.guard_substitution_log();

-- Conversa do Noo e buscas de IA: a data de criacao e a do servidor (senao a
-- limpeza de 48h poderia ser burlada) e ha teto de linhas por dia.
create or replace function private.guard_noo_message() returns trigger
language plpgsql set search_path = ''
as $$
begin
  if not private.is_end_user() then return new; end if;
  if new.msg_date < current_date - 2 or new.msg_date > current_date + 1 then
    raise exception 'data da mensagem fora do intervalo' using errcode = '42501';
  end if;
  if (select count(*) from public.noo_messages
      where user_id = new.user_id and msg_date = new.msg_date) >= 200 then
    raise exception 'limite de mensagens do dia' using errcode = '42501';
  end if;
  new.created_at := now();
  return new;
end $$;

drop trigger if exists noo_messages_guard on public.noo_messages;
create trigger noo_messages_guard before insert on public.noo_messages
  for each row execute function private.guard_noo_message();

create or replace function private.guard_ai_search() returns trigger
language plpgsql set search_path = ''
as $$
begin
  if not private.is_end_user() then return new; end if;
  if new.plan_date < current_date - 2 or new.plan_date > current_date + 1 then
    raise exception 'data da busca fora do intervalo' using errcode = '42501';
  end if;
  if (select count(*) from public.ai_search_logs
      where user_id = new.user_id and plan_date = new.plan_date) >= 100 then
    raise exception 'limite de buscas do dia' using errcode = '42501';
  end if;
  new.created_at := now();
  return new;
end $$;

drop trigger if exists ai_search_logs_guard on public.ai_search_logs;
create trigger ai_search_logs_guard before insert on public.ai_search_logs
  for each row execute function private.guard_ai_search();

-- ============ funcoes usadas pelo backend ============
create or replace function public.has_pending_diet() returns boolean
language sql stable security definer set search_path = ''
as $$
  select exists (
    select 1 from public.diets where user_id = (select auth.uid()) and status = 'pending_review'
  )
$$;
revoke all on function public.has_pending_diet() from public, anon;
grant execute on function public.has_pending_diet() to authenticated;

-- Importar uma dieta substitui tudo, inclusive uma geracao ainda em revisao.
create or replace function public.delete_all_my_diets() returns void
language sql security definer set search_path = ''
as $$ delete from public.diets where user_id = (select auth.uid()) $$;
revoke all on function public.delete_all_my_diets() from public, anon;
grant execute on function public.delete_all_my_diets() to authenticated;

-- ============ indices: a dieta em revisao convive com a atual ============
drop index if exists public.diets_one_base_per_user;
create unique index diets_one_base_per_user on public.diets (user_id)
  where weekday is null and status = 'approved';
create unique index if not exists diets_one_pending_per_user on public.diets (user_id)
  where status = 'pending_review';

-- ============ limites de conteudo (tamanho = custo de IA e de banco) ============
alter table public.profiles
  add constraint profiles_text_limits check (
    (full_name is null or char_length(full_name) <= 120) and char_length(country) <= 2);

alter table public.preferences
  add constraint preferences_limits check (
    char_length(notes) <= 8000
    and cardinality(allergies) <= 200 and cardinality(dislikes) <= 200
    and cardinality(likes) <= 200 and cardinality(pantry) <= 200
    and octet_length(allergies::text) + octet_length(dislikes::text)
        + octet_length(likes::text) + octet_length(pantry::text) <= 40000
    and octet_length(meal_times::text) <= 500
    and meal_count between 1 and 12);

alter table public.diets
  add constraint diets_limits check (
    status in ('approved', 'pending_review')
    and char_length(name) <= 120
    and octet_length(meals::text) <= 300000
    and (source_meals is null or octet_length(source_meals::text) <= 300000)
    and daily_calories between 0 and 30000);

alter table public.day_plans
  add constraint day_plans_limits check (
    char_length(name) <= 120
    and octet_length(meals::text) <= 400000
    and (previous_meals is null or octet_length(previous_meals::text) <= 400000)
    and (original_meals is null or octet_length(original_meals::text) <= 400000)
    and (noo_already_eaten is null or octet_length(noo_already_eaten::text) <= 5000)
    and noo_messages_used >= 0 and noo_reset_count >= 0);

alter table public.noo_messages
  add constraint noo_messages_limits check (
    char_length(text) <= 8000
    and (audio is null or octet_length(audio) <= 6500000)
    and (changes is null or octet_length(changes::text) <= 300000));

alter table public.custom_foods
  add constraint custom_foods_limits check (
    char_length(name) between 1 and 120
    and kcal_100g between 0 and 900
    and protein_100g between 0 and 100 and carbs_100g between 0 and 100 and fat_100g between 0 and 100
    and (fiber_100g is null or fiber_100g between 0 and 100)
    and (sodium_100mg is null or sodium_100mg between 0 and 30000));

alter table public.recipes
  add constraint recipes_limits check (
    char_length(name) between 1 and 80
    and case when jsonb_typeof(ingredients) = 'array'
             then jsonb_array_length(ingredients) between 1 and 20 else false end
    and octet_length(ingredients::text) <= 100000);

alter table public.substitution_logs
  add constraint substitution_logs_limits check (
    char_length(description) <= 2000 and char_length(action) <= 60
    and (meal_id is null or char_length(meal_id) <= 100)
    and (matched_food is null or char_length(matched_food) <= 300)
    and (match_confidence is null or char_length(match_confidence) <= 40));
