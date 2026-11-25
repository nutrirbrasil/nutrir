"use client";

import { useState } from "react";
import Link from "next/link";
import { PlanCard } from "@/components/PlanCard";
import {
  BASIC_FEATURES,
  PRO_FEATURES,
  PRO_SOON,
  PRO_BONUS,
  PRO_ANNUAL_BILLING_NOTE,
  PLAN_PRICES,
  formatPlanPrice,
  NUTRITIONIST_DISCOUNT_PCT_ANNUAL,
  type BillingCycle,
} from "@/lib/plan";
import { Reveal } from "./Reveal";
import { FullBleed } from "./FullBleed";
import { appUrl } from "@/lib/site";

const ANNUAL_OFF = Math.round((1 - PLAN_PRICES.pro.anual / PLAN_PRICES.pro.mensal) * 100);

export function Pricing() {
  const [cycle, setCycle] = useState<BillingCycle>("anual");

  return (
    <FullBleed id="planos" className="scroll-mt-16 bg-nootr-coal">
      <div className="h-px w-full bg-gradient-to-r from-transparent via-nootr-orange to-transparent" />
      <div className="mx-auto max-w-5xl px-5 py-20 sm:py-28">
        <Reveal>
          <p className="num text-[10px] uppercase tracking-caps text-nootr-orangeSoft">
            Diversas soluções, uma assinatura
          </p>
          <h2 className="mt-3 max-w-2xl font-display text-4xl leading-[1.05] text-nootr-white sm:text-5xl">
            Criado por <span className="text-nootr-orangeSoft">nutricionista</span>, pensado pro seu{" "}
            <span className="text-nootr-orangeSoft">bolso</span>.
          </h2>
          <p className="mt-5 max-w-xl text-[15px] leading-relaxed text-nootr-muted">
            Nosso objetivo nunca foi substituir o profissional, mas ser uma{" "}
            <em className="text-nootr-white">ferramenta complementar</em>. Por isso os planos custam
            menos que 10% do valor de uma consulta.
          </p>
          <p className="num mt-4 inline-flex items-center gap-2 text-[10px] uppercase tracking-caps text-nootr-gold">
            <span className="h-1.5 w-1.5 rounded-full bg-nootr-gold" />
            {ANNUAL_OFF}% de economia no Pro anual
          </p>
        </Reveal>

        <div className="mt-12 grid grid-cols-1 items-stretch gap-4 sm:grid-cols-2">
          <Reveal>
            <PlanCard
              name="Basic"
              price={formatPlanPrice("basic")}
              features={BASIC_FEATURES}
              cta={
                <Link href={appUrl("/login")} className="btn-secondary block w-full text-center">
                  Começar com o Basic
                </Link>
              }
            />
          </Reveal>
          <Reveal delay={120}>
            <PlanCard
              name="Pro"
              price={formatPlanPrice("pro", cycle)}
              billingNote={cycle === "anual" ? PRO_ANNUAL_BILLING_NOTE : undefined}
              cycleToggle={{ value: cycle, onChange: setCycle }}
              badge="Mais escolhido"
              highlighted
              features={PRO_FEATURES}
              soon={PRO_SOON}
              bonus={PRO_BONUS}
              cta={
                <Link href={appUrl("/login")} className="btn-primary block w-full text-center">
                  Começar com o Pro
                </Link>
              }
            />
          </Reveal>
        </div>

        <Reveal delay={80}>
          <Link
            href={appUrl("/nootricionista")}
            className="group mt-6 flex flex-col gap-3 rounded-md border border-nootr-line bg-nootr-black/50 p-5 transition-colors hover:border-nootr-orange/60 sm:flex-row sm:items-center sm:justify-between"
          >
            <p className="text-sm leading-relaxed text-nootr-muted">
              <strong className="text-nootr-white">Parceria com a nutricionista cofundadora.</strong>{" "}
              Assinantes Pro têm até {NUTRITIONIST_DISCOUNT_PCT_ANNUAL}% de desconto em consultas.
            </p>
            <span className="shrink-0 text-sm font-semibold text-nootr-orangeSoft transition-transform group-hover:translate-x-0.5">
              Saiba mais →
            </span>
          </Link>
        </Reveal>
      </div>
    </FullBleed>
  );
}
