"use client";

import type { ActivityLevel, Formula, Objective } from "@/lib/types";

export interface CalorieCalculatorState {
  formula: Formula;
  objective: Objective;
  sex: "m" | "f" | "";
  age: string;
  weight: string;
  height: string;
  activity: ActivityLevel | "";
  manualCalories: string;
}

export const CALORIE_CALCULATOR_DEFAULT: CalorieCalculatorState = {
  formula: "manual",
  objective: "weight_loss",
  sex: "",
  age: "",
  weight: "",
  height: "",
  activity: "",
  manualCalories: "",
};

const ACTIVITY_OPTIONS: { id: ActivityLevel; label: string; hint: string }[] = [
  { id: "sedentario", label: "Sedentário", hint: "Pouco ou nenhum exercício" },
  { id: "leve", label: "Leve", hint: "Exercício de 2-4x na semana e trabalho com pouco movimento durante o dia" },
  { id: "moderado", label: "Moderado", hint: "Exercício físico até 1x no dia e trabalho com pouco/médio gasto calórico" },
  { id: "intenso", label: "Intenso", hint: "Exercício físico exaustivo 1-2x no dia + trabalho que se movimenta bastante" },
  { id: "atleta", label: "Atleta", hint: "Profissionais de alto nível que vivem do esporte" },
];

// Recomposição corporal usa a mesma fórmula da perda de peso (Mifflin-St Jeor),
// hipertrofia usa Harris-Benedict. Espelha _OBJECTIVE_FORMULA do backend.
const OBJECTIVE_FORMULA: Record<Objective, Formula> = {
  weight_loss: "mifflin_st_jeor",
  recomposition: "mifflin_st_jeor",
  hypertrophy: "harris_benedict",
};

const OBJECTIVE_OPTIONS: { id: Objective; label: string }[] = [
  { id: "weight_loss", label: "Perda de Peso" },
  { id: "hypertrophy", label: "Hipertrofia" },
  { id: "recomposition", label: "Recomposição corporal" },
];

const ACTIVITY_FACTORS: Record<ActivityLevel, number> = {
  sedentario: 1.2,
  leve: 1.375,
  moderado: 1.55,
  intenso: 1.725,
  atleta: 1.9,
};

// Python arredonda .5 pro par mais próximo (round); Math.round arredonda pra
// cima. Espelha o backend pra o "novo alvo" mostrado bater com o salvo.
function roundHalfEven(n: number): number {
  const floor = Math.floor(n);
  const diff = n - floor;
  if (diff < 0.5) return floor;
  if (diff > 0.5) return floor + 1;
  return floor % 2 === 0 ? floor : floor + 1;
}

/** Alvo diário (kcal) que a calculadora produziria com o estado atual, ou null
 * se faltar dado. Mesma conta do backend (services/energy.py), pra mostrar o
 * "novo alvo" antes de salvar. */
export function calorieCalculatorTarget(state: CalorieCalculatorState): number | null {
  if (state.formula === "manual") {
    const kcal = parseFloat(state.manualCalories.replace(",", "."));
    return Number.isFinite(kcal) && kcal > 0 ? Math.round(kcal) : null;
  }
  const weight = parseFloat(state.weight.replace(",", "."));
  const height = parseFloat(state.height.replace(",", "."));
  const age = parseInt(state.age, 10);
  if (!state.sex || !state.activity || !(weight > 0) || !(height > 0) || !(age > 0)) return null;
  const formula = OBJECTIVE_FORMULA[state.objective];
  let bmr: number;
  if (formula === "mifflin_st_jeor") {
    const base = 10 * weight + 6.25 * height - 5 * age;
    bmr = state.sex === "m" ? base + 5 : base - 161;
  } else if (state.sex === "m") {
    bmr = 88.362 + 13.397 * weight + 4.799 * height - 5.677 * age;
  } else {
    bmr = 447.593 + 9.247 * weight + 3.098 * height - 4.33 * age;
  }
  return roundHalfEven(bmr * ACTIVITY_FACTORS[state.activity]);
}

/** Monta o patch de PUT /nootr/profile a partir do estado da calculadora. */
export function calorieCalculatorPayload(state: CalorieCalculatorState): Record<string, unknown> {
  const body: Record<string, unknown> = { formula: state.formula };
  if (state.sex) body.sex = state.sex;
  if (state.age) body.age = parseInt(state.age, 10);
  if (state.weight) body.weight_kg = parseFloat(state.weight.replace(",", "."));
  if (state.height) body.height_cm = parseFloat(state.height.replace(",", "."));
  if (state.activity) body.activity_level = state.activity;
  if (state.formula === "manual" && state.manualCalories) {
    body.target_calories = parseFloat(state.manualCalories.replace(",", "."));
  } else if (state.formula !== "manual") {
    body.formula = OBJECTIVE_FORMULA[state.objective];
    body.objective = state.objective;
  }
  return body;
}

/** Meta calórica definida manualmente ou por fórmula (dados corporais completos),
 * usado em Perfil (upgrade opcional dos dados existentes) e no onboarding
 * (etapa final, pra já deixar o perfil pronto pra gerar dieta). */
