-- Feedback enviado pelo app ("Fale com a gente"). Cada pessoa grava e le so o
-- proprio, o admin le tudo e e o unico que apaga. Excluir a conta apaga junto.
create table if not exists public.feedback (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  kind text not null check (kind in ('sugestao', 'problema', 'elogio')),
  message text not null
    check (char_length(btrim(message)) >= 3 and char_length(message) <= 2000),
  created_at timestamptz not null default now()
);
create index if not exists feedback_user_date on public.feedback (user_id, created_at);
alter table public.feedback enable row level security;

revoke all on public.feedback from anon, authenticated;
grant select, insert, delete on public.feedback to authenticated;

drop policy if exists feedback_select on public.feedback;
create policy feedback_select on public.feedback for select to authenticated
  using (user_id = (select auth.uid()) or (select private.is_admin()));
drop policy if exists feedback_insert on public.feedback;
create policy feedback_insert on public.feedback for insert to authenticated
  with check (user_id = (select auth.uid()));
drop policy if exists feedback_delete on public.feedback;
create policy feedback_delete on public.feedback for delete to authenticated
  using ((select private.is_admin()));

-- Teto contra inundacao, e a data e sempre a do servidor.
create or replace function private.guard_feedback() returns trigger
language plpgsql set search_path = ''
as $$
begin
  if not private.is_end_user() then return new; end if;
  if (select count(*) from public.feedback
      where user_id = new.user_id and created_at > now() - interval '1 day') >= 10 then
    raise exception 'limite de feedbacks do dia' using errcode = '42501';
  end if;
  new.created_at := now();
  return new;
end $$;

drop trigger if exists feedback_guard on public.feedback;
create trigger feedback_guard before insert on public.feedback
  for each row execute function private.guard_feedback();
