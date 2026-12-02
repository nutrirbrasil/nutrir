"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  CONSENT_CHANGED, CONSENT_REOPEN, GA_ID, clearAnalyticsCookies, readConsent, saveConsent, type Consent,
} from "@/lib/consent";

declare global {
  interface Window {
    dataLayer?: unknown[];
    gtag?: (...args: unknown[]) => void;
  }
}

/** Nunca medidas: o link de nova senha carrega um código de acesso no endereço. */
const UNTRACKED = ["/redefinir-senha"];

/** Endereço sem busca nem "#": é ali que viajam códigos de login. */
function cleanUrl(url: string): string {
  try {
    const { origin, pathname } = new URL(url);
    return `${origin}${pathname}`;
  } catch {
    return "";
  }
}

function startAnalytics() {
  if (window.gtag) return;
  window.dataLayer = window.dataLayer ?? [];
  // O gtag.js exige o objeto `arguments`, não um array.
  window.gtag = function gtag() {
    // eslint-disable-next-line prefer-rest-params
    window.dataLayer!.push(arguments);
  };
  window.gtag("js", new Date());
  window.gtag("set", { page_location: cleanUrl(window.location.href), page_referrer: cleanUrl(document.referrer) });
  window.gtag("config", GA_ID, {
    send_page_view: false,
    allow_google_signals: false,
    allow_ad_personalization_signals: false,
  });
  const script = document.createElement("script");
  script.async = true;
  script.src = `https://www.googletagmanager.com/gtag/js?id=${encodeURIComponent(GA_ID)}`;
  document.head.appendChild(script);
}

/** Aviso de cookies e Google Analytics. Nada é carregado antes do "Aceitar". */
export function Analytics({ aboveNav = false }: { aboveNav?: boolean }) {
  const pathname = usePathname();
  // `undefined`: ainda não lemos o cookie (o servidor não sabe a escolha).
  const [consent, setConsent] = useState<Consent | null | undefined>(undefined);
  const [reopened, setReopened] = useState(false);

  useEffect(() => {
    const sync = () => setConsent(readConsent());
    const reopen = () => setReopened(true);
    sync();
    window.addEventListener(CONSENT_CHANGED, sync);
    window.addEventListener(CONSENT_REOPEN, reopen);
    return () => {
      window.removeEventListener(CONSENT_CHANGED, sync);
      window.removeEventListener(CONSENT_REOPEN, reopen);
    };
  }, []);

  useEffect(() => {
    if (!GA_ID || consent !== "granted" || UNTRACKED.includes(pathname)) return;
    startAnalytics();
    const page_location = cleanUrl(window.location.href);
    // Espera o título da página nova entrar no documento.
    const timer = setTimeout(() => {
      window.gtag?.("set", { page_location });
      window.gtag?.("event", "page_view", { page_location, page_title: document.title });
    }, 300);
    return () => clearTimeout(timer);
  }, [consent, pathname]);

  if (!GA_ID || consent === undefined || (consent !== null && !reopened)) return null;

  function choose(value: Consent) {
    const revoked = consent === "granted" && value === "denied";
    saveConsent(value);
    setReopened(false);
    if (revoked) {
      clearAnalyticsCookies();
      // Recarrega pra tirar o script do Google da página.
      window.location.reload();
    }
  }

  return (
    <div
      role="dialog"
      aria-label="Aviso de cookies"
      className={`no-print fixed inset-x-0 z-[60] px-4 ${aboveNav ? "bottom-24" : "bottom-4"}`}
    >
      <div className="rise-in mx-auto flex max-w-2xl flex-col gap-4 rounded-2xl border border-nootr-line bg-nootr-coal p-5 shadow-[0_20px_50px_-12px_rgba(0,0,0,0.9)] sm:flex-row sm:items-center">
        <p className="text-sm leading-relaxed text-nootr-muted">
          Usamos o Google Analytics para entender como o Nootr é usado. Os cookies dele só são
          ligados se você aceitar.{" "}
          <Link href="/privacidade" className="text-nootr-orangeSoft hover:underline">
            Saiba mais
          </Link>
        </p>
        <div className="flex shrink-0 gap-2">
          <button type="button" onClick={() => choose("denied")} className="btn-secondary flex-1 py-3 sm:py-2.5">
            Recusar
          </button>
          <button type="button" onClick={() => choose("granted")} className="btn-primary flex-1 py-3 sm:py-2.5">
            Aceitar
          </button>
        </div>
      </div>
    </div>
  );
}

/** Link do rodapé para mudar a escolha. Some quando não há Analytics. */
export function CookiePreferencesButton() {
  if (!GA_ID) return null;
  return (
    <button
      type="button"
      onClick={() => window.dispatchEvent(new Event(CONSENT_REOPEN))}
      className="tap transition-colors hover:text-nootr-white"
    >
      Cookies
    </button>
  );
}
