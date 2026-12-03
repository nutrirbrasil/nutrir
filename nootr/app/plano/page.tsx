"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { RequireAuth } from "@/components/RequireAuth";
import { PricingCard } from "@/components/PricingCard";
import { PageHeader } from "@/components/PageHeader";
import { nootrApi } from "@/lib/api";
import {
  ANNUAL_OFF, ANNUAL_SAVINGS, NUTRITIONIST_DISCOUNT_PCT_ANNUAL, NUTRITIONIST_DISCOUNT_PCT_MONTHLY,
  PAYMENT_GRACE_DAYS, formatCurrency, type BillingCycle,
} from "@/lib/plan";
import { clearCheckoutReturn, goToCheckout, loadBilling, readCheckoutReturn } from "@/lib/billing";
import type { BillingStatus } from "@/lib/types";
import { LOADING, NootrLoader } from "@/components/Loaders";

const SUBTITLE = "Mensal ou anual, com os mesmos recursos. Troque quando quiser.";
const NOTICE = "mx-auto mt-6 max-w-md rounded-2xl border border-nootr-orange/50 bg-nootr-ember px-5 py-4 text-center text-sm leading-relaxed text-nootr-white sm:mt-8";

function formatDate(iso: string): string {
  return new Intl.DateTimeFormat("pt-BR", { timeZone: "America/Sao_Paulo" }).format(new Date(iso));
}

