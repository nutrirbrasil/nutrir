/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // No endereço do app (app.), a raiz mostra o início do app. Fica aqui, e não no
  // middleware: atrás do nginx o rewrite do middleware era tratado como externo
  // (erro 500 em produção).
  async rewrites() {
    return {
      beforeFiles: [{ source: "/", has: [{ type: "host", value: "app\\..*" }], destination: "/inicio" }],
    };
  },
};

module.exports = nextConfig;
