"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { RequireAuth } from "@/components/RequireAuth";
import { PricingCard } from "@/components/PricingCard";
import { AllergyPicker } from "@/components/AllergyPicker";
import { TacoTagListInput } from "@/components/TacoTagListInput";
import { PantryChecklist } from "@/components/PantryChecklist";
import { Icon } from "@/components/Icon";
import {
  CalorieCalculator, CALORIE_CALCULATOR_DEFAULT, calorieCalculatorFilled, calorieCalculatorPayload,
  calorieCalculatorProblems, type CalorieCalculatorState,
} from "@/components/CalorieCalculator";
import { nootrApi } from "@/lib/api";
import { CountryOptions } from "@/components/CountryOptions";
import type { BillingCycle } from "@/lib/plan";
import type { BillingStatus } from "@/lib/types";
import { clearCheckoutReturn, goToCheckout, loadBilling, readCheckoutReturn } from "@/lib/billing";
import { LOADING, NootrLoader } from "@/components/Loaders";

// A ordem daqui é a contagem que a pessoa vê ("Passo 1 de 6").
const STEPS = ["country", "plan", "allergies", "preferences", "calories", "meals"] as const;
type Step = (typeof STEPS)[number];

// Espelha backend/app/services/meal_planning.MEAL_TEMPLATES (mantido em
// sincronia à mão), só pra sugerir nome/horário padrão de cada refeição
// aqui, quem decide de fato o template na geração é o backend.
const MEAL_NAME_TEMPLATES: Record<number, { name: string; time: string }[]> = {
  4: [
    { name: "Café da manhã", time: "07:00" },
    { name: "Almoço", time: "12:00" },
    { name: "Lanche da tarde", time: "16:00" },
    { name: "Jantar", time: "20:00" },
  ],
  5: [
    { name: "Café da manhã", time: "07:00" },
    { name: "Lanche da manhã", time: "10:00" },
    { name: "Almoço", time: "12:30" },
    { name: "Lanche da tarde", time: "16:00" },
    { name: "Jantar", time: "20:00" },
  ],
  6: [
    { name: "Café da manhã", time: "07:00" },
    { name: "Lanche da manhã", time: "10:00" },
    { name: "Almoço", time: "12:30" },
    { name: "Lanche da tarde", time: "16:00" },
    { name: "Jantar", time: "20:00" },
    { name: "Ceia", time: "22:00" },
  ],
};

// Com 5 refeições a pessoa escolhe entre "Lanche da manhã" e "Ceia" (o ícone de
// trocar na linha dela). Com a Ceia, ela vem depois do jantar.
const MORNING_SNACK = "Lanche da manhã";
const SUPPER = "Ceia";

function mealList(count: number, supper: boolean) {
  const base = MEAL_NAME_TEMPLATES[count];
  if (count !== 5 || !supper) return base;
  return [...base.filter((m) => m.name !== MORNING_SNACK), { name: SUPPER, time: "22:00" }];
}

// O que foi preenchido antes de ir ao Stripe, para voltar do pagamento sem
// digitar de novo. Fica só nesta aba.
const STASH_KEY = "nootr_onboarding";

type Stash = { fullName: string; country: string; cycle: BillingCycle };

function readStash(): Stash | null {
  try {
    return JSON.parse(sessionStorage.getItem(STASH_KEY) ?? "null");
  } catch {
    return null;
  }
}

function writeStash(stash: Stash | null) {
  try {
    if (stash) sessionStorage.setItem(STASH_KEY, JSON.stringify(stash));
    else sessionStorage.removeItem(STASH_KEY);
  } catch {
    // Sem armazenamento: a pessoa só preenche o nome de novo.
  }
}

/**
 * Conta nova (sem has_profile ainda, ver GET /nootr/profile): país, assinatura,
 * alergias, gosto/despensa e meta calórica antes de entrar no app, ver
 * redirecionamento em app/dieta/page.tsx. Alergias vão pra
 * preferences.allergies (checagem determinística em
 * food_matcher.matches_allergen, nunca só a IA) e gosto/despensa em
 * preferences.likes/pantry, tudo contexto pra IA em todas as sugestões
 * automáticas (coringa, ajuste de fim de dia, alternativas, geração de dieta).
 * Observações livres (inclusive condições médicas) ficam só no Perfil. A etapa de
 * calorias deixa o
 * perfil pronto pra já poder gerar uma dieta pronta assim que entra no app, sem
 * precisar passar por Perfil antes. Com o pagamento ligado, o passo 2 leva ao
 * Stripe e só segue com a assinatura ativa; desligado, escolher mensal ou anual
 * só grava profile.billing_cycle.
 */
