"use client";

import { useState } from "react";
import type { CustomFoodInput } from "@/lib/types";

type Field = "kcal" | "protein" | "carbs" | "fat";

const FIELDS: { id: Field; label: string }[] = [
  { id: "kcal", label: "Kcal" },
  { id: "protein", label: "Prot. (g)" },
  { id: "carbs", label: "Carb. (g)" },
  { id: "fat", label: "Gord. (g)" },
];

const toNumber = (text: string) => parseFloat(text.replace(",", "."));
const round = (value: number, places: number) => Math.round(value * 10 ** places) / 10 ** places;

/** Valores guardados (por 100g) de volta pra porção, como a pessoa digitou. */
export function perPortion(value100g: number, portionG: number): number {
  return round((value100g * portionG) / 100, 1);
}

/**
 * Criar ou editar um alimento próprio. A pessoa informa os valores da porção que
 * quiser (a do rótulo, por exemplo) e a conversão pra 100g acontece aqui, que é
 * como o resto do app calcula.
 */
export function CustomFoodForm({
  initial,
  submitLabel,
  onSubmit,
  onCancel,
}: {
  initial?: CustomFoodInput;
  submitLabel: string;
  onSubmit: (food: CustomFoodInput) => Promise<void>;
  onCancel?: () => void;
}) {
  // Alimento antigo não tem porção salva: os valores dele são por 100g.
  const initialPortion = initial ? initial.portion_g || 100 : null;
  const start = (value100g?: number) =>
    initialPortion && value100g != null
      ? String(perPortion(value100g, initialPortion)).replace(".", ",")
      : "";

  const [name, setName] = useState(initial?.name ?? "");
  const [portion, setPortion] = useState(initialPortion ? String(initialPortion).replace(".", ",") : "");
  const [values, setValues] = useState<Record<Field, string>>({
    kcal: start(initial?.kcal_100g),
    protein: start(initial?.protein_100g),
    carbs: start(initial?.carbs_100g),
    fat: start(initial?.fat_100g),
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  async function submit() {
    setError("");
    const grams = toNumber(portion);
    const kcal = toNumber(values.kcal);
    if (!name.trim()) return setError("Dê um nome para o alimento.");
    if (!(grams > 0 && grams <= 3000)) return setError("Informe o peso da porção, em gramas.");
    if (!(kcal >= 0)) return setError("Informe as calorias da porção.");

    const to100g = (value: number) => round((value * 100) / grams, 2);
    const food: CustomFoodInput = {
      name: name.trim(),
      portion_g: grams,
      kcal_100g: to100g(kcal),
      protein_100g: to100g(toNumber(values.protein) || 0),
      carbs_100g: to100g(toNumber(values.carbs) || 0),
      fat_100g: to100g(toNumber(values.fat) || 0),
    };
    const macros = [food.protein_100g, food.carbs_100g, food.fat_100g];
    if (food.kcal_100g > 900 || macros.some((m) => m < 0 || m > 100)) {
      return setError(`Esses valores não cabem em uma porção de ${portion}g. Confira o peso e os números.`);
    }

    setSaving(true);
    try {
      await onSubmit(food);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu para salvar o alimento. Tente de novo.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="space-y-2.5">
      <div className="grid grid-cols-[1fr_7rem] gap-2">
        <label className="block">
          <span className="label-caps">Nome</span>
          <input className="input-field" value={name} onChange={(e) => setName(e.target.value)} placeholder="Ex: Bolo da vovó" />
        </label>
        <label className="block">
          <span className="label-caps">Porção (g)</span>
          <input className="input-field" inputMode="decimal" value={portion} onChange={(e) => setPortion(e.target.value)} placeholder="Ex: 30" />
        </label>
      </div>
      <p className="text-xs text-nootr-faint">
        {toNumber(portion) > 0 ? `Valores em ${portion}g:` : "Valores da porção:"}
      </p>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {FIELDS.map(({ id, label }) => (
          <label key={id} className="block">
            <span className="label-caps">{label}</span>
            <input
              className="input-field"
              inputMode="decimal"
              value={values[id]}
              onChange={(e) => setValues((prev) => ({ ...prev, [id]: e.target.value }))}
              placeholder="0"
            />
          </label>
        ))}
      </div>
      {error && <p role="alert" className="text-xs text-nootr-orangeSoft">{error}</p>}
      <div className="flex gap-2">
        <button type="button" onClick={submit} disabled={saving} className="btn-primary flex-1">
          {saving ? "Salvando…" : submitLabel}
        </button>
        {onCancel && (
          <button type="button" onClick={onCancel} disabled={saving} className="btn-secondary">
            Cancelar
          </button>
        )}
      </div>
    </div>
  );
}
