"use client";

import { useEffect, useRef, useState } from "react";
import { nootrApi } from "@/lib/api";
import type { FoodInput, TacoFoodResult } from "@/lib/types";
import { UNITS, toGrams, quantityLabel, parseQuantityLabel, formatQuantityWithGrams } from "@/lib/units";
import { useIsMobile, hasCamera } from "@/lib/device";
import { BarcodeScanner } from "@/components/BarcodeScanner";
import { Icon } from "@/components/Icon";

export interface AddedFood {
  taco_id: number | null; // null = alimento customizado (código de barras)
  name: string;
  grams: number;
  quantity_label: string;
  // valores absolutos (exibição/somas)
  calories: number;
  protein_g: number;
  carbs_g: number;
  fat_g: number;
  // base por 100g (permite editar quantidade e enviar customizado ao backend)
  kcal_100g: number;
  protein_100g: number;
  carbs_100g: number;
  fat_100g: number;
}

interface Basis {
  taco_id: number | null;
  name: string;
  kcal_100g: number;
  protein_100g: number;
  carbs_100g: number;
  fat_100g: number;
}

function build(basis: Basis, quantity: number, unitId: string): AddedFood {
  const grams = toGrams(quantity, unitId);
  const r = grams / 100;
  return {
    taco_id: basis.taco_id,
    name: basis.name,
    grams,
    quantity_label: quantityLabel(quantity, unitId),
    calories: Math.round(basis.kcal_100g * r * 10) / 10,
    protein_g: Math.round(basis.protein_100g * r * 10) / 10,
    carbs_g: Math.round(basis.carbs_100g * r * 10) / 10,
    fat_g: Math.round(basis.fat_100g * r * 10) / 10,
    kcal_100g: basis.kcal_100g,
    protein_100g: basis.protein_100g,
    carbs_100g: basis.carbs_100g,
    fat_100g: basis.fat_100g,
  };
}

/**
 * Deriva um AddedFood a partir de um alimento com valores JÁ ABSOLUTOS
 * (grams + calorias/macros totais, não por 100g), voltando a base por 100g
 * pela razão inversa. É o caminho contrário de `build()` acima: usado sempre
 * que o alimento chega pronto de outro lugar (uma refeição já salva, uma
 * sugestão da despensa, o retorno da IA), não de uma busca na TACO + escolha
 * manual de quantidade.
 *
 * `quantity`: rótulo de medida caseira já pronto (ex: "3 fatias"), quando o
 * alimento de origem tiver um; sem ele, cai em "XXXg".
 */
export function absoluteFoodToAdded(f: {
  taco_id?: number | null;
  name: string;
  grams?: number | null;
  calories: number;
  protein_g: number;
  carbs_g: number;
  fat_g: number;
  quantity?: string;
}): AddedFood {
  const grams = f.grams || 100;
  const r = grams > 0 ? 100 / grams : 1;
  return {
    taco_id: f.taco_id ?? null,
    name: f.name,
    grams,
    quantity_label: f.quantity ? formatQuantityWithGrams(f.quantity, grams) : `${Math.round(grams)}g`,
    calories: f.calories,
    protein_g: f.protein_g,
    carbs_g: f.carbs_g,
    fat_g: f.fat_g,
    kcal_100g: Math.round(f.calories * r * 10) / 10,
    protein_100g: Math.round(f.protein_g * r * 10) / 10,
    carbs_100g: Math.round(f.carbs_g * r * 10) / 10,
    fat_100g: Math.round(f.fat_g * r * 10) / 10,
  };
}

/** Converte um AddedFood no formato que o backend espera (TACO ou customizado). */
export function addedFoodToInput(f: AddedFood): FoodInput {
  if (f.taco_id != null) {
    return { taco_id: f.taco_id, grams: f.grams, quantity_label: f.quantity_label };
  }
  return {
    grams: f.grams,
    quantity_label: f.quantity_label,
    name: f.name,
    kcal_100g: f.kcal_100g,
    protein_100g: f.protein_100g,
    carbs_100g: f.carbs_100g,
    fat_100g: f.fat_100g,
  };
}

