"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { DietBuilder } from "@/components/DietBuilder";
import { DietView } from "@/components/DietView";
import { LOADING, NootrLoader } from "@/components/Loaders";
import { RequireAuth } from "@/components/RequireAuth";
import { PageHeader } from "@/components/PageHeader";
import { Icon } from "@/components/Icon";
import { DietIcon } from "@/components/DietIcon";
import { nootrApi } from "@/lib/api";
import { hasDayChanges } from "@/lib/dietDiff";
import type { Diet } from "@/lib/types";

type Mode = "view" | "edit";
type ViewTab = "today" | "original";

const loader = <NootrLoader message={LOADING.dieta} />;

function DietaContent({ token }: { token: string }) {
  const router = useRouter();
  const [diet, setDiet] = useState<Diet | null>(null);
  const [originalDiet, setOriginalDiet] = useState<Diet | null>(null);
  const [needsSetup, setNeedsSetup] = useState(false);
  const [hasPendingReview, setHasPendingReview] = useState(false);
  const [date, setDate] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [mode, setMode] = useState<Mode>("view");
  const [tab, setTab] = useState<ViewTab>("today");

  const reload = useCallback(async () => {
    const data = await nootrApi.getTodayDiet(token);
    setDiet(data.diet);
    setOriginalDiet(data.original_diet);
    setNeedsSetup(data.needs_setup);
    setHasPendingReview(data.has_pending_review);
    setDate(data.date);
    return data;
  }, [token]);

  useEffect(() => {
    let active = true;
    // Conta recém-criada (login por senha ou primeiro login com Google, que
    // cai direto aqui via redirectTo) ainda não escolheu país/plano, ver
    // app/onboarding. Não carrega a dieta nesse caso, só redireciona.
    // As duas buscas saem juntas, uma não depende da outra.
    Promise.all([nootrApi.getProfile(token), reload()])
      .then(([profile, data]) => {
        if (!active) return;
        if (!profile.has_profile || !profile.pantry_complete) {
          router.replace("/onboarding");
          return;
        }
        // Se já tem uma dieta gerada pelo Nootr aguardando revisão, não
        // empurra pro modo de montar manualmente, deixa a pessoa ver o
        // aviso de espera (ela ainda pode montar manualmente se quiser).
        if (data.needs_setup && !data.has_pending_review) setMode("edit");
      })
      .catch(() => {
        if (active) setError("Não foi possível carregar sua dieta agora. Tente de novo em instantes.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reload, token]);

  // A aba do dia ajustado só existe quando o dia de fato mudou. Sem mudança,
  // fica só a original.
  const changed = !!diet && !!originalDiet && hasDayChanges(diet.meals, originalDiet.meals);
  const activeTab: ViewTab = changed ? tab : "original";
  const tabs: { id: ViewTab; label: string }[] = [
    ...(changed ? [{ id: "today" as const, label: "Dieta alterada de hoje" }] : []),
    { id: "original", label: "Dieta original" },
  ];

  function handleSaved() {
    setMode("view");
    reload().catch(() => setError("Não foi possível recarregar a dieta."));
  }

  if (loading) return loader;

  return (
    <div>
      <PageHeader
        badge={<DietIcon size={40} className="sm:h-12 sm:w-12" />}
        title="Dieta"
        subtitle={mode === "view" ? "Plano do dia, macros e refeições." : "Monte as refeições com alimentos já cadastrados, os seus próprios, ou escaneando o código de barras."}
        right={
          <>
            {mode === "view" && diet && (
              <div className="flex flex-wrap items-center gap-2">
                <button type="button" onClick={() => window.print()} className="btn-secondary px-3.5 sm:px-4">
                  <Icon name="printer" size={17} />
                  Baixar/Imprimir Dieta
                </button>
                <button type="button" onClick={() => setMode("edit")} className="btn-primary border border-nootr-orange px-3.5 sm:px-4">
                  <Icon name="pencil" size={17} />
                  Editar Dieta
                </button>
              </div>
            )}
            {mode === "edit" && !needsSetup && (
              <button data-leaves="" onClick={() => setMode("view")} className="btn-ghost tap shrink-0">
                ← Voltar
              </button>
            )}
          </>
        }
      />

      <div className="mt-10">
        {error && (
          <p className="rounded-xl bg-nootr-ember/40 p-4 text-sm text-nootr-orangeSoft">
            {error}
          </p>
        )}

        {!diet && needsSetup && hasPendingReview && mode === "view" && (
          <div className="card">
            <p className="font-display text-2xl text-nootr-white">Sua dieta está a caminho</p>
            <p className="mt-2 text-sm text-nootr-muted">
              Sua dieta já foi gerada pelo Nootr e está aguardando revisão de um nutricionista parceiro.
              Você receberá em até 24h.
            </p>
          </div>
        )}

        {mode === "view" && diet && (
          <>
            {originalDiet && (
              <div className="no-print mb-5 flex gap-1 border-b border-nootr-line">
                {tabs.map(({ id, label }) => (
                  <button
                    key={id}
                    type="button"
                    onClick={() => setTab(id)}
                    aria-pressed={activeTab === id}
                    className={`px-3.5 py-2.5 text-sm font-medium transition ${
                      activeTab === id
                        ? "border-b-2 border-nootr-orange text-nootr-white"
                        : "text-nootr-faint hover:text-nootr-muted"
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
            )}

            <div id="diet-print-area">
              {changed && activeTab === "original" && (
                <p className="no-print mb-4 text-sm text-nootr-muted">
                  O plano que você montou, sem as alterações que o Noo ou as funções manuais
                  fizeram hoje.
                </p>
              )}
              <DietView
                diet={activeTab === "original" && originalDiet ? originalDiet : diet}
                date={date}
              />
            </div>
          </>
        )}
        {mode === "edit" && <DietBuilder token={token} onSaved={handleSaved} />}
      </div>
    </div>
  );
}

export default function DietaPage() {
  return <RequireAuth fallback={loader}>{(token) => <DietaContent token={token} />}</RequireAuth>;
}
