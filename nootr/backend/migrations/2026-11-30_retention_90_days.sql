-- Retencao: o historico de uso do dia e apagado depois de 90 dias. Vale para a
-- copia diaria da dieta (day_plans), o registro das trocas (substitution_logs) e
-- os resultados de busca de IA (ai_search_logs). Dietas, receitas, alimentos,
-- perfil e preferencias NAO entram: ficam enquanto a conta existir.
-- As conversas do Noo tem rotina propria (job apagar-conversas-noo, 48h).
--
-- Apagar e definitivo. Roda todo dia as 6h23 UTC (3h23 em Sao Paulo).
select cron.schedule(
  'apagar-historico-90-dias',
  '23 6 * * *',
  $job$
    delete from public.substitution_logs where plan_date < current_date - 90;
    delete from public.ai_search_logs where plan_date < current_date - 90;
    delete from public.day_plans where plan_date < current_date - 90;
  $job$
);
