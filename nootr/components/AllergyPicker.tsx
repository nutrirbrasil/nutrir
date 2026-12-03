"use client";

/** Alergias, intolerâncias e dietas vegetarianas de uma lista pronta (em vez de
 * texto livre): a pessoa só marca as que tem. O valor guardado é o nome da opção ("Glúten", "Frutos do
 * mar"...), que o backend entende direto (food_matcher.matches_allergen). */
// `shown` é o que aparece na tela; o valor guardado é sempre `label`, que o backend
// reconhece (food_matcher._ALLERGEN_FOODS) e que já está nas contas existentes.
export const ALLERGY_OPTIONS: { label: string; shown?: string; style?: boolean }[] = [
  { label: "Glúten" },
  { label: "Lactose" },
  { label: "Laticínios" },
  { label: "Frutos do mar" },
  { label: "Peixes" },
  { label: "Amendoim" },
  { label: "Oleaginosas" },
  { label: "Vegetariano", shown: "Vegetariano/Vegano", style: true },
  { label: "Ovolactovegetariano", style: true },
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
  bare,
}: {
  label: string;
  hint?: string;
  /** Sem título e explicação próprios, quando quem usa já mostra os dois. */
  bare?: boolean;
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

  /** Cartões de marcar: as alergias num grupo, o estilo de alimentação noutro. */
  function tiles(style: boolean) {
    return ALLERGY_OPTIONS.filter((o) => !!o.style === style).map((o) => {
      const on = selected.has(o.label);
      return (
        <button
          key={o.label}
          type="button"
          aria-pressed={on}
          onClick={() => toggle(o.label)}
          className={`relative flex min-h-[3.25rem] flex-col justify-center rounded-xl border px-3 py-2.5 text-left transition-colors ${
            on ? "border-nootr-orange bg-nootr-ember" : "border-nootr-line hover:border-nootr-orange/60"
          }`}
        >
          <span className="block break-words pr-5 text-[13px] font-medium text-nootr-white">{o.shown ?? o.label}</span>
          <span
            aria-hidden
            className={`absolute right-2.5 top-1/2 flex h-4 w-4 -translate-y-1/2 items-center justify-center rounded-full border ${
              on ? "border-nootr-orange bg-nootr-orange text-nootr-white" : "border-nootr-line"
            }`}
          >
            {on && (
              <svg width="10" height="10" viewBox="0 0 12 12" fill="none">
                <path d="M2.5 6.2l2.4 2.4 4.6-5" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            )}
          </span>
        </button>
      );
    });
  }

  return (
    <div>
      {!bare && (
        <>
          <p className={`label-caps ${hint ? "" : "mb-2.5"}`}>{label}</p>
          {hint && <p className="mb-2.5 text-xs text-nootr-faint">{hint}</p>}
        </>
      )}
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4" role="group" aria-label={label}>
        {tiles(false)}
      </div>
      <p className="label-caps mt-5">Estilo de alimentação</p>
      <div className="grid gap-2 sm:grid-cols-2" role="group" aria-label="Estilo de alimentação">
        {tiles(true)}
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
