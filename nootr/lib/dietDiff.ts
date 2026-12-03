import type { Meal } from "@/lib/types";

/** Só o que a pessoa vê na tela: campos internos que o ajuste acrescente não
 * contam como alteração. */
function visible(meals: Meal[]): string {
  return JSON.stringify(
    meals.map((meal) => [
      meal.name,
      meal.time,
      meal.foods.map((f) => [
        f.name,
        f.quantity,
        f.grams ?? null,
        Math.round(f.calories),
        Math.round(f.protein_g),
        Math.round(f.carbs_g),
        Math.round(f.fat_g),
      ]),
    ])
  );
}

/** O dia de hoje está diferente da dieta que a pessoa montou? */
export function hasDayChanges(today: Meal[], original: Meal[]): boolean {
  return visible(today) !== visible(original);
}
