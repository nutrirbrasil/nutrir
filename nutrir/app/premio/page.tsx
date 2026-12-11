"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useProfile } from "@/lib/profile-context";
import { useRequireLogin } from "@/lib/use-require-login";

const PRIZE_CODE = "PREMIO";

type PrizeState = "loading" | "available" | "used" | "error";

export default function PremioPage() {
  const { ready } = useRequireLogin();
  const { session } = useProfile();
  const [state, setState] = useState<PrizeState>("loading");
  const [copied, setCopied] = useState(false);
  const token = session?.access_token;

  useEffect(() => {
    if (!ready || !token) return;
    let cancelled = false;

    fetch(`/api/nutrir/coupons/check?code=${PRIZE_CODE}`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then((res) => res.json() as Promise<{ valid: boolean; error?: string }>)
      .then((data) => {
        if (cancelled) return;
        if (data.valid) setState("available");
        else if (data.error?.toLowerCase().includes("já foi usado")) setState("used");
        else setState("error");
      })
      .catch(() => {
        if (!cancelled) setState("error");
      });

    return () => {
      cancelled = true;
    };
  }, [ready, token]);

  async function copyCode() {
    try {
      await navigator.clipboard.writeText(PRIZE_CODE);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      /* sem permissão de área de transferência, o código segue visível na tela */
    }
  }

  if (!ready) {
    return <p className="px-4 py-16 text-center text-sm text-nutrir-ink/60">Carregando…</p>;
  }

  return (
    <div className="mx-auto max-w-xl px-4 py-10 md:py-16">
      <div className="card space-y-6 text-center">
        <p className="text-xs font-bold uppercase tracking-[0.22em] text-nutrir-burgundy dark:text-nutrir-nude">
          Pedido premiado
        </p>

        {state === "loading" && <p className="text-sm text-nutrir-ink/60">Conferindo seu prêmio…</p>}

        {state === "available" && (
          <>
            <h1 className="font-display text-3xl font-bold text-nutrir-ink md:text-4xl">Parabéns!</h1>
            <p className="text-base text-nutrir-ink/80">
              Você ganhou <strong>1 suco de laranja</strong> para o seu próximo pedido.
            </p>

            <div className="rounded-2xl border-2 border-dashed border-nutrir-burgundy/40 bg-nutrir-canvas-alt px-4 py-5">
              <p className="text-xs font-bold uppercase tracking-widest text-nutrir-ink/60">Seu cupom</p>
              <p className="mt-1 font-display text-4xl font-bold tracking-widest text-nutrir-burgundy dark:text-nutrir-nude">
                {PRIZE_CODE}
              </p>
              <button
                type="button"
                onClick={copyCode}
                className="mt-3 text-xs font-bold uppercase text-nutrir-burgundy hover:underline dark:text-nutrir-nude"
              >
                {copied ? "Copiado" : "Copiar cupom"}
              </button>
            </div>

            <ol className="space-y-2 text-left text-sm text-nutrir-ink/80">
              <li>
                <strong>1.</strong> Monte o seu próximo pedido e adicione um suco de laranja ao carrinho.
              </li>
              <li>
                <strong>2.</strong> No checkout, digite o cupom <strong>{PRIZE_CODE}</strong> e aplique.
              </li>
              <li>
                <strong>3.</strong> O suco de laranja (300 ml) sai por nossa conta.
              </li>
            </ol>

            <p className="text-xs text-nutrir-ink/60">
              Cupom válido uma única vez por conta. Se escolher o suco de 500 ml, o desconto é o valor do de
              300 ml.
            </p>

            <div className="flex flex-col gap-2 sm:flex-row sm:justify-center">
              <Link href="/sucos" className="btn-primary text-center">
                Escolher meu suco
              </Link>
              <Link href="/" className="btn-secondary text-center">
                Ver cardápio
              </Link>
            </div>
          </>
        )}

        {state === "used" && (
          <>
            <h1 className="font-display text-2xl font-bold text-nutrir-ink">Prêmio já utilizado</h1>
            <p className="text-sm text-nutrir-ink/75">
              O cupom {PRIZE_CODE} já foi usado nesta conta. Ele vale uma única vez por conta, mas você
              continua sendo bem-vindo para pedir de novo.
            </p>
            <Link href="/" className="btn-primary inline-block">
              Ver cardápio
            </Link>
          </>
        )}

        {state === "error" && (
          <>
            <h1 className="font-display text-2xl font-bold text-nutrir-ink">Não foi possível conferir</h1>
            <p className="text-sm text-nutrir-ink/75">
              Tente abrir esta página de novo em alguns instantes. Se o problema continuar, fale com a gente
              pelo WhatsApp.
            </p>
          </>
        )}
      </div>
    </div>
  );
}