function OnboardingContent({ token }: { token: string }) {
  const router = useRouter();
  const [step, setStep] = useState<Step>("country");
  const [fullName, setFullName] = useState("");
  const [country, setCountry] = useState("BR");
  // Pré-selecionado no anual pra destacar a economia por padrão.
  const [cycle, setCycle] = useState<BillingCycle>("anual");
  const [allergies, setAllergies] = useState<string[]>([]);
  const [likesPantry, setLikesPantry] = useState<string[]>([]);
  const [pantryComplete, setPantryComplete] = useState(false);
  const [calState, setCalState] = useState<CalorieCalculatorState>(CALORIE_CALCULATOR_DEFAULT);
  const [mealCount, setMealCount] = useState(4);
  const [mealTimes, setMealTimes] = useState<string[]>(MEAL_NAME_TEMPLATES[4].map((m) => m.time));
  const [supper, setSupper] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  // Conta que já passou pelo onboarding (has_profile=true) mas nunca
  // completou o mínimo de despensa/favoritos (ver profile.pantry_complete),
  // conta antiga de antes desse mínimo existir ou que pulou o passo. Pula
  // direto pro passo de despensa, sem repetir país/plano/alergias/condições
  // médicas que ela já preencheu antes.
  const [resumeMode, setResumeMode] = useState(false);
  const [checkingResume, setCheckingResume] = useState(true);
  const [returned] = useState(readCheckoutReturn);
  const [billing, setBilling] = useState<BillingStatus | null>(null);
  const [paying, setPaying] = useState(false);
  const [payNotice, setPayNotice] = useState("");

  useEffect(() => {
    let active = true;
    let leaving = false;
    Promise.all([nootrApi.getProfile(token), nootrApi.getPreferences(token), loadBilling(token, returned)])
      .then(([profile, prefs, status]) => {
        if (!active) return;
        // Pagamento pendente se resolve na Assinatura, nunca assinando de novo.
        if (status.payment_pending) {
          leaving = true;
          router.replace("/plano");
          return;
        }
        setBilling(status);
        const stash = readStash();
        if (stash) {
          setFullName(stash.fullName);
          setCountry(stash.country);
          setCycle(stash.cycle);
        }
        if (status.billing_cycle) setCycle(status.billing_cycle);
        if (returned.result) {
          clearCheckoutReturn();
          if (returned.result === "success" && status.active) {
            setStep("allergies");
          } else {
            setStep("plan");
            setPayNotice(
              returned.result === "cancel"
                ? "Pagamento não concluído. Nada foi cobrado."
                : "Ainda não confirmamos o pagamento. Atualize a página em alguns instantes."
            );
          }
        }
        if (profile.has_profile && !profile.pantry_complete) {
          // Sem assinatura, a conta antiga paga primeiro e completa depois.
          if (!status.active) {
            leaving = true;
            router.replace("/plano");
            return;
          }
          // Carrega o que a conta já tinha, não só a despensa: sem isso,
          // `savePantryAndContinue` mandava `allergies: []` (o estado local
          // nunca foi preenchido nesse modo) e apagava alergias reais já
          // cadastradas (achado testando ao vivo: sumiu a alergia a lactose/
          // glúten de uma conta de teste real).
          setLikesPantry(prefs.pantry);
          setAllergies(prefs.allergies);
          setResumeMode(true);
          setStep("preferences");
        }
      })
      .catch(() => {
        // O passo 2 oferece tentar de novo quando o pagamento não carregou.
      })
      .finally(() => {
        if (active && !leaving) setCheckingResume(false);
      });
    return () => {
      active = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  async function savePantryAndContinue(onSuccess: () => void) {
    setError("");
    setSaving(true);
    try {
      await nootrApi.updatePreferences(token, {
        allergies,
        likes: likesPantry,
        pantry: likesPantry,
      });
      onSuccess();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu para salvar sua despensa. Tente de novo.");
    } finally {
      setSaving(false);
    }
  }

  // Voltar do Stripe pelo navegador restaura a página como estava.
  useEffect(() => {
    const restore = () => setPaying(false);
    window.addEventListener("pageshow", restore);
    return () => window.removeEventListener("pageshow", restore);
  }, []);

  async function pay() {
    setError("");
    setPayNotice("");
    setPaying(true);
    writeStash({ fullName, country, cycle });
    try {
      await goToCheckout(token, cycle, "onboarding");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu para abrir o pagamento. Tente de novo.");
      setPaying(false);
    }
  }

  const caloriesFilled = calorieCalculatorFilled(calState);
  const [caloriesProblems, setCaloriesProblems] = useState<string[]>([]);

  function patchCal(patch: Partial<CalorieCalculatorState>) {
    setCalState((s) => ({ ...s, ...patch }));
    setCaloriesProblems([]);
  }

  // Valores impossíveis (ex: altura 1,83) só são apontados ao tentar continuar.
  function continueFromCalories() {
    const problems = calorieCalculatorProblems(calState);
    setCaloriesProblems(problems);
    if (problems.length === 0) setStep("meals");
  }

  const meals = mealList(mealCount, supper);

  function changeMealCount(count: number) {
    setMealCount(count);
    setSupper(false);
    setMealTimes(MEAL_NAME_TEMPLATES[count].map((m) => m.time));
  }

  // Troca Lanche da manhã por Ceia (e vice-versa) sem perder os horários já ajustados.
  function swapSnack() {
    const next = mealList(mealCount, !supper);
    setMealTimes(
      next.map((meal) => {
        const at = meals.findIndex((m) => m.name === meal.name);
        return at >= 0 ? mealTimes[at] ?? meal.time : meal.time;
      })
    );
    setSupper(!supper);
  }

  function changeMealTime(index: number, time: string) {
    setMealTimes((prev) => prev.map((t, i) => (i === index ? time : t)));
  }

  async function finish() {
    setError("");
    setSaving(true);
    try {
      const profileBody = {
        full_name: fullName.trim() || undefined,
        country, billing_cycle: billing?.billing_cycle ?? cycle,
        ...calorieCalculatorPayload(calState),
      };
      await nootrApi.updateProfile(token, profileBody);
      await nootrApi.updatePreferences(token, {
        allergies,
        likes: likesPantry,
        pantry: likesPantry,
        meal_count: mealCount,
        meal_times: mealTimes,
        meal_names: meals.map((m) => m.name),
      });
      writeStash(null);
      router.replace("/dieta");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu para salvar seus dados. Tente de novo.");
      setSaving(false);
    }
  }

  if (checkingResume) {
    return <NootrLoader message={LOADING.onboarding} />;
  }

  // Quem só voltou pra completar a despensa vê um passo avulso, sem contagem.
  const stepNumber = resumeMode ? null : STEPS.indexOf(step) + 1;

  return (
    <div className={`mx-auto py-10 ${step === "plan" ? "max-w-3xl" : "max-w-lg"}`}>
      <div className="divider-orange mb-6" />
      {stepNumber !== null && (
        <p className="label-caps text-nootr-orangeSoft" aria-live="polite">
          Passo {stepNumber} de {STEPS.length}
        </p>
      )}

      {step === "country" && (
        <>
          <h1 className="font-display text-2xl text-nootr-white sm:text-4xl">Vamos começar...</h1>
          <p className="mt-2 text-sm text-nootr-muted">
            Preencha algumas informações rápidas pra deixar sua dieta do seu jeito:
          </p>
          <div className="mt-6">
            <label className="label-caps">Nome completo</label>
            <input
              className="input-field"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Seu nome completo"
            />
          </div>
          <div className="mt-4">
            <label className="label-caps">País</label>
            <select className="input-field" value={country} onChange={(e) => setCountry(e.target.value)}>
              <CountryOptions />
            </select>
          </div>
          <button type="button" onClick={() => setStep("plan")} className="btn-primary mt-8 w-full py-3">
            Continuar
          </button>
        </>
      )}

      {step === "plan" && (
        <>
          <h1 className="font-display text-2xl text-nootr-white sm:text-4xl">Sua assinatura</h1>
          <p className="mt-2 text-sm text-nootr-muted">
            Escolha o plano que mais faz sentido para você.
          </p>

          {payNotice && <p role="status" className="mt-4 text-sm text-nootr-gold">{payNotice}</p>}
          {error && <p role="alert" className="mt-4 text-sm text-nootr-orangeSoft">{error}</p>}

          <div className="mt-6">
            {billing?.enabled && billing.active ? (
              <div className="card mx-auto max-w-md text-center">
                <p className="text-sm text-nootr-white">
                  {billing.billing_cycle
                    ? `Sua assinatura está ativa, plano ${billing.billing_cycle}.`
                    : "Conta de administrador: acesso liberado, sem cobrança."}
                </p>
                <button type="button" onClick={() => setStep("allergies")} className="btn-primary mt-5 w-full py-3">
                  Continuar
                </button>
              </div>
            ) : (
              <PricingCard
                bonus
                cycle={cycle}
                onCycleChange={setCycle}
                action={
                  <button
                    type="button"
                    disabled={paying}
                    onClick={() => {
                      if (!billing) window.location.reload();
                      else if (billing.enabled) void pay();
                      else setStep("allergies");
                    }}
                    className="btn-primary w-full rounded-xl py-4 text-base"
                  >
                    {!billing ? (
                      "Tentar de novo"
                    ) : paying ? (
                      "Abrindo o pagamento…"
                    ) : (
                      <>
                        {billing.enabled ? "Ir para o pagamento" : "Continuar"} <span aria-hidden>→</span>
                      </>
                    )}
                  </button>
                }
              />
            )}
          </div>

          <button
            type="button"
            onClick={() => setStep("country")}
            className="mt-6 text-xs text-nootr-faint transition-colors hover:text-nootr-orangeSoft"
          >
            ← voltar
          </button>
        </>
      )}

      {step === "allergies" && (
        <>
          <h1 className="font-display text-2xl text-nootr-white sm:text-4xl">
            Você possui alguma alergia/intolerância alimentar?
          </h1>
          <p className="mt-2 text-sm text-nootr-muted">
            Esses alimentos serão evitados nas substituições.
            <br />
            Caso não haja nenhuma, clique em continuar.
          </p>
          <div className="mt-6">
            <AllergyPicker label="Alergias | Intolerâncias" value={allergies} onChange={setAllergies} />
          </div>
          <button type="button" onClick={() => setStep("preferences")} className="btn-primary mt-8 w-full py-3">
            Continuar
          </button>
          <button
            type="button"
            onClick={() => setStep("plan")}
            className="mt-4 text-xs text-nootr-faint transition-colors hover:text-nootr-orangeSoft"
          >
            ← voltar
          </button>
        </>
      )}

      {step === "preferences" && (
        <>
          <h1 className="font-display text-2xl text-nootr-white sm:text-4xl">O que você gosta ou costuma ter em casa?</h1>
          <p className="mt-2 text-sm text-nootr-muted">
            O Nootr prioriza esses alimentos nas substituições. Selecione:
          </p>
          <div className="mt-4">
            <PantryChecklist token={token} names={likesPantry} onStatus={setPantryComplete} />
          </div>
          <div className="mt-6">
            <TacoTagListInput
              token={token}
              label="Alimentos que você gosta ou costuma ter em casa"
              hideLabel
              hint="Não há limite de alimentos, quanto mais informações, melhor o funcionamento do Nootr."
              value={likesPantry}
              onChange={setLikesPantry}
            />
          </div>

          <p className="mt-6 text-sm text-nootr-muted">
            Você pode criar e adicionar outros alimentos posteriormente, caso não encontre na lista ou esqueça.
          </p>

          {error && <p className="mt-4 text-sm text-nootr-orangeSoft">{error}</p>}

          <button
            type="button"
            disabled={saving || !pantryComplete}
            onClick={() => savePantryAndContinue(() => (resumeMode ? router.replace("/dieta") : setStep("calories")))}
            className="btn-primary mt-8 w-full py-3 disabled:opacity-60"
          >
            {saving ? "Salvando…" : "Continuar"}
          </button>
          {!resumeMode && (
            <button
              type="button"
              onClick={() => setStep("allergies")}
              className="mt-4 text-xs text-nootr-faint transition-colors hover:text-nootr-orangeSoft"
            >
              ← voltar
            </button>
          )}
        </>
      )}

      {step === "calories" && (
        <>
          <h1 className="font-display text-2xl text-nootr-white sm:text-4xl">Qual sua meta calórica?</h1>
          <p className="mt-2 text-sm text-nootr-muted">
            Defina manualmente ou deixe o Nootr calcular a partir dos seus dados.
          </p>
          <div className="mt-6">
            <CalorieCalculator state={calState} onChange={patchCal} />
          </div>

          {caloriesProblems.length > 0 && (
            <div role="alert" className="mt-6 space-y-1 text-sm text-red-500">
              {caloriesProblems.map((problem) => (
                <p key={problem}>{problem}</p>
              ))}
            </div>
          )}
          {!caloriesFilled && (
            <p className="mt-6 text-xs text-nootr-faint">Preencha todos os campos para continuar.</p>
          )}
          <button
            type="button"
            disabled={!caloriesFilled}
            onClick={continueFromCalories}
            className={`btn-primary w-full py-3 disabled:opacity-60 ${caloriesFilled && !caloriesProblems.length ? "mt-8" : "mt-3"}`}
          >
            Continuar
          </button>
          <button
            type="button"
            onClick={() => setStep("preferences")}
            className="mt-4 text-xs text-nootr-faint transition-colors hover:text-nootr-orangeSoft"
          >
            ← voltar
          </button>
        </>
      )}

      {step === "meals" && (
        <>
          <h1 className="font-display text-2xl text-nootr-white sm:text-4xl">Quantas refeições você costuma fazer?</h1>
          <p className="mt-2 text-sm text-nootr-muted">
            Usamos isso pra montar sua dieta pronta no formato que você já está acostumado.
          </p>
          <div className="mt-6 flex flex-wrap gap-2">
            {[4, 5, 6].map((count) => (
              <button
                key={count}
                type="button"
                onClick={() => changeMealCount(count)}
                className={`chip ${mealCount === count ? "chip-active" : ""}`}
              >
                {count}
              </button>
            ))}
          </div>

          <div className="mt-6 space-y-3">
            {meals.map((meal, i) => (
              <div key={meal.name} className="flex items-center gap-3">
                <div className="flex w-40 shrink-0 items-center gap-1.5">
                  <label className="text-sm text-nootr-white">{meal.name}</label>
                  {mealCount === 5 && (meal.name === MORNING_SNACK || meal.name === SUPPER) && (
                    <button
                      type="button"
                      onClick={swapSnack}
                      title={`Trocar por ${meal.name === SUPPER ? MORNING_SNACK : SUPPER}`}
                      aria-label={`Trocar ${meal.name} por ${meal.name === SUPPER ? MORNING_SNACK : SUPPER}`}
                      className="tap text-nootr-muted transition-colors hover:text-nootr-orangeSoft"
                    >
                      <Icon name="swap" size={16} />
                    </button>
                  )}
                </div>
                <input
                  type="time"
                  className="input-field"
                  value={mealTimes[i] ?? meal.time}
                  onChange={(e) => changeMealTime(i, e.target.value)}
                />
              </div>
            ))}
          </div>

          {error && <p className="mt-4 text-sm text-nootr-orangeSoft">{error}</p>}

          <button type="button" onClick={finish} disabled={saving} className="btn-primary mt-8 w-full py-3 disabled:opacity-60">
            {saving ? "Salvando…" : "Concluir"}
          </button>
          <button
            type="button"
            onClick={() => setStep("calories")}
            className="mt-4 text-xs text-nootr-faint transition-colors hover:text-nootr-orangeSoft"
          >
            ← voltar
          </button>
        </>
      )}
    </div>
  );
}

export default function OnboardingPage() {
  return (
    <RequireAuth fallback={<NootrLoader message={LOADING.onboarding} />}>
      {(token) => <OnboardingContent token={token} />}
    </RequireAuth>
  );
}
