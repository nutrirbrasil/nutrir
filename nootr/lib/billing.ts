// Ajudas do pagamento no navegador. Quem decide se a pessoa tem acesso é sempre
// o servidor (backend/app/services/billing.py), aqui é só pra levar à tela certa.
import { nootrApi } from "@/lib/api";
import type { BillingCycle } from "@/lib/plan";

// Só o "tem acesso" fica lembrado: quem ainda não pagou é conferido de novo.
let userWithAccess: string | null = null;

export function knownAccess(userId: string): boolean {
  return userWithAccess === userId;
}

export async function checkAccess(token: string, userId: string): Promise<boolean> {
  if (knownAccess(userId)) return true;
  try {
    const { active } = await nootrApi.billing.status(token);
    if (active) userWithAccess = userId;
    return active;
  } catch {
    // Sem resposta, a tela abre: se faltar assinatura, a API recusa do mesmo jeito.
    return true;
  }
}

/** Leva para a página de pagamento do Stripe. */
export async function goToCheckout(token: string, cycle: BillingCycle, returnTo: "onboarding" | "plano") {
  const { url } = await nootrApi.billing.checkout(token, { cycle, return_to: returnTo });
  window.location.assign(url);
}

export type CheckoutReturn = {
  result: "success" | "cancel" | null;
  sessionId: string | null;
  fromPortal: boolean;
};

/** O que o Stripe pôs no endereço quando devolveu a pessoa ao app. */
export function readCheckoutReturn(): CheckoutReturn {
  if (typeof window === "undefined") return { result: null, sessionId: null, fromPortal: false };
  const params = new URLSearchParams(window.location.search);
  const result = params.get("checkout");
  return {
    result: result === "success" || result === "cancel" ? result : null,
    sessionId: params.get("session_id"),
    fromPortal: params.get("portal") === "voltou",
  };
}

/** Situação da assinatura, relendo no Stripe o que acabou de ser pago ou mudado. */
export async function loadBilling(token: string, returned: CheckoutReturn) {
  try {
    if (returned.result === "success" && returned.sessionId) {
      return await nootrApi.billing.sync(token, returned.sessionId);
    }
    if (returned.fromPortal) return await nootrApi.billing.refresh(token);
  } catch {
    // Cai para a situação normal: o aviso do Stripe ainda pode ter gravado.
  }
  return nootrApi.billing.status(token);
}

/** Tira o retorno do Stripe do endereço, pra recarregar não repetir o aviso. */
export function clearCheckoutReturn() {
  if (window.location.search) window.history.replaceState(null, "", window.location.pathname);
}
