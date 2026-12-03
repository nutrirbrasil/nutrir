-- Assinaturas pagas (Stripe). A pessoa so LE a propria linha: quem grava e o
-- backend com a chave de servico, a partir do que o Stripe confirma. Nunca dar
-- insert/update/delete para anon ou authenticated aqui, seria assinatura de graca.
create table if not exists public.subscriptions (
  user_id uuid primary key references auth.users (id) on delete cascade,
  stripe_customer_id text not null unique,
  stripe_subscription_id text unique,
  status text not null default 'none',
  billing_cycle text check (billing_cycle in ('mensal', 'anual')),
  current_period_end timestamptz,
  cancel_at_period_end boolean not null default false,
  updated_at timestamptz not null default now()
);

alter table public.subscriptions enable row level security;

revoke all on public.subscriptions from anon, authenticated;
grant select on public.subscriptions to authenticated;

drop policy if exists subscriptions_select_own on public.subscriptions;
create policy subscriptions_select_own on public.subscriptions
  for select to authenticated
  using ((select auth.uid()) = user_id);
