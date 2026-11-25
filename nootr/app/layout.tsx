import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import { headers } from "next/headers";
import { Hanken_Grotesk, Fraunces, IBM_Plex_Mono } from "next/font/google";
import "./globals.css";
import { Navbar } from "@/components/Navbar";
import { BottomNav } from "@/components/BottomNav";
import { AuthProvider } from "@/components/AuthProvider";
import { isAppHost } from "@/lib/site";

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

export const metadata: Metadata = {
  title: "Nootr | Ajuste sua dieta aos imprevistos com IA",
  description:
    "Saiu do plano? Conte o que comeu e o Nootr recalcula o resto do dia, com calorias e macros no alvo, a partir de tabelas oficiais de composição de alimentos.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  const variant = isAppHost(headers().get("host") ?? "") ? "app" : "site";
  return (
    <html lang="pt-BR" className={`${sans.variable} ${display.variable} ${mono.variable}`}>
      <body className={`font-sans ${variant === "app" ? "pb-24" : ""}`}>
        <AuthProvider>
          <Navbar variant={variant} />
          <main className="mx-auto min-h-[calc(100vh-9rem)] max-w-5xl px-5 py-10">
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
              <nav className="flex items-center gap-6">
                <Link href="/termos" className="transition-colors hover:text-nootr-white">
                  Termos de uso
                </Link>
                <Link href="/privacidade" className="transition-colors hover:text-nootr-white">
                  Política de privacidade
                </Link>
              </nav>
              <p>© {new Date().getFullYear()} Nootr. Todos os direitos reservados.</p>
            </div>
          </footer>
          {variant === "app" && <BottomNav />}
        </AuthProvider>
      </body>
    </html>
  );
}
