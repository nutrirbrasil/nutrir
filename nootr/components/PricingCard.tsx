"use client";

import type { ReactNode } from "react";
import { Icon } from "@/components/Icon";
import {
  ANNUAL_OFF, ANNUAL_TOTAL, PLAN_BONUS, PLAN_PRICES, formatCurrency, type BillingCycle,
} from "@/lib/plan";

const CYCLES: { id: BillingCycle; label: string }[] = [
  { id: "anual", label: "Anual" },
  { id: "mensal", label: "Mensal" },
];

/** Hoje em "dd/mm", no horário do Brasil. */
function today(): string {
  return new Intl.DateTimeFormat("pt-BR", {
    timeZone: "America/Sao_Paulo",
    day: "2-digit",
    month: "2-digit",
  }).format(new Date());
}

/**
 * A assinatura do Nootr num cartão só: o preço (com a chave Anual/Mensal) num
 * painel claro e, com `bonus` (quem ainda vai assinar), o bônus no escuro. No
 * celular o preço vem primeiro, no computador fica à direita. `action` é o
 * botão de cada tela.
 */
export function PricingCard({
  cycle,
  onCycleChange,
  action,
  bonus = false,
}: {
  cycle: BillingCycle;
  onCycleChange: (cycle: BillingCycle) => void;
  action: ReactNode;
  bonus?: boolean;
}) {
  const annual = cycle === "anual";

  return (
    <div
      className={`overflow-hidden rounded-3xl border border-nootr-line bg-nootr-card text-left shadow-[0_40px_80px_-40px_rgba(247,98,21,0.35)] ${
        bonus ? "md:grid md:grid-cols-2" : "mx-auto max-w-md"
      }`}
    >
      <div className="flex flex-col justify-center bg-nootr-white p-6 text-nootr-black sm:p-8 md:order-2">
        <div role="group" aria-label="Forma de cobrança" className="grid grid-cols-2 gap-1 rounded-2xl bg-nootr-black/[0.06] p-1">
          {CYCLES.map(({ id, label }) => (
            <button
              key={id}
              type="button"
              aria-pressed={cycle === id}
              onClick={() => onCycleChange(id)}
              className={`flex items-center justify-center gap-2 rounded-xl py-2.5 text-sm font-semibold transition-colors ${
                cycle === id ? "bg-nootr-black text-nootr-white" : "text-nootr-inkMuted hover:text-nootr-black"
              }`}
            >
              {label}
              {id === "anual" && (
                <span className="num rounded-md bg-nootr-orange px-1.5 py-0.5 text-[10px] text-nootr-white">
                  -{ANNUAL_OFF}%
                </span>
              )}
            </button>
          ))}
        </div>

        <p className="num mt-7 text-xs font-semibold text-nootr-orangeDeep">
          {annual ? "Melhor valor no anual" : "Sem compromisso longo"}
        </p>
        <p className="mt-3 flex flex-wrap items-baseline gap-x-2">
          <span className="font-sans text-5xl font-bold tracking-tight tabular-nums sm:text-6xl">
            {formatCurrency(PLAN_PRICES[cycle])}
          </span>
          <span className="text-base text-nootr-inkMuted">/mês</span>
        </p>
        <p className="mt-2 text-sm text-nootr-inkMuted">
          {annual ? `${formatCurrency(ANNUAL_TOTAL)} cobrados anualmente` : "Cobrado mês a mês"}
        </p>

        <div className="mt-7">{action}</div>
        <p className="mt-4 text-center text-xs text-nootr-inkMuted">✓ Cancele quando quiser</p>
      </div>

      {bonus && (
        <div className="flex flex-col justify-center p-6 sm:p-8 md:order-1">
          <h3 className="font-display text-2xl leading-tight text-nootr-white">Bônus por tempo limitado</h3>
          <p className="mt-1.5 text-sm text-nootr-muted">
            Assine até dia{" "}
            {/* O servidor e o navegador podem estar em dias diferentes na virada. */}
            <span className="font-semibold text-nootr-orangeSoft" suppressHydrationWarning>
              {today()}
            </span>
          </p>
          <ul className="mt-5 space-y-3">
            {PLAN_BONUS.map((item) => (
              <li
                key={item.lead}
                className="flex gap-3.5 rounded-2xl border border-nootr-line bg-nootr-black/50 p-4"
              >
                <Icon name={item.icon} size={28} strokeWidth={1.7} className="mt-0.5 shrink-0 text-nootr-orange" />
                <p className="text-[13px] leading-relaxed text-nootr-muted sm:text-sm">
                  <strong className="font-semibold text-nootr-white">{item.lead}</strong> {item.text}
                </p>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
