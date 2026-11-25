"use client";

import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useAuth } from "@/components/AuthProvider";
import { HamburgerMenu } from "@/components/HamburgerMenu";
import { LanguageMenu } from "@/components/LanguageMenu";
import { appUrl } from "@/lib/site";

/** `site`: página de vendas (logo, idioma e "Registrar minha dieta"). `app`: o aplicativo, só com o logo e o
 * menu da conta: a navegação Homepage, Dieta e Noo fica na barra de baixo (ver BottomNav). */
export function Navbar({ variant = "app" }: { variant?: "site" | "app" }) {
  const router = useRouter();
  const { session, signOut } = useAuth();

  async function handleSignOut() {
    await signOut();
    router.push("/login");
  }

  return (
    <header className="sticky top-0 z-50 border-b border-nootr-line bg-nootr-black/85 backdrop-blur-md">
      <div className="mx-auto flex max-w-5xl items-center justify-between px-5 py-4">
        <Link href="/" className="group flex shrink-0 items-center gap-2 sm:gap-2.5">
          <Image src="/logo.png" alt="" width={32} height={32} priority className="h-8 w-8 rounded-lg" />
          <span className="flex items-baseline gap-0.5">
            <span className="font-display text-xl font-semibold italic tracking-wide text-nootr-white sm:text-2xl">
              Nootr
            </span>
            <span className="text-xl not-italic leading-none text-nootr-orange transition-colors group-hover:text-nootr-orangeSoft sm:text-2xl">
              .
            </span>
          </span>
        </Link>
        <nav className="flex items-center gap-0.5 sm:gap-1">
          {variant === "site" ? (
            <div className="flex items-center gap-1 sm:gap-3">
              <LanguageMenu />
              <Link
                href={appUrl("/login?modo=cadastro")}
                className="btn-primary gap-1.5 whitespace-nowrap px-2.5 py-2 text-[12px] sm:gap-2 sm:px-4 sm:text-[13px]"
              >
                Registrar minha dieta
                <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden>
                  <path d="M3 8h10M9 4l4 4-4 4" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </Link>
            </div>
          ) : session ? (
            <HamburgerMenu onSignOut={handleSignOut} />
          ) : (
            <Link
              href="/login"
              className="rounded-lg border border-nootr-orange/60 px-4 py-1.5 text-[13px] font-semibold text-nootr-white transition-all hover:bg-nootr-orange"
            >
              Entrar
            </Link>
          )}
        </nav>
      </div>
    </header>
  );
}
