/**
 * PM2 — monorepo nutricao
 *
 * VPS:
 *   1. Clone em ~/nutricao (não ~/nutrir)
 *   2. nutrir/.env.local e pauli/.env.local
 *   3. cd nutricao/nutrir && npm run build
 *   4. cd nutricao/pauli && npm run build
 *   5. cd ~/nutricao && pm2 start ecosystem.config.js
 */
module.exports = {
  apps: [
    {
      name: "nutrir-web",
      script: "node_modules/.bin/next",
      args: "start -p 3001 -H 127.0.0.1",
      cwd: "/home/zeedo/nutricao/nutrir",
      env: { NODE_ENV: "production" },
    },
    {
      name: "pauli-web",
      script: "node_modules/.bin/next",
      args: "start -p 3002 -H 127.0.0.1",
      cwd: "/home/zeedo/nutricao/pauli",
      env: { NODE_ENV: "production" },
    },
    {
      name: "nootr-web",
      script: "node_modules/.bin/next",
      args: "start -p 3003 -H 127.0.0.1",
      cwd: "/home/zeedo/nutricao/nootr",
      env: { NODE_ENV: "production" },
    },
    {
      name: "nootr-api",
      // Python do venv do próprio projeto (ver nootr/deploy/DEPLOY.md).
      script: "./.venv/bin/uvicorn",
      args: "backend.app.main:app --host 127.0.0.1 --port 8010",
      cwd: "/home/zeedo/nutricao/nootr",
      interpreter: "none",
    },
  ],
};
