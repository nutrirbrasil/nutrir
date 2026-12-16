# Pagamento do Nootr (Stripe)

O código está pronto e **desligado** (`BILLING_ENABLED=false`): ninguém é cobrado nem
bloqueado. Para ligar, siga os passos abaixo em **modo de teste** primeiro.

Nunca envie chaves em conversa, e-mail ou commit. Elas vão só no arquivo `nootr/.env`.

## 1. Conta do Nootr no Stripe

No [painel do Stripe](https://dashboard.stripe.com), clique no nome da conta (canto
superior esquerdo) e crie uma conta nova chamada **Nootr**. Esse nome aparece na tela
de pagamento. Deixe o painel em modo de teste (sandbox).

## 2. Produto e preços

Em **Catálogo de produtos**, crie o produto **Nootr** com dois preços recorrentes em BRL:

| Plano  | Valor     | Cobrança | Variável no `.env`     |
|--------|-----------|----------|------------------------|
| Mensal | R$ 65,00  | Mensal   | `STRIPE_PRICE_MONTHLY` |
| Anual  | R$ 359,00 | Anual    | `STRIPE_PRICE_ANNUAL`  |

Copie o ID de cada **preço** (começa com `price_`, não o `prod_`). Os valores precisam
ser iguais aos de `lib/plan.ts`.

## 3. Portal do cliente

Em **Configurações > Billing > Portal do cliente**, ative e salve:

- atualizar forma de pagamento;
- cancelar assinatura (no fim do período);
- trocar de plano, incluindo os dois preços do passo 2.

## 4. Cobranças que falham

Quando uma renovação falha (`past_due`), o app **bloqueia as funções na hora** e mostra
em Assinatura os botões para pagar ou trocar o cartão. Pagando, o acesso volta. O prazo
até o cancelamento é do Stripe e deve ser de **7 dias** (`PAYMENT_GRACE_DAYS` em
`lib/plan.ts`):

- **Assinaturas e e-mails > Status da assinatura:** 7 dias, cancelar a assinatura.
  Lembretes de confirmação em 1, 3 e 5 dias.
- **Recuperação de receita > Novas tentativas:** período de 1 semana, cancelando a
  assinatura ao final.

## 5. Chaves no `nootr/.env`

```
BILLING_ENABLED=true
STRIPE_SECRET_KEY=        (Stripe > Desenvolvedores > Chaves de API, sk_test_...)
STRIPE_PRICE_MONTHLY=     (price_...)
STRIPE_PRICE_ANNUAL=      (price_...)
STRIPE_WEBHOOK_SECRET=    (passo 6, whsec_...)
SUPABASE_SERVICE_KEY=     (Supabase > Project Settings > API Keys, chave secreta)
APP_URL=http://app.localhost:3001
```

A chave do Supabase dá acesso total ao banco: só no servidor, nunca em variável
`NEXT_PUBLIC_`. Reinicie o backend depois de salvar.

## 6. Avisos do Stripe (webhook)

Sem o webhook, o pagamento ainda é confirmado quando a pessoa volta ao app, mas
**renovação, cancelamento e falha de cobrança não chegam**.

- Na sua máquina, com o [Stripe CLI](https://docs.stripe.com/stripe-cli):
  `stripe listen --forward-to localhost:8000/nootr/billing/webhook`
  (ele mostra o `whsec_...` a colocar no `.env`).
- Em produção: **Desenvolvedores > Webhooks**, endereço
  `https://<api do Nootr>/nootr/billing/webhook`, com os eventos
  `checkout.session.completed`, `customer.subscription.created`,
  `customer.subscription.updated` e `customer.subscription.deleted`.

## 7. Testar

Com uma conta que não seja a de administrador, crie o cadastro e, no passo 2, pague com
o cartão de teste `4242 4242 4242 4242`, validade futura e qualquer CVC. Depois confira
em **Assinatura** se o plano aparece, e teste cancelar pelo portal.

## Antes de cobrar de verdade

- Trocar para as chaves e preços de produção (`sk_live_...`) e `APP_URL` do domínio.
- Atualizar Termos de uso (preço, renovação, cancelamento, reembolso e o prazo de 7 dias
  de arrependimento do Código de Defesa do Consumidor) e a Política de privacidade
  (o Stripe processa o pagamento, o Nootr não guarda dados de cartão).
- Configurar o SMTP próprio no Supabase (troca de senha). A confirmação de e-mail fica
  desligada por decisão do dono.
- O administrador (`ADMIN_EMAIL`) usa sem pagar. Se ele mudar, atualizar a variável.