export function CalorieCalculator({
  state,
  onChange,
}: {
  state: CalorieCalculatorState;
  onChange: (patch: Partial<CalorieCalculatorState>) => void;
}) {
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => onChange({ formula: "manual" })}
          className={`chip ${state.formula === "manual" ? "chip-active" : ""}`}
        >
          Definir manualmente
        </button>
        <button
          type="button"
          onClick={() => onChange({ formula: OBJECTIVE_FORMULA[state.objective] })}
          className={`chip ${state.formula !== "manual" ? "chip-active" : ""}`}
        >
          Calcular
        </button>
      </div>

      {state.formula === "manual" ? (
        // Mesmo com as calorias definidas à mão, peso/sexo/altura continuam
        // sendo pedidos: as metas de proteína e gordura são calculadas por
        // grama por quilo de peso (ver backend energy.macro_targets_from_weight),
        // não por percentual das calorias, então sem o peso não dá pra montar
        // a dieta corretamente.
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="sm:col-span-2 max-w-xs">
            <label className="label-caps" htmlFor="calorie-calc-manual-calories">Calorias diárias (kcal)</label>
            <input
              id="calorie-calc-manual-calories"
              className="input-field"
              inputMode="numeric"
              placeholder="Ex: 2000"
              value={state.manualCalories}
              onChange={(e) => onChange({ manualCalories: e.target.value })}
            />
          </div>
          <p className="sm:col-span-2 -mt-1 text-xs text-nootr-faint">
            Precisamos também dos seus dados corporais: as metas de proteína e gordura são
            calculadas por quilo de peso, não pela porcentagem das calorias.
          </p>
          <div>
            <p className="label-caps">Sexo</p>
            <div className="flex gap-2" role="group" aria-label="Sexo">
              {[
                { id: "m", label: "Masculino" },
                { id: "f", label: "Feminino" },
              ].map((s) => (
                <button
                  key={s.id}
                  type="button"
                  onClick={() => onChange({ sex: s.id as "m" | "f" })}
                  className={`chip flex-1 ${state.sex === s.id ? "chip-active" : ""}`}
                >
                  {s.label}
                </button>
              ))}
            </div>
          </div>
          <div>
            <label className="label-caps" htmlFor="calorie-calc-age">Idade</label>
            <input
              id="calorie-calc-age"
              className="input-field"
              inputMode="numeric"
              placeholder="anos"
              value={state.age}
              onChange={(e) => onChange({ age: e.target.value })}
            />
          </div>
          <div>
            <label className="label-caps" htmlFor="calorie-calc-weight">Peso (kg)</label>
            <input
              id="calorie-calc-weight"
              className="input-field"
              inputMode="decimal"
              placeholder="Ex: 72,5"
              value={state.weight}
              onChange={(e) => onChange({ weight: e.target.value })}
            />
          </div>
          <div>
            <label className="label-caps" htmlFor="calorie-calc-height">Altura (cm)</label>
            <input
              id="calorie-calc-height"
              className="input-field"
              inputMode="numeric"
              placeholder="Ex: 175"
              value={state.height}
              onChange={(e) => onChange({ height: e.target.value })}
            />
          </div>
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <p className="label-caps">Objetivo</p>
            <div className="flex flex-wrap gap-2" role="group" aria-label="Objetivo">
              {OBJECTIVE_OPTIONS.map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => onChange({ objective: opt.id, formula: OBJECTIVE_FORMULA[opt.id] })}
                  className={`chip ${state.objective === opt.id ? "chip-active" : ""}`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>
          <div>
            <p className="label-caps">Sexo</p>
            <div className="flex gap-2" role="group" aria-label="Sexo">
              {[
                { id: "m", label: "Masculino" },
                { id: "f", label: "Feminino" },
              ].map((s) => (
                <button
                  key={s.id}
                  type="button"
                  onClick={() => onChange({ sex: s.id as "m" | "f" })}
                  className={`chip flex-1 ${state.sex === s.id ? "chip-active" : ""}`}
                >
                  {s.label}
                </button>
              ))}
            </div>
          </div>
          <div>
            <label className="label-caps" htmlFor="calorie-calc-age">Idade</label>
            <input
              id="calorie-calc-age"
              className="input-field"
              inputMode="numeric"
              placeholder="anos"
              value={state.age}
              onChange={(e) => onChange({ age: e.target.value })}
            />
          </div>
          <div>
            <label className="label-caps" htmlFor="calorie-calc-weight">Peso (kg)</label>
            <input
              id="calorie-calc-weight"
              className="input-field"
              inputMode="decimal"
              placeholder="Ex: 72,5"
              value={state.weight}
              onChange={(e) => onChange({ weight: e.target.value })}
            />
          </div>
          <div>
            <label className="label-caps" htmlFor="calorie-calc-height">Altura (cm)</label>
            <input
              id="calorie-calc-height"
              className="input-field"
              inputMode="numeric"
              placeholder="Ex: 175"
              value={state.height}
              onChange={(e) => onChange({ height: e.target.value })}
            />
          </div>
          <div className="sm:col-span-2">
            <p className="label-caps">Nível de atividade</p>
            <div className="flex flex-wrap gap-2" role="group" aria-label="Nível de atividade">
              {ACTIVITY_OPTIONS.map((a) => (
                <button
                  key={a.id}
                  type="button"
                  onClick={() => onChange({ activity: a.id })}
                  className={`chip ${state.activity === a.id ? "chip-active" : ""}`}
                >
                  {a.label}
                </button>
              ))}
            </div>
            {/* Só a descrição da opção escolhida, e ela troca ao escolher outra. */}
            {state.activity && (
              <p className="mt-2.5 text-[11px] leading-snug text-nootr-faint">
                {ACTIVITY_OPTIONS.find((a) => a.id === state.activity)?.hint}
              </p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
