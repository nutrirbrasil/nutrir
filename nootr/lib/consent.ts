import { SITE_URL } from "@/lib/site";

// Consentimento de cookies. Só existe o que perguntar quando o Google Analytics
// está configurado (NEXT_PUBLIC_GA_ID): sem ele o Nootr não rastreia ninguém, e
// o aviso nem aparece.

export const GA_ID = process.env.NEXT_PUBLIC_GA_ID ?? "";

export type Consent = "granted" | "denied";

export const CONSENT_CHANGED = "nootr:consent-changed";
export const CONSENT_REOPEN = "nootr:consent-reopen";

const COOKIE = "nootr_consent";
const SIX_MONTHS = 60 * 60 * 24 * 180;

/** No domínio de verdade a escolha vale para o site e para o app (subdomínio). */
function domainAttribute(): string {
  const host = new URL(SITE_URL).hostname.replace(/^www\./, "");
  const current = window.location.hostname;
  const shared = host.includes(".") && (current === host || current.endsWith(`.${host}`));
  return shared ? `; domain=.${host}` : "";
}

export function readConsent(): Consent | null {
  const match = document.cookie.match(new RegExp(`(?:^|; )${COOKIE}=(granted|denied)`));
  return match ? (match[1] as Consent) : null;
}

export function saveConsent(value: Consent): void {
  const secure = window.location.protocol === "https:" ? "; secure" : "";
  document.cookie = `${COOKIE}=${value}; path=/; max-age=${SIX_MONTHS}; samesite=lax${domainAttribute()}${secure}`;
  window.dispatchEvent(new Event(CONSENT_CHANGED));
}

/** Ao recusar depois de ter aceitado: apaga os cookies do Analytics. */
export function clearAnalyticsCookies(): void {
  const names = document.cookie.split("; ").map((c) => c.split("=")[0]);
  for (const name of names.filter((n) => n === "_ga" || n.startsWith("_ga_"))) {
    for (const domain of ["", domainAttribute()]) {
      document.cookie = `${name}=; path=/; max-age=0${domain}`;
    }
  }
}
