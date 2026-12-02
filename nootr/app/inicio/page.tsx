"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { RequireAuth } from "@/components/RequireAuth";
import { QuickActions } from "@/components/QuickActions";
import { NooComposer } from "@/components/NooComposer";
import { TodayCard } from "@/components/TodayCard";
import { StreakCard } from "@/components/StreakCard";
import { LOADING, NootrLoader } from "@/components/Loaders";
import { useAuth } from "@/components/AuthProvider";
import { nootrApi } from "@/lib/api";
import type { Diet, NooConversation } from "@/lib/types";

const loader = <NootrLoader message={LOADING.inicio} />;

type Today = {
  diet: Diet | null;
  hasPendingReview: boolean;
};

function InicioContent({ token }: { token: string }) {
  const router = useRouter();
  const { session } = useAuth();
  const [savedName, setSavedName] = useState<string | null>(null);
  const fullName = savedName || (session?.user.user_metadata?.full_name as string | undefined);
  const firstName = fullName?.trim().split(" ")[0];

  const [today, setToday] = useState<Today | null>(null);
  const [conversation, setConversation] = useState<NooConversation | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    // Mesma regra de /dieta: conta que não terminou o onboarding volta pra lá.
    Promise.all([nootrApi.getProfile(token), nootrApi.getTodayDiet(token)])
      .then(([profile, data]) => {
        if (!active) return;
        if (!profile.has_profile || !profile.pantry_complete) {
          router.replace("/onboarding");
          return;
        }
        setSavedName(profile.full_name);
        setToday({ diet: data.diet, hasPendingReview: data.has_pending_review });
        if (!data.diet) return;
        // Só depois do dia existir: é dele que vêm as refeições já feitas. A
        // tela não espera por isso, e sem a conversa só falta o contador.
        nootrApi.noo
          .getConversation(token)
          .then((chat) => active && setConversation(chat))
          .catch(() => {});
      })
      .catch(() => active && setError("Não foi possível carregar seu dia agora. Tente de novo em instantes."));
    return () => {
      active = false;
    };
  }, [router, token]);

  if (!today && !error) return loader;

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <header className="pb-2">
        <div className="divider-orange mb-4" />
        <p className="num text-[10px] uppercase tracking-caps text-nootr-orangeSoft">Homepage</p>
        <h1 className="mt-2 font-display text-3xl text-nootr-white sm:text-4xl">
          {firstName ? `Olá, ${firstName}.` : "Olá."} O que mudou hoje?
        </h1>
      </header>

      {error ? (
        <p role="alert" className="card text-sm text-nootr-orangeSoft">{error}</p>
      ) : today?.diet ? (
        <>
          <NooComposer conversation={conversation} />
          <TodayCard diet={today.diet} eatenIds={conversation?.already_eaten_ids ?? []} />
          <StreakCard token={token} />
        </>
      ) : (
        <section className="card">
          <h2 className="font-display text-xl text-nootr-white">
            {today?.hasPendingReview ? "Sua dieta está em revisão" : "Monte sua dieta para começar"}
          </h2>
          <p className="mt-2 text-sm leading-relaxed text-nootr-muted">
            {today?.hasPendingReview
              ? "Assim que a revisão terminar, seu dia aparece aqui."
              : "Com as refeições cadastradas, o Noo ajusta o seu dia e o resumo aparece aqui."}
          </p>
          <Link href="/dieta" className="btn-primary mt-4 inline-flex px-5">
            {today?.hasPendingReview ? "Ver dieta" : "Montar minha dieta"}
          </Link>
        </section>
      )}

      <section className="pt-4">
        <p className="label-caps mb-1">3 funções em um só lugar</p>
        <p className="mb-4 text-xs text-nootr-faint">Prefere escolher você mesmo? Use o ajuste manual.</p>
        <QuickActions />
      </section>
    </div>
  );
}

/** Início do app (a raiz de app.nootr.com.br): o Noo, o resumo do dia, a
 * sequência e as 3 funções manuais. */
export default function InicioPage() {
  return <RequireAuth fallback={loader}>{(token) => <InicioContent token={token} />}</RequireAuth>;
}
