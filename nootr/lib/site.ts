// O Nootr roda em dois endereços: o site de vendas (nootr.com.br) e o app
// (app.nootr.com.br). Em desenvolvimento, `localhost:3001` é o site e
// `app.localhost:3001` é o app (os navegadores resolvem *.localhost sozinhos,
// sem configurar nada). A divisão por endereço é feita em `middleware.ts`.
export const SITE_URL = process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:3001";
export const APP_URL = process.env.NEXT_PUBLIC_APP_URL ?? "http://app.localhost:3001";

/** Rotas públicas que moram no site de vendas. Todo o resto é do app. */
const SITE_PATHS = ["/", "/termos", "/privacidade"];

export function isSitePath(pathname: string): boolean {
  return SITE_PATHS.includes(pathname);
}

/** `app.localhost:3001`, `app.nootr.com.br` etc: o endereço começa com "app.". */
export function isAppHost(host: string): boolean {
  return host.split(":")[0].toLowerCase().startsWith("app.");
}

export function appUrl(path = "/"): string {
  return `${APP_URL}${path}`;
}

export function siteUrl(path = "/"): string {
  return `${SITE_URL}${path}`;
}
