import type { Meal } from "@/lib/types";

/** Primeiro alimento de uma refeição cujo nome contém `nameIncludes` (ex:
 * "café", "almoço"), sem acento pra casar "Café da manhã"/"café da tarde"
 * do mesmo jeito. `null` quando a pessoa não tem essa refeição ou ela está
 * vazia, aí quem chama cai no exemplo genérico. */
function firstFoodOf(meals: Meal[], nameIncludes: string): string | null {
  const meal = meals.find((m) => m.name.toLowerCase().includes(nameIncludes));
  return meal?.foods[0]?.name ?? null;
}

/** Exemplos da tela vazia do Noo: sempre que der, usa um alimento de verdade
 * da própria dieta (café da manhã e almoço) em vez de "pão"/"frango" fixos,
 * que não fazem sentido pra quem não tem esses alimentos no plano. A pizza
 * continua fixa, é só um exemplo de imprevisto, não precisa vir da dieta.
 *
 * `meals` tem que ser o TEMPLATE original (sem os ajustes de hoje, ver
 * `original_diet` em `GET /nootr/diets/today`), não o dia já materializado:
 * sugerir "não comi X" pra um alimento que uma troca de hoje já tirou da
 * dieta não faz sentido nenhum. */
export function buildSuggestions(meals: Meal[]): string[] {
  const cafeFood = firstFoodOf(meals, "café");
  const almocoFood = firstFoodOf(meals, "almoço");
  return [
    cafeFood ? `Não comi ${cafeFood} no café` : "Não comi o pão do café",
    "Vou comer pizza no jantar",
    almocoFood ? `Estou sem ${almocoFood} pro almoço` : "Estou sem frango pro almoço",
  ];
}
