# Lançamento do Nootr: passo a passo

Siga na ordem: 2, 3, 4, publicação, 5, 6, 7. O 4 pode começar logo, mas a análise do
Stripe precisa do site já com os Termos novos no ar.

Os nomes de menus podem mudar um pouco nos painéis. **Nunca envie senhas ou chaves
em conversa.**

## 2. E-mail contato@nootr.com.br (grátis, Cloudflare)

O Email Routing só **recebe** e encaminha para um e-mail seu.

1. Cloudflare > `nootr.com.br` > **DNS**: apague o registro **MX nulo** (servidor `.`).
2. Menu **Email > Email Routing** > começar.
3. Em endereço de destino, coloque o e-mail onde você quer receber e clique no link de
   confirmação que chegar nele.
4. Crie o endereço `contato` apontando para esse destino.
5. Aceite os registros DNS que a Cloudflare sugerir (MX e TXT). Fique com **um só**
   registro SPF: apague o `v=spf1 -all` antigo.
6. Teste: de outro e-mail, escreva para `contato@nootr.com.br`.

## 3. E-mails do app (Brevo, grátis até 300 por dia)

### 3.1 Conta e domínio
1. Crie a conta em brevo.com.
2. Em **Senders, domains & dedicated IPs > Domains**, adicione `nootr.com.br`.
3. O Brevo mostra alguns registros (código TXT e DKIM). Copie cada um para o DNS da
   Cloudflare. Nos CNAME, deixe a nuvem **cinza** (DNS only).
4. No DMARC (`_dmarc`), **edite** o registro que existe, não crie outro:
   `v=DMARC1; p=none; rua=mailto:rua@dmarc.brevo.com`
5. Volte ao Brevo e clique em autenticar. Pode levar alguns minutos.
6. Em **Senders**, adicione o remetente `Nootr` com `contato@nootr.com.br`.

### 3.2 Ligar no Supabase
1. No Brevo, **SMTP & API > SMTP**: anote o servidor e o login e gere uma chave SMTP.
2. Supabase > projeto `nootr` > **Authentication > Emails > SMTP Settings** > ativar:
   - Sender email: `contato@nootr.com.br`
   - Sender name: `Nootr`
   - Host: `smtp-relay.brevo.com`
   - Port: `587`
   - Username: o login SMTP do Brevo
   - Password: a chave SMTP
3. **Authentication > Emails > Templates**: cole os textos de `emails-supabase.md`
   (confirmar cadastro, redefinir senha e senha alterada).
4. **Authentication > URL Configuration**:
   - Site URL: `https://app.nootr.com.br`
   - Redirect URLs: `https://app.nootr.com.br/**` e `http://app.localhost:3001/**`
5. **Authentication > Rate Limits**: e-mails por hora em `30`.
6. **Authentication > Sign In / Providers > Email**: **Confirm email fica desligado**
   (decisão do dono, para não perder cadastros). O SMTP serve para a troca de senha.

### 3.3 Testar (depois de publicar o código novo)
Crie uma conta com um e-mail que não seja da equipe e teste "Esqueci minha senha".
Veja se não caiu no spam.

## 4. Ativar a conta do Stripe

Dá para ativar com CPF, sem CNPJ. **O tipo (pessoa física ou empresa) não pode ser
mudado depois**: se for abrir CNPJ logo, decida antes. Fale com um contador sobre os
impostos da assinatura.

1. Painel do Stripe, conta **Nootr**, saia do modo de teste e clique em **Ativar conta**.
2. País Brasil. Escolha pessoa física ou empresa. Sem CNPJ, deixe esse campo vazio
   (não coloque o CPF nele).
3. Dados pessoais como no documento. Se pedir, envie RG ou CNH em que apareça o CPF.
4. Negócio:
   - Site: `https://nootr.com.br`
   - Descrição: "Assinatura mensal ou anual de aplicativo de organização alimentar,
     que ajusta a dieta do dia quando a pessoa come fora do plano."
   - Entrega: acesso imediato após o pagamento.
5. Dados públicos: nome `Nootr`, descrição no extrato `NOOTR`, e-mail de suporte
   `contato@nootr.com.br`. O telefone informado aqui pode aparecer em recibos.
6. Conta bancária em reais, **no mesmo CPF ou CNPJ** do cadastro.
7. Ative a verificação em duas etapas.

## Publicar o código novo

