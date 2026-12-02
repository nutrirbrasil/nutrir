"use client";

import { useEffect, useState } from "react";
import { EmptyState } from "@/components/EmptyState";
import { RequireAuth } from "@/components/RequireAuth";
import { PageHeader } from "@/components/PageHeader";
import { DeleteButton } from "@/components/DeleteButton";
import { Icon } from "@/components/Icon";
import {
  FoodAdder,
  AddedFoodList,
  addedFoodToInput,
  absoluteFoodToAdded,
  type AddedFood,
} from "@/components/FoodAdder";
import { nootrApi } from "@/lib/api";
import type { Recipe } from "@/lib/types";
import { LOADING, NootrLoader } from "@/components/Loaders";

/** Criar ou editar uma receita: nome e ingredientes. */
function RecipeForm({
  token,
  recipe,
  onSaved,
  onCancel,
}: {
  token: string;
  recipe?: Recipe;
  onSaved: (saved: Recipe) => void;
  onCancel: () => void;
}) {
  const [name, setName] = useState(recipe?.name ?? "");
  const [ingredients, setIngredients] = useState<AddedFood[]>(
    () => recipe?.ingredients.map(absoluteFoodToAdded) ?? []
  );
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  async function save() {
    setError("");
    if (!name.trim()) return setError("Dê um nome para a receita.");
    if (ingredients.length === 0) return setError("Adicione pelo menos um ingrediente.");
    setSaving(true);
    try {
      const body = { name: name.trim(), ingredients: ingredients.map(addedFoodToInput) };
      onSaved(
        recipe
          ? await nootrApi.updateRecipe(token, recipe.id, body)
          : await nootrApi.createRecipe(token, body)
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu para salvar a receita. Tente de novo.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="card space-y-4 border border-nootr-orange/40 p-4 sm:p-6">
      <label className="block">
        <span className="label-caps">Nome da receita</span>
        <input className="input-field" value={name} onChange={(e) => setName(e.target.value)} placeholder="Ex: Crepioca" />
      </label>
      <div>
        <p className="label-caps">Ingredientes</p>
        <AddedFoodList
          foods={ingredients}
          onRemove={(i) => setIngredients((prev) => prev.filter((_, j) => j !== i))}
          onEdit={(i, f) => setIngredients((prev) => prev.map((x, j) => (j === i ? f : x)))}
        />
        <div className="mt-2">
          <FoodAdder token={token} onAdd={(f) => setIngredients((prev) => [...prev, f])} />
        </div>
      </div>
      {error && <p role="alert" className="text-sm text-nootr-orangeSoft">{error}</p>}
      <div className="flex gap-2">
        <button type="button" onClick={save} disabled={saving} className="btn-primary flex-1">
          {saving ? "Salvando…" : recipe ? "Salvar alterações" : "Salvar receita"}
        </button>
        <button type="button" onClick={onCancel} disabled={saving} className="btn-secondary">
          Cancelar
        </button>
      </div>
    </div>
  );
}

/** Pratos compostos salvos pelo usuário (ex: "Crepioca"), montados aqui à mão
 * com os ingredientes reais. Passam por revisão antes de aparecer pra outras
 * pessoas (ver /aprovar), o que não é mostrado pra quem criou. */
function ReceitasContent({ token }: { token: string }) {
  const [loading, setLoading] = useState(true);
  const [recipes, setRecipes] = useState<Recipe[]>([]);
  const [globalRecipes, setGlobalRecipes] = useState<Recipe[]>([]);
  const [error, setError] = useState("");
  const [creating, setCreating] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    Promise.all([nootrApi.listRecipes(token), nootrApi.listGlobalRecipes(token)])
      .then(([own, global]) => {
        if (!active) return;
        setRecipes(own.results);
        setGlobalRecipes(global.results);
      })
      .catch(() => active && setError("Não foi possível carregar suas receitas."))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [token]);

  async function handleDelete(id: string) {
    const name = recipes.find((x) => x.id === id)?.name;
    if (!window.confirm(`Remover "${name}"? Isso não pode ser desfeito.`)) return;
    const prev = recipes;
    setRecipes((r) => r.filter((x) => x.id !== id));
    try {
      await nootrApi.deleteRecipe(token, id);
    } catch (err) {
      setRecipes(prev);
      setError(err instanceof Error ? err.message : "Não deu para remover a receita. Tente de novo.");
    }
  }

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader icon="chef" title="Minhas receitas" compact />

      {loading ? (
        <NootrLoader compact message={LOADING.receitas} />
      ) : (
        <div className="mt-6 space-y-4">
          {creating ? (
            <RecipeForm
              token={token}
              onSaved={(created) => {
                setRecipes((r) => [created, ...r]);
                setCreating(false);
              }}
              onCancel={() => setCreating(false)}
            />
          ) : (
            <button
              type="button"
              onClick={() => {
                setEditingId(null);
                setCreating(true);
              }}
              className="btn-primary w-full py-3 sm:w-auto"
            >
              <Icon name="plus" size={18} strokeWidth={2} />
              Nova receita
            </button>
          )}

          {error && <p className="text-sm text-nootr-orangeSoft">{error}</p>}

          {recipes.length === 0 ? (
            !creating && (
              <EmptyState
                icon="chef"
                title="Nenhuma receita salva ainda"
                description="Salve os pratos que você faz com frequência, com os ingredientes de cada um."
              />
            )
          ) : (
            <ul className="space-y-3">
              {recipes.map((r) => (
                <li key={r.id}>
                  {editingId === r.id ? (
                    <RecipeForm
                      token={token}
                      recipe={r}
                      onSaved={(saved) => {
                        setRecipes((list) => list.map((x) => (x.id === saved.id ? saved : x)));
                        setEditingId(null);
                      }}
                      onCancel={() => setEditingId(null)}
                    />
                  ) : (
                    <div className="card flex items-center justify-between gap-3 px-4 py-3.5">
                      <div className="min-w-0">
                        <p className="text-sm font-semibold text-nootr-white">{r.name}</p>
                        <p className="mt-0.5 truncate text-xs text-nootr-faint">
                          {r.ingredients.map((i) => i.name).join(", ")}
                        </p>
                      </div>
                      <div className="flex shrink-0 items-center gap-3">
                        <button
                          type="button"
                          onClick={() => {
                            setCreating(false);
                            setEditingId(r.id);
                          }}
                          className="tap text-xs font-medium text-nootr-muted transition-colors hover:text-nootr-orangeSoft"
                        >
                          Editar
                        </button>
                        <DeleteButton label={`Remover ${r.name}`} onClick={() => handleDelete(r.id)} />
                      </div>
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}

          {globalRecipes.length > 0 && (
            <div className="border-t border-nootr-line pt-4">
              <p className="label-caps">Receitas da comunidade</p>
              <p className="mt-1 text-xs text-nootr-muted">
                Pratos que outras pessoas já salvaram, veja os ingredientes antes de montar o seu.
              </p>
              <ul className="mt-3 divide-y divide-nootr-line/40">
                {globalRecipes.map((r) => (
                  <li key={r.id} className="px-1 py-3">
                    <p className="text-sm text-nootr-white">{r.name}</p>
                    <p className="truncate text-xs text-nootr-faint">
                      {r.ingredients.map((i) => i.name).join(", ")}
                    </p>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export default function ReceitasPage() {
  return (
    <RequireAuth fallback={<NootrLoader message={LOADING.receitas} />}>
      {(token) => <ReceitasContent token={token} />}
    </RequireAuth>
  );
}
