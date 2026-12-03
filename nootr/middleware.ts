import { NextResponse, type NextRequest } from "next/server";
import { APP_URL, SITE_URL, isAppHost, isSitePath } from "@/lib/site";

/**
 * Separa o site de vendas do app pelo endereço (ver lib/site.ts):
 * - site (localhost:3001): só `/`, `/termos` e `/privacidade`. Qualquer
 *   outra rota (dieta, substituir, login...) é mandada para o mesmo caminho no app.
 * - app (app.localhost:3001): a raiz mostra o início do app (`/inicio`).
 * - `/lp` (a antiga landing page) não existe mais: a home já é a página de vendas,
 *   então links antigos caem no site.
 * Precisa que o servidor na frente (nginx) repasse o cabeçalho Host original.
 */
export function middleware(req: NextRequest) {
  const { pathname, search } = req.nextUrl;
  const host = req.headers.get("host") ?? "";

  // Arquivo estático de public/ (qualquer caminho com extensão): vale nos dois endereços.
  if (/\.[a-z0-9]+$/i.test(pathname)) return NextResponse.next();

  if (pathname === "/lp") return NextResponse.redirect(new URL("/", SITE_URL));

  if (isAppHost(host)) {
    if (pathname === "/") return NextResponse.rewrite(new URL("/inicio", req.url));
    return NextResponse.next();
  }

  if (isSitePath(pathname)) return NextResponse.next();
  return NextResponse.redirect(new URL(`${pathname}${search}`, APP_URL));
}

export const config = {
  // Tudo, menos os internos do Next (arquivos de public/ são liberados na função).
  matcher: ["/((?!_next/static|_next/image|favicon.ico).*)"],
};