/** Abre uma página do Stripe (portal ou fatura) a partir de um botão. */
function useStripePage() {
  const [opening, setOpening] = useState(false);
  const [error, setError] = useState("");

  // Voltar do Stripe pelo navegador restaura a página como estava.
  useEffect(() => {
    const restore = () => setOpening(false);
    window.addEventListener("pageshow", restore);
    return () => window.removeEventListener("pageshow", restore);
  }, []);

  async function open(getUrl: () => Promise<{ url: string }>) {
    setError("");
    setOpening(true);
    try {
      const { url } = await getUrl();
      window.location.assign(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu para abrir o pagamento. Tente de novo.");
      setOpening(false);
    }
  }

  return { opening, error, open };
}

/** Renovação que falhou: as funções ficam pausadas até o pagamento. Nunca oferece
 * assinar de novo, senão a pessoa seria cobrada duas vezes. */
function PendingPayment({ token }: { token: string }) {
  const { opening, error, open } = useStripePage();

  return (
    <div className="card mx-auto mt-6 max-w-md text-center sm:mt-8">
      <h2 className="font-display text-2xl text-nootr-white">Seu pagamento está pendente</h2>
      <p className="mt-3 text-sm leading-relaxed text-nootr-muted">
        Não conseguimos cobrar a renovação, por isso as funções estão pausadas. Pague para voltar a usar.
        Sem pagamento em {PAYMENT_GRACE_DAYS} dias, a assinatura é cancelada.
      </p>
      {error && <p role="alert" className="mt-3 text-sm text-nootr-orangeSoft">{error}</p>}
      <button
        type="button"
        onClick={() => open(() => nootrApi.billing.pay(token))}
        disabled={opening}
        className="btn-primary mt-5 w-full py-3"
      >
        {opening ? "Abrindo…" : "Pagar agora"}
      </button>
      <button
        type="button"
        onClick={() => open(() => nootrApi.billing.portal(token))}
        disabled={opening}
        className="btn-secondary mt-2 w-full py-3"
      >
        Atualizar cartão ou cancelar
      </button>
      <p className="mt-3 text-xs text-nootr-faint">
        Já pagou?{" "}
        <button type="button" onClick={() => window.location.reload()} className="tap underline hover:text-nootr-white">
          Conferir de novo
        </button>
      </p>
    </div>
  );
}

/** Convite para quem paga mensal. O valor com o abatimento é calculado e
 * mostrado pelo Stripe, antes de a pessoa confirmar. */
function AnnualOffer({ token }: { token: string }) {
  const { opening, error, open } = useStripePage();

  return (
    <div className="mx-auto mt-4 max-w-md rounded-2xl border border-nootr-orange/50 bg-nootr-ember px-5 py-5 text-center">
      <h2 className="font-display text-xl text-nootr-white">
        Economize {formatCurrency(ANNUAL_SAVINGS)} por ano
      </h2>
      <p className="mt-2 text-sm leading-relaxed text-nootr-muted">
        Mude para o anual: o que sobrar do mês que você já pagou é abatido na hora. O desconto nas
        consultas com a nutricionista também sobe de {NUTRITIONIST_DISCOUNT_PCT_MONTHLY}% para{" "}
        {NUTRITIONIST_DISCOUNT_PCT_ANNUAL}%.
      </p>
      {error && <p role="alert" className="mt-3 text-sm text-nootr-orangeSoft">{error}</p>}
      <button
        type="button"
        onClick={() => open(() => nootrApi.billing.upgrade(token))}
        disabled={opening}
        className="btn-primary mt-4 w-full py-3"
      >
        {opening ? "Abrindo…" : "Mudar para o anual"}
      </button>
      <p className="mt-3 text-xs text-nootr-faint">Você vê o valor exato antes de confirmar.</p>
    </div>
  );
}

/** Assinatura em vigor: o que está valendo e a porta para o portal do Stripe,
 * onde se troca de plano, se atualiza o cartão e se cancela. */
function ActiveSubscription({ token, billing }: { token: string; billing: BillingStatus }) {
  const { opening, error, open } = useStripePage();

  if (billing.is_admin && !billing.billing_cycle) {
    return (
      <div className="card mx-auto mt-6 max-w-md text-center sm:mt-8">
        <p className="text-sm text-nootr-white">Conta de administrador: acesso liberado, sem cobrança.</p>
      </div>
    );
  }

  return (
    <div className="card mx-auto mt-6 max-w-md text-center sm:mt-8">
      <p className="label-caps">Seu plano</p>
      <p className="font-display text-2xl text-nootr-white">
        {billing.billing_cycle === "anual" ? "Anual" : "Mensal"}
      </p>
      {billing.current_period_end && (
        <p className="mt-2 text-sm text-nootr-muted">
          {billing.cancel_at_period_end ? "Cancelado. Você usa até " : "Próxima cobrança em "}
          {formatDate(billing.current_period_end)}.
        </p>
      )}
      {error && <p role="alert" className="mt-3 text-sm text-nootr-orangeSoft">{error}</p>}
      <button
        type="button"
        onClick={() => open(() => nootrApi.billing.portal(token))}
        disabled={opening}
        className="btn-primary mt-5 w-full py-3"
      >
        {opening ? "Abrindo…" : "Gerenciar assinatura"}
      </button>
      <p className="mt-3 text-xs text-nootr-faint">Trocar de plano, atualizar o cartão ou cancelar.</p>
    </div>
  );
}

/** Menu "Assinatura". Com o pagamento ligado: assinar (quem ainda não assina) ou
 * gerenciar. Desligado: só troca a escolha entre mensal e anual. */
function PlanoContent({ token }: { token: string }) {
  const router = useRouter();
  const [returned] = useState(readCheckoutReturn);
  const [billing, setBilling] = useState<BillingStatus | null>(null);
  const [current, setCurrent] = useState<BillingCycle | null>(null);
  const [cycle, setCycle] = useState<BillingCycle>("anual");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    Promise.all([nootrApi.getProfile(token), loadBilling(token, returned)])
      .then(([profile, status]) => {
        if (!active) return;
        // Conta nova que ainda não pagou assina dentro do cadastro.
        if (status.enabled && !status.active && !status.payment_pending && !profile.has_profile) {
          router.replace("/onboarding");
          return;
        }
        setBilling(status);
        setCurrent(profile.billing_cycle);
        setCycle(profile.billing_cycle);
        setLoading(false);
        clearCheckoutReturn();
      })
      .catch(() => {
        if (!active) return;
        setError("Não foi possível carregar seu plano.");
        setLoading(false);
      });
    return () => {
      active = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  useEffect(() => {
    const restore = () => setSaving(false);
    window.addEventListener("pageshow", restore);
    return () => window.removeEventListener("pageshow", restore);
  }, []);

  async function save() {
    setError("");
    setSaving(true);
    try {
      const updated = await nootrApi.updateProfile(token, { billing_cycle: cycle });
      setCurrent(updated.billing_cycle);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu para trocar de plano. Tente de novo.");
    } finally {
      setSaving(false);
    }
  }

  async function subscribe() {
    setError("");
    setSaving(true);
    try {
      await goToCheckout(token, cycle, "plano");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu para abrir o pagamento. Tente de novo.");
      setSaving(false);
    }
  }

  if (loading) return <NootrLoader message={LOADING.plano} />;

  const header = (subtitle: string) => (
    <>
      <PageHeader icon="crown" title="Assinatura" subtitle={subtitle} />
      {error && <p role="alert" className="mt-4 text-sm text-nootr-orangeSoft">{error}</p>}
    </>
  );

  if (!billing) return <div className="mx-auto max-w-3xl">{header(SUBTITLE)}</div>;

  if (billing.enabled && billing.active) {
    return (
      <div className="mx-auto max-w-3xl">
        {header("Seu acesso ao Nootr.")}
        {returned.result === "success" && (
          <p role="status" className={NOTICE}>Pagamento confirmado. Sua assinatura está ativa.</p>
        )}
        <ActiveSubscription token={token} billing={billing} />
        {billing.status === "active" && billing.billing_cycle === "mensal" && !billing.cancel_at_period_end && (
          <AnnualOffer token={token} />
        )}
        <p className="mt-6 text-center">
          <Link href="/" className="tap text-xs text-nootr-muted transition-colors hover:text-nootr-orangeSoft">
            Ir para a Homepage
          </Link>
        </p>
      </div>
    );
  }

  if (billing.enabled && billing.payment_pending) {
    return (
      <div className="mx-auto max-w-3xl">
        {header("Falta um passo para voltar a usar o Nootr.")}
        <PendingPayment token={token} />
      </div>
    );
  }

  if (billing.enabled) {
    return (
      <div className="mx-auto max-w-3xl">
        {header("Assine para usar o Nootr. Mensal ou anual, com os mesmos recursos.")}
        {returned.result === "success" && (
          <p role="status" className={NOTICE}>
            Ainda não confirmamos o pagamento. Atualize a página em alguns instantes.
          </p>
        )}
        {returned.result === "cancel" && (
          <p role="status" className={NOTICE}>Pagamento não concluído. Nada foi cobrado.</p>
        )}
        <div className="mt-6 sm:mt-8">
          <PricingCard
            bonus
            cycle={cycle}
            onCycleChange={setCycle}
            action={
              <button type="button" onClick={subscribe} disabled={saving} className="btn-primary w-full rounded-xl py-4 text-base">
                {saving ? "Abrindo o pagamento…" : `Assinar o plano ${cycle}`}
              </button>
            }
          />
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl">
      {header(SUBTITLE)}

      {current === "mensal" && (
        <p className={NOTICE}>
          Economize até <strong className="text-nootr-orangeSoft">{ANNUAL_OFF}%</strong> com o plano Anual e
          receba descontos ainda maiores em consultas nutricionais.
        </p>
      )}

      <div className={current === "mensal" ? "mt-4" : "mt-6 sm:mt-8"}>
        <PricingCard
          cycle={cycle}
          onCycleChange={setCycle}
          action={
            cycle === current ? (
              <p className="rounded-xl border border-nootr-orange bg-nootr-orange/10 py-4 text-center text-sm font-semibold text-nootr-orangeDeep">
                Seu plano atual
              </p>
            ) : (
              <button type="button" onClick={save} disabled={saving} className="btn-primary w-full rounded-xl py-4 text-base">
                {saving ? "Salvando…" : `Mudar para o ${cycle}`}
              </button>
            )
          }
        />
      </div>
    </div>
  );
}

export default function PlanoPage() {
  return (
    <RequireAuth fallback={<NootrLoader message={LOADING.plano} />}>
      {(token) => <PlanoContent token={token} />}
    </RequireAuth>
  );
}