/** Recalcula um AddedFood ao mudar a quantidade (sem precisar excluir/recriar). */
export function rescaleFood(f: AddedFood, quantity: number, unitId: string): AddedFood {
  return build(
    {
      taco_id: f.taco_id,
      name: f.name,
      kcal_100g: f.kcal_100g,
      protein_100g: f.protein_100g,
      carbs_100g: f.carbs_100g,
      fat_100g: f.fat_100g,
    },
    quantity,
    unitId
  );
}

export function FoodAdder({ token, onAdd }: { token: string; onAdd: (food: AddedFood) => void }) {
  const isMobile = useIsMobile();
  const [mode, setMode] = useState<"search" | "barcode" | "new">("search");
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<TacoFoodResult[]>([]);
  const [open, setOpen] = useState(false);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState(false);
  const [scanning, setScanning] = useState(false);
  const [barcodeLoading, setBarcodeLoading] = useState(false);
  const [barcodeError, setBarcodeError] = useState("");
  const [selected, setSelected] = useState<Basis | null>(null);
  const [quantity, setQuantity] = useState("100");
  const [unitId, setUnitId] = useState("g");
  const boxRef = useRef<HTMLDivElement>(null);

  const [newName, setNewName] = useState("");
  const [newKcal, setNewKcal] = useState("");
  const [newProtein, setNewProtein] = useState("");
  const [newCarbs, setNewCarbs] = useState("");
  const [newFat, setNewFat] = useState("");
  const [newSaving, setNewSaving] = useState(false);
  const [newError, setNewError] = useState("");

  useEffect(() => {
    if (selected || query.trim().length < 2) {
      setResults([]);
      setOpen(false);
      return;
    }
    const t = setTimeout(async () => {
      setSearching(true);
      setSearchError(false);
      try {
        const data = await nootrApi.searchFoods(token, query.trim());
        setResults(data.results);
        setOpen(true);
      } catch {
        setResults([]);
        setSearchError(true);
        setOpen(true);
      } finally {
        setSearching(false);
      }
    }, 250);
    return () => clearTimeout(t);
  }, [query, token, selected]);

  useEffect(() => {
    function onClick(e: MouseEvent) {
      if (boxRef.current && !boxRef.current.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onClick);
    return () => document.removeEventListener("mousedown", onClick);
  }, []);

  async function lookupBarcode(code: string) {
    setScanning(false);
    setBarcodeLoading(true);
    setBarcodeError("");
    try {
      const f = await nootrApi.lookupBarcode(token, code);
      setSelected({
        taco_id: null,
        name: f.name,
        kcal_100g: f.kcal_100g,
        protein_100g: f.protein_100g,
        carbs_100g: f.carbs_100g,
        fat_100g: f.fat_100g,
      });
      setUnitId("g");
      setQuantity("100");
    } catch (err) {
      setBarcodeError(err instanceof Error ? err.message : "Produto não encontrado");
    } finally {
      setBarcodeLoading(false);
    }
  }

  async function createNewFood() {
    setNewError("");
    const kcal = parseFloat(newKcal.replace(",", "."));
    const protein = parseFloat(newProtein.replace(",", ".")) || 0;
    const carbs = parseFloat(newCarbs.replace(",", ".")) || 0;
    const fat = parseFloat(newFat.replace(",", ".")) || 0;
    if (!newName.trim()) {
      setNewError("Dê um nome para o alimento.");
      return;
    }
    if (!(kcal >= 0)) {
      setNewError("Informe as calorias por 100g.");
      return;
    }
    setNewSaving(true);
    try {
      const created = await nootrApi.createCustomFood(token, {
        name: newName.trim(),
        kcal_100g: kcal,
        protein_100g: protein,
        carbs_100g: carbs,
        fat_100g: fat,
      });
      setSelected({
        taco_id: null,
        name: created.name,
        kcal_100g: created.kcal_100g,
        protein_100g: created.protein_100g,
        carbs_100g: created.carbs_100g,
        fat_100g: created.fat_100g,
      });
      setUnitId("g");
      setQuantity("100");
      setNewName("");
      setNewKcal("");
      setNewProtein("");
      setNewCarbs("");
      setNewFat("");
    } catch (err) {
      setNewError(err instanceof Error ? err.message : "Não deu para salvar o alimento. Tente de novo.");
    } finally {
      setNewSaving(false);
    }
  }

  const qty = parseFloat(quantity.replace(",", ".")) || 0;
  const preview = selected && qty > 0 ? build(selected, qty, unitId) : null;

  function confirm() {
    if (!selected || qty <= 0) return;
    onAdd(build(selected, qty, unitId));
    setSelected(null);
    setQuery("");
    setQuantity("100");
    setUnitId("g");
  }

  if (selected) {
    return (
      <div className="rounded-xl bg-nootr-ember/40 p-4">
        <div className="flex items-start justify-between gap-3">
          <p className="text-sm font-medium text-nootr-white">{selected.name}</p>
          <button
            type="button"
            onClick={() => setSelected(null)}
            className="text-xs text-nootr-muted transition-colors hover:text-nootr-orangeSoft"
          >
            trocar
          </button>
        </div>
        <div className="mt-3 flex flex-wrap items-end gap-2">
          <div className="w-20">
            <label className="label-caps" htmlFor="food-adder-qty">Qtd.</label>
            <input id="food-adder-qty" className="input-field" inputMode="decimal" value={quantity} onChange={(e) => setQuantity(e.target.value)} />
          </div>
          <div className="min-w-[150px] flex-1">
            <label className="label-caps" htmlFor="food-adder-unit">Medida</label>
            <select id="food-adder-unit" className="input-field" value={unitId} onChange={(e) => setUnitId(e.target.value)}>
              {UNITS.map((u) => (
                <option key={u.id} value={u.id}>{u.labelPlural}</option>
              ))}
            </select>
          </div>
          <button type="button" onClick={confirm} disabled={qty <= 0} className="btn-primary">
            Adicionar
          </button>
        </div>
        {preview && (
          <p className="mt-2.5 text-xs text-nootr-muted">
            {Math.round(preview.grams)}g · ~{Math.round(preview.calories)} kcal ·{" "}
            {preview.protein_g}g prot · {preview.carbs_g}g carb · {preview.fat_g}g gord
          </p>
        )}
      </div>
    );
  }

  return (
    <div ref={boxRef} className="relative">
      <div className="mb-2 flex flex-wrap gap-2">
        <button type="button" onClick={() => setMode("search")} className={`chip ${mode === "search" ? "chip-active" : ""}`}>
          Buscar Alimento
        </button>
        {isMobile && (
          <button
            type="button"
            onClick={() => {
              setMode("barcode");
              setBarcodeError("");
              setScanning(hasCamera());
            }}
            aria-label="Escanear código de barras"
            title="Escanear código de barras"
            className={`chip px-3 ${mode === "barcode" ? "chip-active" : ""}`}
          >
            <Icon name="barcode" size={20} />
          </button>
        )}
        <button
          type="button"
          onClick={() => {
            setMode("new");
            setNewError("");
          }}
          className={`chip ${mode === "new" ? "chip-active" : ""}`}
        >
          + Adicionar novo alimento
        </button>
      </div>

      {mode === "search" && (
        <div>
          <input
            className="input-field"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            aria-label="Buscar alimento"
            placeholder="Busque um alimento, ex: pão, arroz, doce de leite"
          />
          {open && (
            <ul className="absolute z-20 mt-2 max-h-64 w-full overflow-auto rounded-xl bg-nootr-card shadow-[0_16px_48px_rgba(0,0,0,0.6)]">
              {searching && <li className="px-4 py-3 text-sm text-nootr-faint">Buscando…</li>}
              {!searching && searchError && (
                <li className="px-4 py-3 text-sm text-nootr-orangeSoft">
                  Não foi possível buscar agora. Tente de novo em instantes.
                </li>
              )}
              {!searching && !searchError && results.length === 0 && (
                <li className="px-4 py-3 text-sm text-nootr-faint">Nenhum alimento encontrado.</li>
              )}
              {results.map((food) => (
                <li key={food.custom_id ?? `taco-${food.taco_id}`}>
                  <button
                    type="button"
                    onClick={() => {
                      setSelected({
                        taco_id: food.taco_id,
                        name: food.name,
                        kcal_100g: food.kcal ?? 0,
                        protein_100g: food.protein_g ?? 0,
                        carbs_100g: food.carbs_g ?? 0,
                        fat_100g: food.fat_g ?? 0,
                      });
                      setUnitId("g");
                      setQuantity("100");
                      setOpen(false);
                    }}
                    className="flex w-full items-baseline justify-between gap-3 px-4 py-2.5 text-left transition-colors hover:bg-nootr-ember"
                  >
                    <span className="text-sm text-nootr-white">
                      {food.name}
                      {food.custom_id && (
                        <span className="ml-1.5 text-xs text-nootr-faint">
                          (seu{food.pending_approval ? ", pendente" : ""})
                        </span>
                      )}
                    </span>
                    {food.kcal != null && <span className="shrink-0 text-xs text-nootr-faint">{Math.round(food.kcal)} kcal/100g</span>}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {mode === "barcode" && (
        scanning ? (
          <BarcodeScanner onDetected={(code) => void lookupBarcode(code)} onClose={() => setScanning(false)} />
        ) : (
          <div>
            {barcodeLoading ? (
              <p className="text-sm text-nootr-muted">Buscando produto…</p>
            ) : hasCamera() ? (
              <button type="button" onClick={() => setScanning(true)} className="btn-secondary flex w-full items-center justify-center gap-2">
                <Icon name="barcode" size={20} /> Abrir câmera
              </button>
            ) : (
              <p className="text-sm text-nootr-orangeSoft">
                Este navegador não dá acesso à câmera. Abra o Nootr pelo Safari (iPhone) ou Chrome (Android).
              </p>
            )}
          </div>
        )
      )}
      {mode === "barcode" && barcodeError && <p className="mt-2 text-xs text-nootr-orangeSoft">{barcodeError}</p>}

      {mode === "new" && (
        <div className="space-y-2.5 rounded-xl bg-nootr-black p-3.5">
          <p className="text-xs text-nootr-faint">
            Fica salvo na sua conta e disponível pra usar de novo. Valores por 100g. Passa por uma revisão antes de entrar na base geral do Nootr.
          </p>
          <div>
            <label className="label-caps" htmlFor="food-adder-new-name">Nome</label>
            <input id="food-adder-new-name" className="input-field" value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="Ex: Bolo da vovó" />
          </div>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            <div>
              <label className="label-caps" htmlFor="food-adder-new-kcal">Kcal</label>
              <input id="food-adder-new-kcal" className="input-field" inputMode="decimal" value={newKcal} onChange={(e) => setNewKcal(e.target.value)} placeholder="0" />
            </div>
            <div>
              <label className="label-caps" htmlFor="food-adder-new-protein">Prot. (g)</label>
              <input id="food-adder-new-protein" className="input-field" inputMode="decimal" value={newProtein} onChange={(e) => setNewProtein(e.target.value)} placeholder="0" />
            </div>
            <div>
              <label className="label-caps" htmlFor="food-adder-new-carbs">Carb. (g)</label>
              <input id="food-adder-new-carbs" className="input-field" inputMode="decimal" value={newCarbs} onChange={(e) => setNewCarbs(e.target.value)} placeholder="0" />
            </div>
            <div>
              <label className="label-caps" htmlFor="food-adder-new-fat">Gord. (g)</label>
              <input id="food-adder-new-fat" className="input-field" inputMode="decimal" value={newFat} onChange={(e) => setNewFat(e.target.value)} placeholder="0" />
            </div>
          </div>
          {newError && <p className="text-xs text-nootr-orangeSoft">{newError}</p>}
          <button type="button" onClick={createNewFood} disabled={newSaving} className="btn-primary w-full">
            {newSaving ? "Salvando…" : "Salvar alimento"}
          </button>
        </div>
      )}
    </div>
  );
}

/** Lista dos alimentos adicionados, com edição de quantidade e remoção. */
export function AddedFoodList({
  foods,
  onRemove,
  onEdit,
}: {
  foods: AddedFood[];
  onRemove: (index: number) => void;
  onEdit?: (index: number, food: AddedFood) => void;
}) {
  const [editing, setEditing] = useState<number | null>(null);
  const [qty, setQty] = useState("1");
  const [unitId, setUnitId] = useState("g");

  if (foods.length === 0) return null;

  function startEdit(i: number, f: AddedFood) {
    setEditing(i);
    // Reabre na MESMA medida em que o alimento está ("3 fatias" volta como
    // 3 + fatia), pra editar quantidade sem ter que reescolher a medida
    // caseira. Gramas é só o fallback pra rótulo não reconhecido (ver
    // parseQuantityLabel) e o padrão de alimento novo.
    const parsed = parseQuantityLabel(f.quantity_label);
    if (parsed) {
      setQty(String(parsed.quantity).replace(".", ","));
      setUnitId(parsed.unitId);
    } else {
      setQty(String(Math.round(f.grams)));
      setUnitId("g");
    }
  }
  function saveEdit(i: number, f: AddedFood) {
    const q = parseFloat(qty.replace(",", ".")) || 0;
    if (q > 0 && onEdit) onEdit(i, rescaleFood(f, q, unitId));
    setEditing(null);
  }

  return (
    <ul className="space-y-1.5">
      {foods.map((food, i) => (
        <li key={`${food.taco_id ?? "c"}-${i}`} className="rounded-lg bg-nootr-black px-3.5 py-2.5">
          {editing === i && onEdit ? (
            <div className="flex flex-wrap items-end gap-2">
              <p className="w-full text-sm text-nootr-white">{food.name}</p>
              <div className="w-20">
                <label className="label-caps" htmlFor="food-adder-edit-qty">Qtd.</label>
                <input id="food-adder-edit-qty" className="input-field" inputMode="decimal" value={qty} onChange={(e) => setQty(e.target.value)} />
              </div>
              <div className="min-w-[130px] flex-1">
                <label className="label-caps" htmlFor="food-adder-edit-unit">Medida</label>
                <select id="food-adder-edit-unit" className="input-field" value={unitId} onChange={(e) => setUnitId(e.target.value)}>
                  {UNITS.map((u) => (
                    <option key={u.id} value={u.id}>{u.labelPlural}</option>
                  ))}
                </select>
              </div>
              <button type="button" onClick={() => saveEdit(i, food)} className="btn-primary px-3 py-1.5 text-xs">Salvar</button>
              <button type="button" onClick={() => setEditing(null)} className="text-xs text-nootr-muted hover:text-nootr-white">cancelar</button>
            </div>
          ) : (
            <div className="flex items-center justify-between gap-3">
              <div className="min-w-0">
                <p className="truncate text-sm text-nootr-white">{food.name}</p>
                <p className="text-xs text-nootr-faint">{food.quantity_label} · {Math.round(food.calories)} kcal</p>
              </div>
              <div className="flex shrink-0 gap-3 text-xs">
                {onEdit && (
                  <button type="button" onClick={() => startEdit(i, food)} className="text-nootr-muted transition-colors hover:text-nootr-orangeSoft">
                    editar
                  </button>
                )}
                <button type="button" onClick={() => onRemove(i)} className="text-nootr-muted transition-colors hover:text-nootr-orangeSoft">
                  remover
                </button>
              </div>
            </div>
          )}
        </li>
      ))}
    </ul>
  );
}
