# Deploy do Nootr

VPS compartilhada com nutrir, pauli e o projeto zeedo (ver `../../CLAUDE.md`).

## Arquitetura

| Processo  | O que é           | Porta (127.0.0.1) | Endereços públicos             |
|-----------|-------------------|-------------------|--------------------------------|
| nootr-web | Next.js           | 3003              | nootr.com.br, app.nootr.com.br |
| nootr-api | FastAPI (uvicorn) | 8010              | api.nootr.com.br               |

Os dois estão no `ecosystem.config.js` da raiz. O navegador chama a API direto, por
isso ela tem endereço público e o CORS precisa liberar o app.

DNS e certificado na Cloudflare (SSL **Full (strict)**, certificado de origem em
`/etc/ssl/cloudflare/nootr.{pem,key}`), nginx em `nginx-nootr.conf`.

## Variáveis em produção

`nootr/.env.local` (vão para o navegador, exigem novo `npm run build` ao mudar):

```
NEXT_PUBLIC_SITE_URL=https://nootr.com.br
NEXT_PUBLIC_APP_URL=https://app.nootr.com.br
NEXT_PUBLIC_NOOTR_API_URL=https://api.nootr.com.br
NEXT_PUBLIC_SUPABASE_URL=...
NEXT_PUBLIC_SUPABASE_ANON_KEY=...
NEXT_PUBLIC_GA_ID=
```

`nootr/.env` (servidor, `chmod 600`): `SUPABASE_URL`, `SUPABASE_ANON_KEY`,
`EXTRA_CORS_ORIGINS=https://app.nootr.com.br`, `GEMINI_API_KEY`, `GEMINI_MODEL`,
`APP_URL=https://app.nootr.com.br` e as de pagamento (`STRIPE.md`).

## Atualizar

```bash
cd ~/nutricao && git pull --ff-only
cd nootr && npm ci && npm run build
./.venv/bin/pip install -r backend/requirements.txt
cd ~/nutricao && pm2 restart ecosystem.config.js --only nootr-web,nootr-api
```

Na primeira vez: `python3 -m venv .venv` antes do `pip`, e `pm2 save` no fim.

## Checagens

- `pm2 ls`: nootr-web e nootr-api "online".
- `curl -s https://api.nootr.com.br/health` devolve `{"status":"ok"}`.
- `https://nootr.com.br` abre o site e `https://app.nootr.com.br` o app.
- Supabase > Authentication > URL Configuration com `https://app.nootr.com.br/**`.
