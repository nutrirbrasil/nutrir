import Link from "next/link";
import { MacroBar } from "@/components/DietView";
import { formatQuantityWithGrams } from "@/lib/units";
import type { Diet, Meal } from "@/lib/types";

// Uma refeição continua sendo "a próxima" por 1h depois do horário marcado.
const GRACE_MINUTES = 60;

function minutesOf(time: string): number | null {
  const match = /^(\d{1,2}):(\d{2})/.exec(time.trim());
  return match ? Number(match[1]) * 60 + Number(match[2]) : null;
}

/** Primeira refeição ainda por fazer: ignora as que a pessoa marcou como já
 * feitas (checklist do Noo) e as que ficaram pra trás no relógio. */
export function nextMeal(meals: Meal[], eatenIds: string[], now: Date): Meal | null {
  const eaten = new Set(eatenIds);
  const open = meals.filter((m) => m.foods.length > 0 && !eaten.has(m.id));
  const nowMinutes = now.getHours() * 60 + now.getMinutes();
  const upcoming = open
    .map((meal) => ({ meal, at: minutesOf(meal.time) }))
    .filter((x): x is { meal: Meal; at: number } => x.at !== null && x.at + GRACE_MINUTES >= nowMinutes)
    .sort((a, b) => a.at - b.at);
  return upcoming[0]?.meal ?? open.find((m) => minutesOf(m.time) === null) ?? null;
}

function sum(meals: Meal[]) {
  const total = { calories: 0, protein: 0, carbs: 0, fat: 0 };
  for (const meal of meals) {
    for (const food of meal.foods) {
      total.calories += food.calories;
      total.protein += food.protein_g;
      total.carbs += food.carbs_g;
      total.fat += food.fat_g;
    }
  }
  return total;
}

/** Resumo do dia na Homepage: calorias e macros do plano de hoje (já com os
 * ajustes) e a próxima refeição. */
export function TodayCard({ diet, eatenIds }: { diet: Diet; eatenIds: string[] }) {
  const total = sum(diet.meals);
  const meal = nextMeal(diet.meals, eatenIds, new Date());

  return (
    <section className="card">
      <div className="flex items-baseline justify-between gap-3">
        <p className="label-caps mb-0">Seu plano de hoje</p>
        <Link href="/dieta" className="tap shrink-0 text-xs text-nootr-orangeSoft underline-offset-4 hover:underline">
          Ver dieta completa
        </Link>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-x-6 gap-y-5 sm:grid-cols-4">
        <MacroBar label="Calorias" current={Math.round(total.calories)} target={diet.daily_calories} unit="kcal" />
        <MacroBar label="Proteína" current={Math.round(total.protein)} target={diet.daily_protein_g} unit="g" />
        <MacroBar label="Carbos" current={Math.round(total.carbs)} target={diet.daily_carbs_g} unit="g" />
        <MacroBar label="Gorduras" current={Math.round(total.fat)} target={diet.daily_fat_g} unit="g" />
      </div>

      <div className="mt-5 border-t border-nootr-line pt-4">
        {meal ? (
          <>
            <div className="flex items-baseline justify-between gap-3">
              <p className="min-w-0">
                <span className="num block text-[10px] uppercase tracking-caps text-nootr-orangeSoft">
                  Próxima refeição
                </span>
                <span className="font-display text-xl text-nootr-white">{meal.name}</span>
              </p>
              <p className="num shrink-0 text-xs text-nootr-faint">
                {meal.time && `${meal.time} · `}
                {Math.round(sum([meal]).calories)} kcal
              </p>
            </div>
            <ul className="mt-2.5 space-y-1.5">
              {meal.foods.map((food, i) => (
                <li key={`${food.name}-${i}`} className="flex items-baseline justify-between gap-4 text-sm">
                  <span className="text-nootr-white">{food.name}</span>
                  <span className="num shrink-0 text-right text-xs text-nootr-muted">
                    {formatQuantityWithGrams(food.quantity, food.grams ?? null)}
                  </span>
                </li>
              ))}
            </ul>
          </>
        ) : (
          <p className="text-sm text-nootr-muted">Não há mais refeições previstas para hoje.</p>
        )}
      </div>
    </section>
  );
}
