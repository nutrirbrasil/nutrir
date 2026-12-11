"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Image from "next/image";
import { NooLoader } from "@/components/Loaders";
import { NooChat } from "@/components/NooChat";
import { SubstitutionPanel } from "@/components/SubstitutionPanel";
import { RequireAuth } from "@/components/RequireAuth";
import { PageHeader } from "@/components/PageHeader";
import { nootrApi } from "@/lib/api";
import type { Meal, NooConversation } from "@/lib/types";

function SubstituirContent({ token }: { token: string }) {
  const [meals, setMeals] = useState<Meal[]>([]);
  // Template original (sem os ajustes de hoje), só pros exemplos do Noo: um
  // alimento que já saiu da dieta hoje (troca manual ou do próprio Noo) não
  // faz sentido como sugestão de "não comi X", ver NooChat.buildSuggestions.
  const [originalMeals, setOriginalMeals] = useState<Meal[]>([]);
  const [loading, setLoading] = useState(true);
  // Só quando o servidor confirma: falha ao carregar não é "sem dieta".
  const [noDiet, setNoDiet] = useState(false);
  const [preloaded, setPreloaded] = useState<{ token: string; conversation: NooConversation }>();

  const manualRef = useRef<HTMLDivElement>(null);
  // Sobe a cada uso de IA no ajuste manual, pro contador do Noo acompanhar.
  const [manualUses, setManualUses] = useState(0);

  // Quem chega por um dos 3 cartões da Homepage cai direto na função escolhida.
  useEffect(() => {
    if (loading || !new URLSearchParams(window.location.search).has("acao")) return;
    manualRef.current?.scrollIntoView({ block: "start" });
  }, [loading]);

  const load = useCallback(
    () =>
      nootrApi
        .getTodayDiet(token)
        .then((data) => {
          setNoDiet(data.needs_setup);
          setMeals(data.diet?.meals ?? []);
          setOriginalMeals(data.original_diet?.meals ?? data.diet?.meals ?? []);
        })
        .catch(() => {
          // sem dieta: o painel manual mostra o estado vazio com CTA
        }),
    [token]
  );

  useEffect(() => {
    let active = true;
    // A conversa vem junto, pra tela de espera cobrir as duas coisas. Se ela
    // falhar, o próprio chat tenta de novo e avisa.
    const conversation = nootrApi.noo
      .getConversation(token)
      .then((c) => active && setPreloaded({ token, conversation: c }))
      .catch(() => {});
    Promise.all([load(), conversation]).finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [load, token]);

  if (loading) return <NooLoader />;

  return (
    <div>
      <PageHeader
        compact
        badge={<Image src="/noo-icon.png" alt="" width={56} height={56} className="h-11 w-11 sm:h-14 sm:w-14" />}
        title="Noo"
        subtitle="Comeu ou vai comer algo fora do plano, ou está sem um alimento? O Nootr ajusta o resto do dia."
      />
      <div className="mt-4 space-y-6 sm:mt-10">
        {/* Recarrega a dieta quando o Noo aplica alguma mudança, pro painel
            manual (que trabalha em cima das refeições de hoje) não continuar
            com a versão antiga. */}
        <NooChat
          token={token}
          preloaded={preloaded}
          onApplied={load}
          meals={originalMeals}
          currentMeals={meals}
          usageVersion={manualUses}
          noDiet={noDiet}
        />

        <div ref={manualRef} className="scroll-mt-24">
          <p className="label-caps mb-1">Ajuste manual</p>
          <p className="mb-4 text-xs text-nootr-faint">
            Cada ajuste ou busca de opções conta no mesmo limite diário do Noo.
          </p>
          <SubstitutionPanel token={token} meals={meals} onAiUse={() => setManualUses((n) => n + 1)} />
        </div>
      </div>
    </div>
  );
}

export default function SubstituirPage() {
  return (
    <RequireAuth fallback={<NooLoader />}>{(token) => <SubstituirContent token={token} />}</RequireAuth>
  );
}
