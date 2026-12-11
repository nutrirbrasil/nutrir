# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Responda sempre em português.

## Project

Nootr, a Next.js 14 (App Router) frontend plus its own FastAPI backend (`backend/`, inside this folder) for a food-substitution app ("comeu fora do plano? o Nootr ajusta o resto do dia"). **Not deployed yet**, no pm2 entry or nginx config live on the VPS, though `deploy/` now has the ready-to-apply artifacts. The core is real, not mock: a TACO-backed nutrition base (597 foods), a working substitution engine, per-user persistence + auth via a dedicated Supabase project, and a pytest suite. This project is fully self-contained under `nootr/` (frontend + backend); see the repo root `CLAUDE.md` for the monorepo overview.

**Supabase (Nootr's own project, separate from Nutrir):** ref `wdzzipprerboclayrcvw` ("nootr"), same org/region as Nutrir. Tables `profiles` (ciclo mensal/anual + dados corporais + fórmula/alvo calórico + `objective`: weight_loss, hypertrophy ou recomposition; recomposição usa a mesma fórmula da perda de peso, por isso o objetivo é guardado à parte), `diets` (templates montados pelo usuário; `weekday` null = dieta única, 0–6 = seg–dom), `day_plans` (cópia materializada e ajustável do dia, onde as substituições salvas vivem), `substitution_logs` (auditoria). All RLS owner-only (`auth.uid() = user_id`) e só pra `authenticated` (anônimo não tem privilégio nenhum). **Como o backend grava com o token do usuário, tudo que o app grava a pessoa também grava direto na API**, então as regras de negócio que protegem dinheiro e segurança vivem em triggers no banco (`backend/migrations/2026-11-27_harden_rls.sql`): só admin (tabela `private.admins`, por id) aprova conteúdo, contadores do Noo só aumentam, `day_plans`/`substitution_logs`/`ai_search_logs` não podem ser apagados pelo usuário, dieta em revisão é invisível pro dono (use `has_pending_diet` e `delete_all_my_diets`). **Retenção:** `day_plans`, `substitution_logs` e `ai_search_logs` com mais de 90 dias são apagados por job diário (`2026-11-30_retention_90_days.sql`); `noo_messages` com mais de 47h por outro job (de hora em hora). Ao mudar o banco, rode `backend/migrations/security_checks.sql` (desfaz tudo sozinho, só dá erro se algo falhar). Não há plano Basic/Pro: a coluna `profiles.plan` ficou sem uso (ver `2026-11-27_single_plan.sql`). A situação da assinatura fica em `subscriptions`, que o usuário só lê. The backend forwards the user's access token to PostgREST so RLS enforces isolation (the anon key is only the `apikey`); the ONLY use of the service key is writing `subscriptions` from `services/billing.py`.

**Modelo de produto:** a dieta NASCE VAZIA (sem auto-provisionamento), o usuário monta em `/dieta` (modo de edição, componente `DietBuilder`) com alimentos da TACO (medidas caseiras ou gramas). **Uma assinatura só**, mensal ou anual, com os mesmos recursos (preços e itens em `lib/plan.ts`, cartão único em `components/PricingCard.tsx`, usado na página de vendas, no onboarding e em `/plano`). Cobrança pelo Stripe, ligada só com `BILLING_ENABLED=true` (ver **Pagamento** abaixo); desligada, escolher o ciclo só grava `profiles.billing_cycle`. A pessoa escolhe entre dois modos de dieta: "Dias diferentes" (1 dieta por dia da semana, `weekday` 0–6, seg–dom, preenchidos individualmente, copiando de outro dia via `copyFromDiet`, ou importando PDF/Word/Excel) ou "Plano único" (1 dieta só, `weekday=null`, útil quando a pessoa não varia a dieta por dia; ao salvar nesse modo, dietas por dia da semana que tenham sobrado de um uso anterior de "Dias diferentes" são apagadas para não haver ambiguidade). Calorias: manuais ou calculadas por Harris-Benedict / Mifflin-St Jeor (`services/energy.py`) a partir do perfil. Nomes de exibição da TACO ("Pão francês" em vez de "Pão, trigo, francês") vêm de `backend/app/data/taco_display_names.csv`, editável, revisável item a item.

**Visual:** preto #000000 + laranja #F76215 (principais), branco, laranja fraco #FF9D6A e laranja forte #C04100 (secundárias), minimalista (tailwind: cores `nootr.*` em `tailwind.config.ts`, tokens `orange`/`orangeSoft`/`orangeDeep`/`white`; tipografia Hanken Grotesk + Fraunces + IBM Plex Mono via next/font; classes utilitárias em `app/globals.css`). Logos em `public/logo.png` (navbar/rodapé), `app/icon.png` e `app/apple-icon.png` (aba e atalho), `public/x-laranja.png` (separador) e `public/noo-icon.png` (mascote Noo); os originais de 2000px ficam em `local-assets/`, que o git ignora. **Ícones em dois níveis:** principais (cabeçalho de cada página e barra de baixo) usam `.icon-badge`, branco sobre fundo laranja; secundários (seções, cartões, estados vazios) usam `.icon-plain`, sem fundo, em laranja e maiores. **Noo (o chat):** quarta porta das substituições, em `/substituir` (`components/NooChat.tsx` + `routes/nootr/noo.py`). As três funções manuais continuam existindo como caminho de precisão; o Noo faz o que elas fazem numa conversa só, em várias refeições de uma vez (ver `diet_engine.apply_changes`). Limite diário em `services/limits.py`: **20 usos de IA, um contador só** para o chat (cada mensagem) e as funções manuais (cada ajuste aplicado e cada busca nova de "Outras opções"), guardado em `day_plans.noo_messages_used`; toda rota nova que gaste IA por clique deve chamar `limits.check_daily_ai` e `repository.record_ai_use`, sob a trava `one_at_a_time(user.id, "ia")`. "Reiniciar Noo" (limpa a conversa e desfaz os ajustes do dia, volta pra dieta original) rende +1 uso, até o teto de +5 (25 no máximo), pode reiniciar quantas vezes quiser mas só ganha o bônus até esse teto. Quando trocar o provedor pro Claude, avaliar o modelo mais avançado.

**Áudio no Noo:** `POST /nootr/noo/audio` recebe o áudio gravado no navegador (`MediaRecorder`), transcreve via `ai.transcribe_audio` e o texto segue EXATAMENTE o mesmo caminho de uma mensagem digitada (`_run_turn`, compartilhado pelas duas rotas), consumindo uma mensagem do limite do dia igual. A transcrição vira a mensagem da conversa e o áudio fica salvo junto (`noo_messages.audio`) pra pessoa reouvir; a transcrição volta na resposta (`transcript`) pro chat mostrar o que foi entendido. Mensagens e áudios com mais de 48h são apagados por um job agendado no banco. O limite diário é conferido ANTES de transcrever, pra não gastar a transcrição num turno que seria recusado.

**Quantidade nunca é chutada:** se a pessoa não disser quanto comeu, o Noo devolve o item com `quantity` vazio e PERGUNTA, em vez de supor uma "porção comum" (chutar errado desregula o dia inteiro). Item com quantidade vazia não é aplicado e não marca a refeição como tocada, só entra quando ela responde. Do mesmo jeito, alimento que nem a TACO/extra nem `ai.estimate_unknown_food` reconhecem não vira estimativa genérica: o Noo avisa pra cadastrar em Meus Alimentos.

**O que a pessoa declarou não é reajustado:** alimento que ela disse que comeu (ou vai comer) entra no plano do dia com `declared: true`, e nenhum rebalanceamento muda ou tira essa quantidade; a refeição mexida ganha `edited: true`. **Desfazer e corrigir no Noo** ("desfaz o jantar", "foram só 2 colheres") usa `restore` no schema: a refeição parte da original (`original_meals`), as mudanças são aplicadas sobre ela, e as compensações nas refeições não mexidas são refeitas.

**Fechamento do dia mexendo em pouco (`diet_engine._concentrate`):** para voltar à folga (10 kcal, 2 g de proteína e gordura), o motor primeiro tenta mexer em um alimento só, depois dois, até quatro, partindo do dia ANTES da repartição entre refeições. A medida caseira é o padrão; só o alimento escolhido passa para g/ml quando a medida é um passo grande demais (1 colher de azeite já passa da folga), e o que se conta em unidade (ovo, fatia) nunca vira grama. Quando não há como fechar assim, vale o ajuste repartido e, depois de tudo, `close_day`: recalcula todos os alimentos juntos, acrescentando até três (lista em `day_topup._ADDABLE_FOODS`, com alergia e gosto respeitados), depois permite refeição abaixo do mínimo e só então tira um alimento planejado. O teto de 50% da proteína por refeição vale sempre (o excedente vai para outra). A busca tem 1,5 s de limite.

**Site de vendas separado do app (por endereço):** o mesmo projeto Next serve dois endereços, decididos por `middleware.ts` + `lib/site.ts`. O **site** (`localhost:3001`, futuramente `nootr.com.br`) só tem `/` (a página de vendas, não existe mais `/lp`), `/termos` e `/privacidade`, com a Navbar mostrando logo, idioma e "Registrar minha dieta"; qualquer outra rota redireciona (307) para o mesmo caminho no **app** (`app.localhost:3001`, futuramente `app.nootr.com.br`), que tem Dieta, Substituir, etc. A raiz do app é reescrita para `/inicio` (as 3 funções, `QuickActions`). Em dev, `*.localhost` resolve sozinho no navegador, sem configurar nada. Efeitos a lembrar: a sessão do Supabase fica no localStorage de CADA endereço (o login só vale no app, o site nunca "sabe" que você está logado, por isso todo CTA do site leva a `appUrl("/login")`); o middleware só carrega ao reiniciar o `next dev`; o Supabase Auth precisa liberar `http://app.localhost:3001/**` (e depois o domínio do app) em Redirect URLs; o CORS do backend já libera `http://app.localhost:3001` e o de produção entra por `EXTRA_CORS_ORIGINS`; em produção o nginx tem que repassar o `Host` original (`proxy_set_header Host $host`) para os DOIS nomes, apontando pro mesmo processo, e `NEXT_PUBLIC_SITE_URL`/`NEXT_PUBLIC_APP_URL` têm que estar definidos no build.

Páginas: `/`, `/login`, `/onboarding` (país + assinatura, obrigatório antes do resto quando `profile.has_profile` é false), `/dieta` (visualização do dia + edição/montagem, alternadas por estado local, não é mais uma rota separada), `/substituir`, `/perfil`, `/plano` (na tela se chama "Assinatura": troca entre mensal e anual, mesmo `PricingCard` do onboarding), `/configuracoes` (nome, e-mail, senha, sair e excluir conta; é o único lugar de sair e de excluir), `/receitas`, `/alimentos` (alimentos customizados por código de barras), `/nootricionista`, `/aprovar` (fila de aprovação do admin), `/termos`, `/privacidade`.

**Parceria com a nutricionista cofundadora (Pauli):** todo assinante tem direito a um desconto em consultas com a nutricionista cofundadora do Nootr (site dela é o projeto `pauli/` do monorepo), 10% no mensal, 20% no anual (`lib/plan.ts`, `NUTRITIONIST_DISCOUNT_PCT_MONTHLY`/`_ANNUAL`). `/nootricionista` explica a parceria (Nootr como companheiro do dia a dia, nutricionista como base do acompanhamento) e linka pra `https://pauli.nutrirpicarras.com.br/nootr?plan=monthly|annual`, nunca direto pro WhatsApp (ver `NOOTRICIONISTA_PATH`). Esse link do lado do Pauli tem que ser mantido em sincronia manual, os dois projetos não compartilham código.

## Commands

```bash
npm install
npm run dev      # localhost:3001
npm run build
npm run start    # -p 3001
npm run lint
npx tsc --noEmit # + build são as checagens de tipo do frontend
```

Copy `.env.example` to `.env.local`. Frontend vars: `NEXT_PUBLIC_NOOTR_API_URL` (default `http://127.0.0.1:8000`), `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`. The frontend needs both the FastAPI backend running AND Supabase auth configured, `/dieta` and `/substituir` exigem login (redirecionam para `/login`).

Backend (run from **this `nootr/` folder**, the `backend.app.*` module path resolves because `backend/` is a subpackage here; it will NOT resolve from the repo root anymore):
```bash
pip install -r backend/requirements.txt
uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
python -m pytest          # 100+ testes (engine, matcher, portion, energy, rotas)
```
The backend reads `nootr/.env` (SUPABASE_URL, SUPABASE_ANON_KEY, optional EXTRA_CORS_ORIGINS). `config.py` derives the `.env` path as three parents up from itself → resolves to this `nootr/` folder.

**"Connection refused" on localhost:** the servers Claude Code starts via its preview tool (`preview_start`) are tied to that tool session, they die when the session/sandbox resets. Run `/retry` to check and restart whichever one is down.

## Architecture

### Frontend: client-side, autenticado

Auth via `@supabase/supabase-js` (`lib/supabase.ts` + `components/AuthProvider.tsx`, contexto com a sessão). O browser chama a API **diretamente** (páginas viraram client components), por isso `/dieta` e `/substituir` usam `components/RequireAuth.tsx` (redireciona para `/login` sem sessão) e passam o `access_token` para `lib/api.ts`. **Implicação de deploy:** a API precisa ser pública em produção (não é proxy interno do Next) e o CORS do backend precisa liberar o domínio do frontend (`EXTRA_CORS_ORIGINS`).

`lib/api.ts` (`nootrApi`) é a camada de dados, toda chamada recebe o `token` e manda `Authorization: Bearer`:
- `getTodayDiet(token)` → `GET /nootr/diets/today`
- `suggestSubstitution(token, body)` → `POST /nootr/substitutions` (aceita `food_taco_id`/`grams` para escolha manual)
- `searchFoods(token, q)` → `GET /nootr/foods/search` (autocomplete da TACO, usado pelo picker de baixa confiança)

Types em `lib/types.ts` espelham à mão os modelos Pydantic em `backend/app/routes/nootr/*.py`, sem codegen, atualize os dois lados juntos.

Pages: `/` (home estática), `/login`, `/dieta` (dieta do dia + macros), `/substituir` (registra desvio/falta e ajusta o dia).

### Backend (`backend/app/`), only the `nootr` route group is relevant here

`backend/app/main.py` monta um único grupo de rotas, `nootr` (`diets.py`, `substitutions.py`, `noo.py`, `foods.py`, `recipes.py`, `preferences.py`, `profile.py`, `ai.py`, `admin.py`, `stats.py`). O grupo `nutrir` (menus/pedidos/refeições mock) e o `services/store.py` que o alimentava foram REMOVIDOS: eram legado nunca usado pelo site Nutrir, que tem suas próprias rotas `app/api/nutrir/*` no Supabase.

**Pagamento (Stripe, `deploy/STRIPE.md`):** assinatura obrigatória; só o admin (`ADMIN_EMAIL`) usa sem pagar. `routes/nootr/billing.py` + `services/billing.py` + `services/stripe_api.py` (HTTP direto, sem SDK). O pagamento acontece no passo 2 do onboarding (Checkout do Stripe) ou em `/plano`; trocar de plano e cancelar é no Portal do Stripe. `main.py` põe `require_subscription` (402) em diets, substitutions, foods, recipes, stats e noo: **rota paga nova precisa entrar nessa lista**. No front, `RequireAuth` manda quem não assinou para `/plano` (`lib/billing.ts`). Só `active`/`trialing` liberam: renovação que falhou (`past_due`) bloqueia na hora, e `/plano` mostra Pagar agora / Atualizar cartão (nunca uma segunda assinatura) até o Stripe cancelar em 7 dias (`PAYMENT_GRACE_DAYS`). Um 402 da API leva para `/plano`. O preço e o endereço de volta são escolhidos no servidor; a situação gravada é sempre a lida do Stripe. Excluir conta cancela a assinatura antes.

**Senha e limites:** senha nova pede 8 caracteres, 1 letra e 1 número (`lib/password.ts`, mesma regra no painel do Supabase). Campo de senha é sempre o `components/PasswordInput.tsx` (olho; `checklist` em senha nova, sem `minLength` nativo). Criar conta tem duas etapas: e-mail, depois senha. Trocar a senha logado é só em `/configuracoes`, que pede a atual; `/redefinir-senha` só funciona para quem veio do link do e-mail (`lib/recovery.ts`). Toda troca derruba os outros aparelhos. Importação de dieta: 3 por dia (`limits.IMPORTS_PER_DAY`, contadas em `ai_search_logs`). Erro interno vai para o log, a tela recebe frase fixa. `/docs`, `/redoc` e `/openapi.json` ficam desligados (ligar só localmente com `API_DOCS=true`).

**"Outras opções" (alimento em falta):** até 2 buscas de IA por alimento por dia (tabela `ai_search_logs`), e só entram substitutos com a mesma função (`food_matcher.fills_same_role`: proteína repõe proteína).

**Instalar na tela inicial:** `public/manifest.webmanifest` + `public/icons/`, ligados só no endereço do app (`generateMetadata` em `app/layout.tsx`).

**SEO:** título, descrição e se a página aparece no Google ficam em `lib/seo.ts` (só o site de vendas é indexado). Página nova precisa de uma entrada lá e de `export const metadata = pageMetadata("/rota")` (num `layout.tsx` da rota quando a página é client). `app/robots.ts` responde diferente por endereço, `app/sitemap.ts` lista as públicas, e a imagem de compartilhamento é `public/og.png` (imagem fixa, refazer se a frase do topo mudar).

**Carregamento e erros:** frases em `LOADING` (`components/Loaders.tsx`), com `loading.tsx` por rota. `app/not-found.tsx` (404), `app/error.tsx` e `app/global-error.tsx` são o que a pessoa vê quando algo falha.

**Cookies e Google Analytics:** só existem com `NEXT_PUBLIC_GA_ID` definido (`components/Analytics.tsx`, `lib/consent.ts`). Nada é carregado antes do "Aceitar", o endereço enviado vai sem busca nem "#" (ali viajam códigos de login) e `/redefinir-senha` não é medida.

**Feedback:** formulário em `/suporte` ("Fale com a gente") → `POST /nootr/feedback` → tabela `feedback` (`migrations/2026-11-27_feedback.sql`, 10 por dia por conta). O admin lê e apaga em `/aprovar`.

**Alergias e "não gosto" (Perfil e onboarding):** alergias/intolerâncias são uma lista pronta (`components/AllergyPicker.tsx`: Lactose, Glúten, Laticínios, Amendoim, Frutos do mar, Peixes, Oleaginosas), guardada em `preferences.allergies` com o nome da opção, e bloqueadas por `food_matcher.matches_allergen` (chaves em `_ALLERGEN_FOODS`; "Laticínios" bloqueia até o "zero lactose", "Frutos do mar" não inclui peixes). "Aversão / Não gosto" é uma busca de alimentos da TACO (`TacoTagListInput`), guardada em `preferences.dislikes` e bloqueada por id (`food_matcher.disliked_taco_ids`) nas sugestões automáticas (Noo, coringa, alternativas, geração de dieta), a não ser que a PRÓPRIA pessoa cite o alimento, mesma regra da alergia.

**Fila de aprovação (admin):** receitas e alimentos customizados nascem `pending` (`ApprovalStatus`) e ficam invisíveis pra outros usuários até um admin aprovar em `/aprovar` (rotas em `admin.py`, acesso restrito por email fixo em `config.py`, a policy RLS `*_admin_all` no Supabase é quem de fato garante o isolamento no banco). O mesmo vale pra dietas geradas por IA (`AdminPendingDiet`, status `pending_review`/`approved`), revisadas por um nutricionista antes de chegar ao usuário (ver `POST /nootr/diets/generate`).

**Fluxo de dados (real, não mais mock):**
- `data/taco.py` + `taco.csv`, base TACO (597 alimentos), cacheada em memória.
- `services/nutrition.py`, escala macros da TACO por gramas.
- `services/portion.py`, interpreta porções em PT ("2 fatias", "1 colher de sopa", "meia xícara") → gramas.
- `services/food_matcher.py`, casa texto livre com um alimento: `_COMMON_FOODS` (fast-food/industrializados que a TACO não cobre) → busca ranqueada na TACO (prefere ingrediente principal, evita miúdos, respeita preparo, nome de exibição curado) → estimativa genérica (baixa confiança). Escolha manual de alimento (`taco_id` explícito) é resolvida direto em `services/nutrition.py` (`resolve_food`), não aqui.
- `services/diet_engine.py`, o motor: substitui a refeição alvo, calcula o delta de kcal e redistribui nas refeições seguintes do dia (protege proteína). Na última refeição, informa honestamente o saldo do dia em vez de fingir redistribuição.
- `services/repository.py` + `supabase_client.py` + `auth.py`, persistência via PostgREST sob o token do usuário (RLS), auth via GoTrue.

Testes em `backend/tests/` (`python -m pytest` a partir de `nootr/`) cobrem engine, matcher, portion e as rotas (com repository fake em memória, sem tocar a rede).

### Deploy

Artefatos prontos em `deploy/` (`DEPLOY.md`, `ecosystem.nootr.config.js`, `nginx-nootr.conf`), **ainda não aplicados na VPS** (blast radius compartilhado, ver root `CLAUDE.md`). São **dois processos**: nootr-web (Next, 127.0.0.1:3003) e nootr-api (uvicorn, 127.0.0.1:8010), cada um com seu subdomínio, porque o frontend chama a API pelo browser. Ver `deploy/DEPLOY.md` para o runbook completo.