Antes, confirme que o item 2 funciona e preencha no servidor os dados do vendedor,
que aparecem nos Termos. Eles ficam só no `.env`, porque o repositório é público:

```powershell
ssh -t -i ~/.ssh/nutricao_vps_key zeedo@89.167.59.77 "nano ~/nutricao/nootr/.env"
```

```
SELLER_NAME="Nome completo ou razão social"
SELLER_DOCUMENT="CPF 000.000.000-00"
SELLER_ADDRESS="Rua, número, bairro, cidade - UF, CEP 00000-000, Brasil"
```

Depois peça a publicação. O build precisa rodar **depois** de preencher: mudar
esses valores mais tarde pede um build novo e o reinício do `nootr-web`.

## 5. Configurar o modo real

Nada do modo de teste passa para o real. Com o modo de teste **desligado**:

1. **Catálogo de produtos**, descrição no extrato `NOOTR`:
   - `Nootr Mensal`: R$ 65,00, recorrente, mensal
   - `Nootr Anual`: R$ 359,00, recorrente, anual

   Anote o ID de cada **preço** (`price_...`).
2. **Configurações > Billing > Portal do cliente**, ativar e salvar:
   - atualizar forma de pagamento e ver faturas;
   - cancelar assinatura no fim do período;
   - trocar de plano com os dois preços; cobrar a diferença proporcional na hora;
     reduções só no fim do período;
   - links de Termos (`https://nootr.com.br/termos`) e Privacidade
     (`https://nootr.com.br/privacidade`).
3. **Billing > Assinaturas e e-mails**:
   - pagamentos que falham: cancelar a assinatura após **7 dias**;
   - confirmação de pagamento pendente: lembretes em 1, 3 e 5 dias, cancelar em 7;
   - contestações: cancelar imediatamente;
   - e-mails ao cliente ligados.
4. **Recuperação de receita > Novas tentativas**: Smart Retries, 8 vezes em 1 semana,
   cancelar ao final.
5. **Desenvolvedores > Webhooks** > adicionar destino:
   - URL: `https://api.nootr.com.br/nootr/billing/webhook`
   - Eventos: `checkout.session.completed`, `customer.subscription.created`,
     `customer.subscription.updated`, `customer.subscription.deleted`

   Anote o segredo de assinatura (`whsec_...`).

## 6. Chaves no servidor

1. No PowerShell:

   ```powershell
   ssh -t -i ~/.ssh/nutricao_vps_key zeedo@89.167.59.77 "nano ~/nutricao/nootr/.env"
   ```

2. Preencha (sem aspas nem espaços em volta do `=`):

   ```
   BILLING_ENABLED=true
   STRIPE_SECRET_KEY=sk_live_...
   STRIPE_PRICE_MONTHLY=price_...
   STRIPE_PRICE_ANNUAL=price_...
   STRIPE_WEBHOOK_SECRET=whsec_...
   SUPABASE_SERVICE_KEY=
   GEMINI_API_KEY=
   APP_URL=https://app.nootr.com.br
   ```

   Se alguma linha já existir, altere em vez de repetir.
3. Salvar: `Ctrl+O`, Enter, `Ctrl+X`.
4. Reiniciar só a API do Nootr:

   ```powershell
   ssh -i ~/.ssh/nutricao_vps_key zeedo@89.167.59.77 "cd ~/nutricao && pm2 restart ecosystem.config.js --only nootr-api"
   ```

5. Peça a conferência: só é verificado se cada chave está preenchida e com o começo
   certo, sem mostrar os valores.

## 7. Compra real de teste

Use uma conta que **não** seja a de administrador, com outro e-mail.

1. Em `https://app.nootr.com.br`, crie a conta e siga o cadastro.
2. No passo 2, escolha o **mensal** e pague com o seu cartão (R$ 65,00).
3. Confira: o app liberou; em **Assinatura** aparece o plano; no Stripe o pagamento
   está aprovado e o webhook respondeu 200.
4. Em **Assinatura**, abra o portal e cancele. O app deve mostrar que a assinatura
   termina no fim do período.
5. No Stripe, **Pagamentos** > o pagamento > **Reembolsar** o valor integral. A tarifa
   do Stripe pode não ser devolvida.
6. No Stripe, **Clientes** > a assinatura > cancelar **imediatamente**. O app deve
   bloquear.

Se tudo passar, tire o Cloudflare Access do app (se tiver ativado).
