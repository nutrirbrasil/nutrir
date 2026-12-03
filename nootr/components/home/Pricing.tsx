"use client";

import { useState } from "react";
import Link from "next/link";
import { PricingCard } from "@/components/PricingCard";
import type { BillingCycle } from "@/lib/plan";
import { Reveal } from "./Reveal";
import { FullBleed } from "./FullBleed";
import { appUrl } from "@/lib/site";

export function Pricing() {
  const [cycle, setCycle] = useState<BillingCycle>("anual");

  return (
    <FullBleed id="planos" className="scroll-mt-16 bg-nootr-coal">
      <div className="h-px w-full bg-gradient-to-r from-transparent via-nootr-orange to-transparent" />
      <div className="mx-auto max-w-4xl px-5 py-20 sm:py-28">
        <Reveal>
          <div className="text-center">
            <p className="num text-[10px] uppercase tracking-caps text-nootr-orangeSoft">
              Diversas soluções, uma assinatura
            </p>
            <h2 className="mx-auto mt-3 max-w-2xl font-display text-4xl leading-[1.05] text-nootr-white sm:text-5xl">
              Criado por <span className="text-nootr-orangeSoft">nutricionista</span>, pensado pro seu{" "}
              <span className="text-nootr-orangeSoft">bolso</span>.
            </h2>
            <p className="mx-auto mt-5 max-w-xl text-[15px] leading-relaxed text-nootr-muted">
              Nosso objetivo nunca foi substituir o profissional, mas ser uma{" "}
              <em className="text-nootr-white">ferramenta complementar</em>. Por isso, no anual, o mês
              custa menos que 10% do valor de uma consulta.
            </p>
          </div>
        </Reveal>

        <Reveal delay={100}>
          <div className="mt-12">
            <PricingCard
              bonus
              cycle={cycle}
              onCycleChange={setCycle}
              action={
                <Link href={appUrl("/login?modo=cadastro")} className="btn-primary w-full rounded-xl py-4 text-base">
                  Começar agora <span aria-hidden>→</span>
                </Link>
              }
            />
          </div>
        </Reveal>
      </div>
    </FullBleed>
  );
}
