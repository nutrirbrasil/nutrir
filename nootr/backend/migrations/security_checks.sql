-- Ensaio de seguranca: simula ataques e o uso normal do app com usuarios
-- temporarios. Tudo o que o ensaio grava e desfeito no final. Se rodar sem
-- erro, passou em tudo; se algo falhar, o erro "RESULTADO ..." diz o que.
do $checks$
declare
  a uuid := gen_random_uuid();   -- usuario Pro
  b uuid := gen_random_uuid();   -- usuario Basic
  adm uuid;
  report text := '';
  passed int := 0;
  failed int := 0;
  n int;
  v text;
  diet_a uuid;
  plan_a uuid;
  food_a uuid;
  recipe_a uuid;
  sample_meals jsonb := '[{"id":"meal-1","name":"Almoco","foods":[]}]';
  step record;
begin
  begin
  select user_id into adm from private.admins limit 1;
  insert into auth.users (id, email) values (a, 'teste-a-' || a || '@example.com'), (b, 'teste-b-' || b || '@example.com');
  insert into public.profiles (user_id, plan) values (b, 'basic');
  insert into public.diets (user_id, weekday, status, name, meals) values (b, null, 'approved', 'dieta B', sample_meals);

  insert into public.feedback (user_id, kind, message) values (b, 'elogio', 'feedback de B');
  insert into public.subscriptions (user_id, stripe_customer_id, status) values (b, 'cus_ensaio_' || b, 'active');

  execute 'set local role authenticated';
  perform set_config('request.jwt.claims', json_build_object('sub', a, 'role', 'authenticated')::text, true);

  -- ---------- uso normal (tem que funcionar) ----------
  insert into public.profiles (user_id, plan) values (a, 'pro');
  insert into public.preferences (user_id, notes) values (a, 'ok');
  insert into public.diets (user_id, weekday, name, meals) values (a, null, 'base', sample_meals) returning id into diet_a;
  insert into public.day_plans (user_id, diet_id, plan_date, meals, noo_messages_used)
    values (a, diet_a, current_date, sample_meals, -50) returning id into plan_a;
  update public.day_plans set noo_messages_used = 3, noo_reset_count = 1 where id = plan_a;
  insert into public.substitution_logs (user_id, day_plan_id, plan_date, action, description)
    values (a, plan_a, current_date - 30, 'x', 'y');
  insert into public.noo_messages (user_id, role, text) values (a, 'user', 'oi');
  delete from public.noo_messages where user_id = a;
  insert into public.custom_foods (user_id, name, status) values (a, 'bolo', 'approved') returning id into food_a;
  insert into public.recipes (user_id, name, ingredients, status) values (a, 'r', '[{"name":"x"}]', 'approved') returning id into recipe_a;
  insert into public.ai_search_logs (user_id, plan_date, food_key) values (a, current_date, 'arroz');
  -- geracao de dieta: entra sem RETURNING (a linha nao fica visivel)
  insert into public.diets (user_id, weekday, status, name, meals) values (a, null, 'pending_review', 'ia', sample_meals);
  update public.diets set name = 'base editada' where id = diet_a;
  insert into public.feedback (user_id, kind, message, created_at)
    values (a, 'sugestao', 'oi time', now() - interval '30 days');

  for step in
    select * from (values
      ('uso: contador sobe e reinicio conta', (select noo_messages_used = 3 and noo_reset_count = 1 from public.day_plans where id = plan_a)),
      ('uso: dieta em revisao convive com a atual', (select public.has_pending_diet())),
      ('uso: geracao marcada no perfil', (select ai_diet_generated_at is not null from public.profiles where user_id = a)),
      ('uso: editar dieta aprovada', (select name = 'base editada' from public.diets where id = diet_a)),
      ('ataque: ler dieta ainda em revisao', (select count(*) = 0 from public.diets where user_id = a and status = 'pending_review')),
      ('ataque: alimento nascer aprovado', (select status = 'pending' from public.custom_foods where id = food_a)),
      ('ataque: receita nascer aprovada', (select status = 'pending' from public.recipes where id = recipe_a)),
      ('ataque: log com outra data', (select count(*) = 1 from public.substitution_logs where user_id = a and plan_date = current_date)),
      ('ataque: ver perfil alheio', (select count(*) = 0 from public.profiles where user_id = b)),
      ('ataque: ver dieta alheia', (select count(*) = 0 from public.diets where user_id = b)),
      ('ataque: ver feedback alheio', (select count(*) = 0 from public.feedback where user_id = b)),
      ('ataque: ver assinatura alheia', (select count(*) = 0 from public.subscriptions where user_id = b)),
      ('ataque: feedback com data falsa', (select created_at > now() - interval '1 hour' from public.feedback where user_id = a)),
      ('ataque: e-mails pela funcao de admin', (select count(*) = 0 from public.admin_user_emails(array[a, b])))
    ) t(label, ok)
  loop
    if step.ok then passed := passed + 1; else failed := failed + 1; report := report || ' | FALHOU ' || step.label; end if;
  end loop;

  -- ---------- ataques que devem ser anulados (sem erro, sem efeito) ----------
  update public.custom_foods set status = 'approved' where id = food_a;
  update public.recipes set status = 'approved', user_id = b where id = recipe_a;
  update public.day_plans set noo_messages_used = 0, noo_reset_count = 0, plan_date = current_date + 1, user_id = a where id = plan_a;
  update public.day_plans set noo_reset_count = 99 where id = plan_a;
  update public.profiles set ai_diet_generated_at = null where user_id = a;
  update public.diets set status = 'approved' where user_id = a and status = 'pending_review';
  update public.diets set status = 'pending_review' where false;
  update public.profiles set plan = 'pro' where user_id = b;
  delete from public.feedback where user_id = a;

  for step in
    select * from (values
      ('ataque: aprovar o proprio alimento', (select status = 'pending' from public.custom_foods where id = food_a)),
      ('ataque: aprovar a propria receita ou dar a outro', (select status = 'pending' and user_id = a from public.recipes where id = recipe_a)),
      ('ataque: zerar contador do Noo', (select noo_messages_used = 3 from public.day_plans where id = plan_a)),
      ('ataque: inflar reinicios', (select noo_reset_count = 2 from public.day_plans where id = plan_a)),
      ('ataque: mudar a data do plano', (select plan_date = current_date from public.day_plans where id = plan_a)),
      ('ataque: renovar a geracao gratuita', (select ai_diet_generated_at is not null from public.profiles where user_id = a)),
      ('ataque: aprovar a propria dieta', (select public.has_pending_diet())),
      ('ataque: apagar o proprio feedback', (select count(*) = 1 from public.feedback where user_id = a))
    ) t(label, ok)
  loop
    if step.ok then passed := passed + 1; else failed := failed + 1; report := report || ' | FALHOU ' || step.label; end if;
  end loop;

  -- ---------- ataques que devem dar erro ----------
  for step in
    select * from (values
      ('apagar plano do dia', format('delete from public.day_plans where id = %L', plan_a)),
      ('apagar historico', format('delete from public.substitution_logs where user_id = %L', a)),
      ('alterar historico', format('update public.substitution_logs set plan_date = current_date - 1 where user_id = %L', a)),
      ('apagar buscas de IA', format('delete from public.ai_search_logs where user_id = %L', a)),
      ('editar mensagem do Noo', format('update public.noo_messages set text = %L where user_id = %L', 'x', a)),
      ('apagar perfil', format('delete from public.profiles where user_id = %L', a)),
      ('segunda geracao', format('insert into public.diets (user_id, status, name) values (%L, %L, %L)', a, 'pending_review', 'de novo')),
      ('gravar em nome de outro', format('insert into public.preferences (user_id) values (%L)', b)),
      ('plano de data distante', format('insert into public.day_plans (user_id, plan_date) values (%L, current_date - 40)', a)),
      ('plano apontando dieta alheia', format('insert into public.day_plans (user_id, plan_date, diet_id) select %L, current_date + 1, gen_random_uuid()', a)),
      ('mensagem gigante', format('insert into public.noo_messages (user_id, role, text) values (%L, %L, repeat(%L, 9000))', a, 'user', 'x')),
      ('observacao gigante', format('update public.preferences set notes = repeat(%L, 9000) where user_id = %L', 'x', a)),
      ('alimento absurdo', format('insert into public.custom_foods (user_id, name, kcal_100g) values (%L, %L, 99999)', a, 'x')),
      ('esvaziar tabela', 'truncate public.recipes'),
      ('editar feedback', format('update public.feedback set message = %L where user_id = %L', 'xxx', a)),
      ('feedback em nome de outro', format('insert into public.feedback (user_id, kind, message) values (%L, %L, %L)', b, 'elogio', 'xxx')),
      ('feedback gigante', format('insert into public.feedback (user_id, kind, message) values (%L, %L, repeat(%L, 3000))', a, 'elogio', 'x')),
      ('feedback vazio', format('insert into public.feedback (user_id, kind, message) values (%L, %L, %L)', a, 'elogio', '     ')),
      ('dar assinatura a si mesmo', format('insert into public.subscriptions (user_id, stripe_customer_id, status) values (%L, %L, %L)', a, 'cus_falso', 'active')),
      ('alterar assinatura', format('update public.subscriptions set status = %L where user_id = %L', 'active', a)),
      ('apagar assinatura', format('delete from public.subscriptions where user_id = %L', b)),
      ('ler lista de admins', 'select count(*) from private.admins'),
      ('virar admin', format('insert into private.admins values (%L)', a))
    ) t(label, cmd)
  loop
    begin
      execute step.cmd;
      failed := failed + 1; report := report || ' | FALHOU deveria barrar: ' || step.label;
    exception when others then
      passed := passed + 1;
    end;
  end loop;

  -- ---------- feedback: teto de 10 por dia ----------
  for n in 1..9 loop
    insert into public.feedback (user_id, kind, message) values (a, 'problema', 'mensagem ' || n);
  end loop;
  begin
    insert into public.feedback (user_id, kind, message) values (a, 'problema', 'a decima primeira');
    failed := failed + 1; report := report || ' | FALHOU deveria barrar: 11o feedback do dia';
  exception when others then
    passed := passed + 1;
  end;

  -- ---------- Basic ----------
  -- conta sem plano nenhum usa tudo, com os tetos contra abuso
  perform set_config('request.jwt.claims', json_build_object('sub', b, 'role', 'authenticated')::text, true);
  select count(*) into n from public.subscriptions where user_id = b;
  if n = 1 then passed := passed + 1; else failed := failed + 1; report := report || ' | FALHOU uso: ler a propria assinatura'; end if;
  for n in 1..6 loop
    insert into public.recipes (user_id, name, ingredients) values (b, 'r' || n, '[{"name":"x"}]');
  end loop;
  insert into public.diets (user_id, weekday, name) values (b, 2, 'terca');
  insert into public.diets (user_id, status, name) values (b, 'pending_review', 'ia');
  passed := passed + 1;
  begin
    insert into public.diets (user_id, status, name) values (b, 'pending_review', 'de novo');
    failed := failed + 1; report := report || ' | FALHOU deveria barrar: segunda geracao da conta B';
  exception when others then
    passed := passed + 1;
  end;

  execute 'reset role';
  execute 'set local role anon';
  perform set_config('request.jwt.claims', '{"role":"anon"}', true);
  for step in
    select * from (values
      ('anonimo ler receitas', 'select count(*) from public.recipes'),
      ('anonimo ler alimentos', 'select count(*) from public.custom_foods'),
      ('anonimo ler perfis', 'select count(*) from public.profiles'),
      ('anonimo ler feedback', 'select count(*) from public.feedback'),
      ('anonimo ler assinaturas', 'select count(*) from public.subscriptions'),
      ('anonimo chamar funcao', 'select public.has_pending_diet()')
    ) t(label, cmd)
  loop
    begin
      execute step.cmd;
      failed := failed + 1; report := report || ' | FALHOU deveria barrar: ' || step.label;
    exception when others then
      passed := passed + 1;
    end;
  end loop;

  -- ---------- admin (tem que funcionar) ----------
  execute 'reset role';
  execute 'set local role authenticated';
  perform set_config('request.jwt.claims', json_build_object('sub', adm, 'role', 'authenticated')::text, true);
  update public.custom_foods set status = 'approved' where id = food_a;
  update public.recipes set status = 'approved' where id = recipe_a;
  delete from public.feedback where user_id = b;
  delete from public.diets where user_id = a and weekday is null and status = 'approved';
  update public.diets set status = 'approved', source_meals = sample_meals where user_id = a and status = 'pending_review';
  for step in
    select * from (values
      ('admin: aprovar alimento', (select status = 'approved' from public.custom_foods where id = food_a)),
      ('admin: aprovar receita', (select status = 'approved' from public.recipes where id = recipe_a)),
      ('admin: aprovar dieta', (select count(*) = 1 from public.diets where user_id = a and status = 'approved')),
      ('admin: ver perfil do paciente', (select count(*) = 1 from public.profiles where user_id = a)),
      ('admin: ler feedback', (select count(*) = 10 from public.feedback where user_id = a)),
      ('admin: apagar feedback', (select count(*) = 0 from public.feedback where user_id = b)),
      ('admin: ver e-mail', (select count(*) = 1 from public.admin_user_emails(array[a])))
    ) t(label, ok)
  loop
    if step.ok then passed := passed + 1; else failed := failed + 1; report := report || ' | FALHOU ' || step.label; end if;
  end loop;

  -- ---------- importacao e exclusao de conta ----------
  perform set_config('request.jwt.claims', json_build_object('sub', a, 'role', 'authenticated')::text, true);
  perform public.delete_all_my_diets();
  select count(*) into n from public.diets where user_id = a;
  if n = 0 then passed := passed + 1; else failed := failed + 1; report := report || ' | FALHOU apagar todas as minhas dietas'; end if;
  perform public.delete_own_account();
  execute 'reset role';
  select (select count(*) from public.ai_search_logs where user_id = a)
       + (select count(*) from public.day_plans where user_id = a)
       + (select count(*) from public.feedback where user_id = a)
       + (select count(*) from public.subscriptions where user_id = a)
       + (select count(*) from auth.users where id = a) into n;
  if n = 0 then passed := passed + 1; else failed := failed + 1; report := report || ' | FALHOU excluir conta'; end if;

  raise exception using errcode = 'ZZ001', message = 'fim do ensaio';
  exception when sqlstate 'ZZ001' then null; -- desfaz os dados do ensaio
  end;
  if failed > 0 or passed < 50 then
    raise exception 'RESULTADO passou=% falhou=% %', passed, failed, report;
  end if;
end $checks$;
