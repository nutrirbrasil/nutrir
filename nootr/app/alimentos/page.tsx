"use client";

import { useEffect, useState } from "react";
import { EmptyState } from "@/components/EmptyState";
import { RequireAuth } from "@/components/RequireAuth";
import { PageHeader } from "@/components/PageHeader";
import { DeleteButton } from "@/components/DeleteButton";
import { CustomFoodForm, perPortion } from "@/components/CustomFoodForm";
import { nootrApi } from "@/lib/api";
import type { CustomFood, CustomFoodInput } from "@/lib/types";
import { LOADING, NootrLoader } from "@/components/Loaders";

/** Alimentos cadastrados à mão pelo usuário (via "Criar novo alimento" no
 * picker), permanentes na conta, nascem "pending" até revisão manual entrar
 * na base TACO geral (ver repository.insert_custom_food). O status de revisão
 * não aparece pro usuário. */
function AlimentosContent({ token }: { token: string }) {
  const [loading, setLoading] = useState(true);
  const [foods, setFoods] = useState<CustomFood[]>([]);
  const [error, setError] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    nootrApi
      .listCustomFoods(token)
      .then((data) => active && setFoods(data.results))
      .catch(() => active && setError("Não foi possível carregar seus alimentos."))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [token]);

  async function handleUpdate(id: string, input: CustomFoodInput) {
    const updated = await nootrApi.updateCustomFood(token, id, input);
    setFoods((list) => list.map((f) => (f.id === id ? updated : f)));
    setEditingId(null);
  }

  async function handleDelete(id: string) {
    const name = foods.find((x) => x.id === id)?.name;
    if (!window.confirm(`Remover "${name}"? Isso não pode ser desfeito.`)) return;
    const prev = foods;
    setFoods((f) => f.filter((x) => x.id !== id));
    try {
      await nootrApi.deleteCustomFood(token, id);
    } catch (err) {
      setFoods(prev);
      setError(err instanceof Error ? err.message : "Não deu para remover o alimento. Tente de novo.");
    }
  }

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader
        icon="barcode"
        title="Meus alimentos"
        subtitle={<>Alimentos que você criou (em &ldquo;Criar novo alimento&rdquo;, na busca). Ficam salvos na sua conta e disponíveis pra qualquer refeição ou dieta.</>}
      />

      {loading ? (
        <NootrLoader compact message={LOADING.alimentos} />
      ) : (
        <div className="mt-6 space-y-6">
          {error && <p className="text-sm text-nootr-orangeSoft">{error}</p>}

          {foods.length === 0 ? (
            <EmptyState
              icon="barcode"
              title="Nenhum alimento seu ainda"
              description={<>Quando a busca não tiver um alimento que você usa, cadastre em &ldquo;Criar novo alimento&rdquo; ou escaneie o código de barras. Ele fica salvo na sua conta pra qualquer refeição.</>}
              action={{ label: "Montar minha dieta", href: "/dieta" }}
            />
          ) : (
            <ul className="divide-y divide-nootr-line/40">
              {foods.map((f) => {
                const portion = f.portion_g || 100;
                return (
                  <li key={f.id} className="px-1 py-3">
                    {editingId === f.id ? (
                      <CustomFoodForm
                        initial={f}
                        submitLabel="Salvar alterações"
                        onSubmit={(input) => handleUpdate(f.id, input)}
                        onCancel={() => setEditingId(null)}
                      />
                    ) : (
                      <div className="flex items-center justify-between gap-3">
                        <div className="min-w-0">
                          <p className="text-sm text-nootr-white">{f.name}</p>
                          <p className="text-xs text-nootr-faint">
                            {perPortion(f.kcal_100g, portion)} kcal · P {perPortion(f.protein_100g, portion)}g · C{" "}
                            {perPortion(f.carbs_100g, portion)}g · G {perPortion(f.fat_100g, portion)}g (em {portion}g)
                          </p>
                        </div>
                        <div className="flex shrink-0 items-center gap-4 text-xs">
                          <button
                            type="button"
                            onClick={() => setEditingId(f.id)}
                            className="tap text-nootr-muted transition-colors hover:text-nootr-orangeSoft"
                          >
                            Editar
                          </button>
                          <DeleteButton label={`Remover ${f.name}`} onClick={() => handleDelete(f.id)} />
                        </div>
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}

export default function AlimentosPage() {
  return (
    <RequireAuth fallback={<NootrLoader message={LOADING.alimentos} />}>
      {(token) => <AlimentosContent token={token} />}
    </RequireAuth>
  );
}
