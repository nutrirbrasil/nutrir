import type { Metadata, Viewport } from "next";
import Image from "next/image";
import Link from "next/link";
import { headers } from "next/headers";
import { Hanken_Grotesk, Fraunces, IBM_Plex_Mono } from "next/font/google";
import "./globals.css";
import { SUPPORT_EMAIL, SUPPORT_MAILTO } from "@/lib/support";
import { Navbar } from "@/components/Navbar";
import { BottomNav } from "@/components/BottomNav";
import { AuthProvider } from "@/components/AuthProvider";
import { Analytics, CookiePreferencesButton } from "@/components/Analytics";
import { SITE_URL, isAppHost } from "@/lib/site";
import { HOME_TITLE, PAGES, SITE_NAME } from "@/lib/seo";

const sans = Hanken_Grotesk({
  subsets: ["latin"],
  variable: "--font-sans",
  display: "swap",
});

const display = Fraunces({
  subsets: ["latin"],
  weight: ["500", "600"],
  style: ["normal", "italic"],
  variable: "--font-display",
  display: "swap",
});

// Registro numérico do app inteiro (kcal, gramas, preços, deltas de macro):
// uma fonte técnica separada da prosa, coerente com o "razão" de recálculo
// que é a assinatura visual do Nootr (ver DietView.MacroBar).
const mono = IBM_Plex_Mono({
  subsets: ["latin"],
  weight: ["500", "600"],
  variable: "--font-mono",
  display: "swap",
});

export function generateMetadata(): Metadata {
  const metadata: Metadata = {
    metadataBase: new URL(SITE_URL),
    applicationName: SITE_NAME,
    // Cada página define o próprio título e descrição (ver lib/seo.ts).
    title: { default: HOME_TITLE, template: `%s | ${SITE_NAME}` },
    description: PAGES["/"].description,
  };
  // Só o app pode ser instalado na tela inicial, o site de vendas não.
  if (!isAppHost(headers().get("host") ?? "")) return metadata;
  return {
    ...metadata,
    manifest: "/manifest.webmanifest",
    appleWebApp: { capable: true, title: "Nootr", statusBarStyle: "black" },
  };
}

// Barra do navegador do celular na mesma cor do app.
export const viewport: Viewport = { themeColor: "#000000" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  const variant = isAppHost(headers().get("host") ?? "") ? "app" : "site";
  return (
    <html lang="pt-BR" className={`${sans.variable} ${display.variable} ${mono.variable}`}>
      <body className={`font-sans ${variant === "app" ? "pb-24" : ""}`}>
        <AuthProvider>
          <Navbar variant={variant} />
          <main
            className={`mx-auto min-h-[calc(100vh-9rem)] max-w-5xl px-5 ${
              variant === "app" ? "py-6 sm:py-10" : "py-10"
            }`}
          >
            {children}
          </main>
          <footer className="border-t border-nootr-line bg-nootr-coal">
            <div className="mx-auto flex max-w-5xl flex-col items-center justify-between gap-4 px-5 py-8 text-xs text-nootr-faint sm:flex-row">
              <p className="flex items-center gap-2 font-display text-base italic tracking-wide text-nootr-muted">
                <Image src="/logo.png" alt="" width={20} height={20} className="h-5 w-5 rounded-md" />
                <span>
                  Nootr<span className="not-italic text-nootr-orange">.</span>
                </span>
              </p>
              <nav aria-label="Rodapé" className="flex flex-wrap items-center justify-center gap-x-6 gap-y-3">
                <Link href="/termos" className="tap transition-colors hover:text-nootr-white">
                  Termos de uso
                </Link>
                <Link href="/privacidade" className="tap transition-colors hover:text-nootr-white">
                  Política de privacidade
                </Link>
                {variant === "app" ? (
                  <Link href="/suporte" className="tap transition-colors hover:text-nootr-white">
                    Fale com a gente
                  </Link>
                ) : (
                  <a href={SUPPORT_MAILTO} className="tap transition-colors hover:text-nootr-white">
                    {SUPPORT_EMAIL}
                  </a>
                )}
                <CookiePreferencesButton />
              </nav>
              <p>© {new Date().getFullYear()} Nootr. Todos os direitos reservados.</p>
            </div>
          </footer>
          {variant === "app" && <BottomNav />}
          <Analytics aboveNav={variant === "app"} />
        </AuthProvider>
      </body>
    </html>
  );
}
