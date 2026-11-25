"use client";

/** Alergias, intolerâncias e dietas vegetarianas de uma lista pronta (em vez de
 * texto livre): a pessoa só marca as que tem. O valor guardado é o nome da opção ("Glúten", "Frutos do
 * mar"...), que o backend entende direto (food_matcher.matches_allergen). */
export const ALLERGY_OPTIONS: { label: string; hint?: string }[] = [
  { label: "Lactose" },
  { label: "Glúten" },
  { label: "Laticínios", hint: "todos os derivados do leite" },
  { label: "Amendoim" },
  { label: "Frutos do mar", hint: "exceto peixes" },
  { label: "Peixes" },
  { label: "Oleaginosas", hint: "nozes, castanhas, amêndoas..." },
  { label: "Vegetariano" },
  { label: "Ovolactovegetariano", hint: "sem carnes" },
];

function norm(s: string): string {
  return s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
}

// Nomes antigos (digitados à mão) que equivalem a uma opção da lista.
const ALIASES: Record<string, string> = { peixe: "Peixes", laticinio: "Laticínios", oleaginosa: "Oleaginosas" };

function optionFor(value: string): string | null {
  const n = norm(value);
  const direct = ALLERGY_OPTIONS.find((o) => norm(o.label) === n);
  return direct ? direct.label : ALIASES[n] ?? null;
}

export function AllergyPicker({
  label,
  hint,
  value,
  onChange,
}: {
  label: string;
  hint: string;
  value: string[];
  onChange: (v: string[]) => void;
}) {
  const selected = new Set(value.map(optionFor).filter((x): x is string => x !== null));
  // O que a pessoa já tinha digitado antes e não é uma das opções: continua
  // valendo (e visível), com um jeito de remover.
  const extras = value.filter((v) => optionFor(v) === null);

  function toggle(optionLabel: string) {
    const next = new Set(selected);
    if (next.has(optionLabel)) next.delete(optionLabel);
    else next.add(optionLabel);
    onChange([...ALLERGY_OPTIONS.map((o) => o.label).filter((l) => next.has(l)), ...extras]);
  }

  return (
    <div>
      <p className="label-caps">{label}</p>
      <p className="mb-2.5 text-xs text-nootr-faint">{hint}</p>
      <div className="flex flex-wrap gap-2" role="group" aria-label={label}>
        {ALLERGY_OPTIONS.map((o) => {
          const on = selected.has(o.label);
          return (
            <button
              key={o.label}
              type="button"
              aria-pressed={on}
              onClick={() => toggle(o.label)}
              className={`chip ${on ? "chip-active" : ""}`}
            >
              {o.label}
              {o.hint && <span className="ml-1.5 text-[10px] font-normal opacity-70">{o.hint}</span>}
            </button>
          );
        })}
      </div>
      {extras.length > 0 && (
        <div className="mt-3">
          <p className="text-[11px] text-nootr-faint">Outros que você já tinha cadastrado:</p>
          <div className="mt-1.5 flex flex-wrap gap-2">
            {extras.map((e) => (
              <button
                key={e}
                type="button"
                onClick={() => onChange(value.filter((v) => v !== e))}
                className="chip chip-active"
                aria-label={`Remover ${e}`}
              >
                {e} <span aria-hidden>×</span>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
