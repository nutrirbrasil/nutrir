# E-mails do Nootr no Supabase

Onde colar: painel do Supabase, projeto `nootr`, **Authentication > Emails**.
Cada modelo tem um campo de assunto e um de corpo (HTML). Mantenha
`{{ .ConfirmationURL }}` exatamente assim: é o link que o Supabase preenche.

## Redefinir senha (Reset password)

Assunto:

```
Crie uma nova senha no Nootr
```

Corpo:

```html
<div style="font-family: Arial, sans-serif; max-width: 480px; margin: 0 auto; padding: 24px;">
  <h2 style="margin: 0 0 12px;">Nova senha</h2>
  <p>Recebemos um pedido para criar uma nova senha na sua conta do Nootr.</p>
  <p style="margin: 24px 0;">
    <a href="{{ .ConfirmationURL }}"
       style="background: #F76215; color: #ffffff; padding: 12px 20px; border-radius: 6px; text-decoration: none; font-weight: bold;">
      Criar nova senha
    </a>
  </p>
  <p style="font-size: 13px; color: #666666;">
    Se não foi você, ignore este e-mail. Sua senha continua a mesma.
  </p>
</div>
```

## Confirmar cadastro (Confirm sign up)

Assunto:

```
Confirme seu e-mail no Nootr
```

Corpo:

```html
<div style="font-family: Arial, sans-serif; max-width: 480px; margin: 0 auto; padding: 24px;">
  <h2 style="margin: 0 0 12px;">Falta só confirmar</h2>
  <p>Toque no botão para confirmar seu e-mail e começar a usar o Nootr.</p>
  <p style="margin: 24px 0;">
    <a href="{{ .ConfirmationURL }}"
       style="background: #F76215; color: #ffffff; padding: 12px 20px; border-radius: 6px; text-decoration: none; font-weight: bold;">
      Confirmar e-mail
    </a>
  </p>
  <p style="font-size: 13px; color: #666666;">
    Se você não criou uma conta, ignore este e-mail.
  </p>
</div>
```

## Aviso de senha alterada

Em **Authentication > Emails**, na parte de avisos de segurança, ligue
**Password changed**. Só chega para qualquer pessoa depois do envio próprio
(abaixo) estar configurado.

Assunto:

```
Sua senha do Nootr foi alterada
```

Corpo:

```html
<div style="font-family: Arial, sans-serif; max-width: 480px; margin: 0 auto; padding: 24px;">
  <h2 style="margin: 0 0 12px;">Senha alterada</h2>
  <p>A senha da sua conta do Nootr acabou de ser alterada.</p>
  <p style="font-size: 13px; color: #666666;">
    Se não foi você, abra o app, toque em "Esqueci minha senha" e crie uma nova agora.
  </p>
</div>
```

## Envio próprio (obrigatório antes de publicar)

O envio embutido do Supabase só entrega para e-mails da equipe do projeto e tem
limite baixo por hora. Em **Authentication > Emails > SMTP Settings**, ative o
SMTP próprio com os dados de um serviço de envio (Resend, Brevo, Amazon SES ou
outro). Esses dados são digitados por você no painel.

## Endereços permitidos

Em **Authentication > URL Configuration > Redirect URLs**, confira se estão:

- `http://app.localhost:3001/**` (desenvolvimento)
- o endereço do app publicado, quando existir
