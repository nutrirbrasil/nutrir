-- Quais refeicoes a pessoa faz (ex: com 5 refeicoes, "Lanche da manha" ou "Ceia").
-- Mesmo formato de meal_times: lista em jsonb, com teto de tamanho. O backend so
-- aceita nomes conhecidos (routes/nootr/preferences.py).
alter table public.preferences
  add column if not exists meal_names jsonb not null default '[]'::jsonb;

alter table public.preferences
  add constraint preferences_meal_names_limit check (octet_length(meal_names::text) <= 500);
