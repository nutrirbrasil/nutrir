"use client";

import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useAuth } from "@/components/AuthProvider";
import { Icon } from "@/components/Icon";
import { DietIcon } from "@/components/DietIcon";

/** Telas do app em que a barra não aparece (ainda não há "dentro do app"). */
const HIDDEN_ON = ["/login", "/onboarding", "/redefinir-senha"];

const ITEMS = [
  { href: "/", label: "Homepage", active: (p: string) => p === "/" || p === "/inicio", icon: "home" as const },
  { href: "/dieta", label: "Dieta", active: (p: string) => p.startsWith("/dieta"), icon: "diet" as const },
  { href: "/substituir", label: "Noo", active: (p: string) => p.startsWith("/substituir"), icon: null },
];

/** Barra de navegação fixa na parte de baixo do app (Homepage, Dieta e Noo), como
 * no Dalea. Só aparece com a pessoa logada. */
export function BottomNav() {
  const pathname = usePathname();
  const { session } = useAuth();
  if (!session || HIDDEN_ON.some((p) => pathname.startsWith(p))) return null;

  return (
    <nav
      aria-label="Navegação principal"
      className="pointer-events-none fixed inset-x-0 bottom-0 z-40 flex justify-center px-4 pb-[max(0.75rem,env(safe-area-inset-bottom))]"
    >
      <ul className="pointer-events-auto flex w-full max-w-sm gap-1 rounded-2xl border border-nootr-line bg-nootr-coal/90 p-1.5 shadow-[0_20px_50px_-12px_rgba(0,0,0,0.9)] backdrop-blur-md">
        {ITEMS.map((item) => {
          const on = item.active(pathname);
          return (
            <li key={item.href} className="flex-1">
              <Link
                href={item.href}
                aria-current={on ? "page" : undefined}
                className={`flex flex-col items-center gap-1 rounded-xl px-3 py-2 text-[11px] font-semibold transition-colors duration-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-nootr-orangeSoft ${
                  on ? "bg-nootr-orange text-nootr-white" : "text-nootr-muted hover:text-nootr-white"
                }`}
              >
                {item.icon === "diet" ? (
                  <DietIcon size={26} className={on ? "" : "opacity-80"} />
                ) : item.icon ? (
                  <span
                    className={`flex h-[26px] w-[26px] items-center justify-center rounded-md bg-nootr-orange text-nootr-white ${
                      on ? "" : "opacity-80"
                    }`}
                  >
                    <Icon name={item.icon} size={22} strokeWidth={1.8} />
                  </span>
                ) : (
                  <Image
                    src="/noo-icon.png"
                    alt=""
                    width={26}
                    height={26}
                    className={`h-[26px] w-[26px] ${on ? "" : "opacity-80"}`}
                  />
                )}
                {item.label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
