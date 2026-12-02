-- Uma assinatura so (mensal ou anual): as regras que separavam Basic e Pro saem.
-- A coluna profiles.plan fica, sem uso, pra nao apagar dado.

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
    if total >= 200 then raise exception 'limite de receitas' using errcode = '42501'; end if;
  else
    select count(*) into total from public.custom_foods where user_id = new.user_id;
    if total >= 300 then raise exception 'limite de alimentos' using errcode = '42501'; end if;
  end if;
  return new;
end $$;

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
      where user_id = new.user_id and ai_diet_generated_at is null;
    if not found then
      raise exception 'geracao de dieta indisponivel' using errcode = '42501';
    end if;
  end if;
  return new;
end $$;
