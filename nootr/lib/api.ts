import type {
  AdminPendingDiet,
  BillingStatus,
  PantryCheck,
  BarcodeFood,
  CustomFood,
  CustomFoodInput,
  Diet,
  DietImportConfirmInput,
  DietImportPreview,
  DietSummary,
  Feedback,
  FeedbackKind,
  FoodInput,
  Meal,
  MealInput,
  PantryMatch,
  Preferences,
  Profile,
  Recipe,
  SubstitutionAction,
  NooConversation,
  NooReply,
  StreakStats,
  SubstitutionResult,
  TacoFoodResult,
} from "./types";

const API_URL = process.env.NEXT_PUBLIC_NOOTR_API_URL || "http://127.0.0.1:8000";

async function api<T>(path: string, token: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    cache: "no-store",
    ...options,
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
      ...options?.headers,
    },
  });
  // Falta assinar ou pagar (pode acontecer com o app já aberto): vai para a
  // Assinatura, que explica o que fazer.
  if (res.status === 402 && window.location.pathname !== "/plano") window.location.assign("/plano");
  if (!res.ok) {
    let detail = "";
    try {
      const body = await res.json();
      detail = typeof body?.detail === "string" ? body.detail : "";
    } catch {
      detail = await res.text();
    }
    throw new Error(detail || `Erro ${res.status}`);
  }
  return res.json();
}

export const nootrApi = {
  // Assinatura (Stripe). Com o pagamento desligado, status vem com enabled=false.
  billing: {
    status: (token: string) => api<BillingStatus>("/nootr/billing/status", token),
    checkout: (token: string, body: { cycle: "mensal" | "anual"; return_to: "onboarding" | "plano" }) =>
      api<{ url: string }>("/nootr/billing/checkout", token, { method: "POST", body: JSON.stringify(body) }),
    sync: (token: string, sessionId: string) =>
      api<BillingStatus>("/nootr/billing/sync", token, {
        method: "POST",
        body: JSON.stringify({ session_id: sessionId }),
      }),
    portal: (token: string) => api<{ url: string }>("/nootr/billing/portal", token, { method: "POST" }),
    pay: (token: string) => api<{ url: string }>("/nootr/billing/pay", token, { method: "POST" }),
    upgrade: (token: string) => api<{ url: string }>("/nootr/billing/upgrade", token, { method: "POST" }),
    refresh: (token: string) => api<BillingStatus>("/nootr/billing/refresh", token, { method: "POST" }),
  },

  // Quanto da despensa já cumpre o mínimo (proteína, carboidrato, gordura e total).
  checkPantry: (token: string, pantry: string[]) =>
    api<PantryCheck>("/nootr/preferences/pantry-check", token, {
      method: "POST",
      body: JSON.stringify({ pantry }),
    }),

  sendFeedback: (token: string, body: { kind: FeedbackKind; message: string }) =>
    api<{ ok: boolean }>("/nootr/feedback", token, { method: "POST", body: JSON.stringify(body) }),

  // dieta do dia (null + needs_setup quando o usuário ainda não montou nada).
  // has_pending_review: já existe uma dieta gerada por IA (ver generateDiet)
  // aguardando revisão de um nutricionista parceiro, nunca é a dieta ativa.
  getTodayDiet: (token: string) =>
    api<{
      date: string;
      diet: Diet | null;
      // Dieta template (a que o usuário montou), sem os ajustes de hoje. Só
      // vem null junto com `diet: null` (dia ainda sem plano materializado).
      original_diet: Diet | null;
      needs_setup: boolean;
      has_pending_review: boolean;
    }>("/nootr/diets/today", token),

  // dietas montadas (uma única ou uma por dia da semana)
  listDiets: (token: string) =>
    api<{ diets: DietSummary[]; weekday_labels: string[]; has_pending_review: boolean }>(
      "/nootr/diets", token
    ),
  // Gera uma dieta básica batendo a meta calórica/macro do perfil, entra
  // em revisão de um nutricionista parceiro (até 24h) antes de ficar visível.
  generateDiet: (token: string) =>
    api<{ status: "pending_review" }>("/nootr/diets/generate", token, { method: "POST" }),
  saveDiet: (
    token: string,
    body: { name: string; weekday: number | null; target_calories?: number; meals: MealInput[] }
  ) => api<DietSummary>("/nootr/diets", token, { method: "POST", body: JSON.stringify(body) }),
  deleteDiet: (token: string, dietId: string) =>
    api<{ ok: boolean }>(`/nootr/diets/${dietId}`, token, { method: "DELETE" }),
  // Volta a dieta pra versão que o Nootr entregou (só existe quando
  // DietSummary.source_meals está preenchido, ver POST /nootr/diets/{id}/restore).
  restoreDiet: (token: string, dietId: string) =>
    api<DietSummary>(`/nootr/diets/${dietId}/restore`, token, { method: "POST" }),
  // Importação, etapa 1/2: sobe o documento da dieta (PDF/Word/Excel), a IA lê
  // o(s) cardápio(s) e casa na TACO, mas NÃO salva nada ainda. Pratos
  // compostos decompostos vêm marcados com `dish_name` em cada Food (ver
  // DishReviewModal) pro usuário decidir salvar/alterar/destrinchar antes de
  // chamar confirmDietImport. multipart/form-data, não usa o helper `api()`.
  previewDietImport: async (token: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    const res = await fetch(`${API_URL}/nootr/diets/import/preview`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
      body: form,
    });
    if (!res.ok) {
      let detail = "";
      try {
        const body = await res.json();
        detail = typeof body?.detail === "string" ? body.detail : "";
      } catch {
        detail = await res.text();
      }
      throw new Error(detail || `Erro ${res.status}`);
    }
    return res.json() as Promise<DietImportPreview>;
  },
  // Importação, etapa 2/2: grava o resultado do preview (revisado ou não), distribui
  // os cardápios pelos 7 dias e atualiza perfil/preferências.
  confirmDietImport: (token: string, body: DietImportConfirmInput) =>
    api<{
      diets: DietSummary[];
      menus_found: number;
      preferences: Preferences;
      profile: Partial<Profile>;
    }>("/nootr/diets/import/confirm", token, { method: "POST", body: JSON.stringify(body) }),

  // Noo, o chat do Nootr: conversa que aplica as mudanças do dia (ver
  // backend routes/nootr/noo.py). Limite diário dividido com os ajustes manuais.
  noo: {
    getConversation: (token: string) => api<NooConversation>("/nootr/noo", token),
    // Checklist inicial ("quais refeições você já fez hoje"), ver
    // components/NooChat.tsx. Não é uma mensagem de chat, não consome o
    // limite diário. Devolve o conjunto acumulado (une com o que já existia).
    setAlreadyEaten: (token: string, mealIds: string[]) =>
      api<{ already_eaten_ids: string[] }>("/nootr/noo/already-eaten", token, {
        method: "PUT", body: JSON.stringify({ meal_ids: mealIds }),
      }),
    send: (token: string, text: string) =>
      api<NooReply>("/nootr/noo", token, { method: "POST", body: JSON.stringify({ text }) }),
    // Mesma conversa, falada. O áudio é transcrito no backend e o texto
    // segue o mesmo caminho de uma mensagem digitada (consome uma mensagem do
    // dia igual). multipart/form-data, não usa o helper `api()`.
    sendAudio: async (token: string, audio: Blob) => {
      const form = new FormData();
      form.append("file", audio, "audio.webm");
      const res = await fetch(`${API_URL}/nootr/noo/audio`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        body: form,
      });
      if (!res.ok) {
        let detail = "";
        try {
          const body = await res.json();
          detail = typeof body?.detail === "string" ? body.detail : "";
        } catch {
          detail = await res.text();
        }
        throw new Error(detail || `Erro ${res.status}`);
      }
      return res.json() as Promise<NooReply>;
    },
    // Limpa a conversa E desfaz os ajustes do dia (volta a dieta pro
    // original), rende +1 mensagem no limite até um teto por plano.
    reset: (token: string) =>
      api<{ ok: boolean; remaining: number; limit: number }>("/nootr/noo", token, { method: "DELETE" }),
  },

  // sequência de dias de uso (check-in passivo, ver services/streak.py)
  getStreak: (token: string) => api<StreakStats>("/nootr/stats/streak", token),

  // perfil (plano, dados corporais, fórmula de cálculo calórico)
  getProfile: (token: string) => api<Profile>("/nootr/profile", token),
  updateProfile: (token: string, body: Partial<Omit<Profile, "user_id">>) =>
    api<Profile>("/nootr/profile", token, { method: "PUT", body: JSON.stringify(body) }),
  // Exclui a conta inteira, sem volta (dieta, preferências, conversas do
  // Noo, alimentos/receitas próprias e o login).
  deleteAccount: (token: string) => api<{ ok: boolean }>("/nootr/profile", token, { method: "DELETE" }),

  // preferências (alergias, não gosta, gosta, despensa), contexto para a IA
  getPreferences: (token: string) => api<Preferences>("/nootr/preferences", token),
  updatePreferences: (token: string, body: Partial<Omit<Preferences, "user_id">>) =>
    api<Preferences>("/nootr/preferences", token, { method: "PUT", body: JSON.stringify(body) }),

  // substituições com alimentos estruturados da TACO
  suggestSubstitution: (
    token: string,
    body: {
      action: SubstitutionAction;
      meal_id: string | null;
      foods: FoodInput[];
      // ate_different / will_eat_different: nomes dos alimentos planejados
      // que não foram comidos, o resto da refeição permanece intacto.
      skipped_food_names?: string[];
      // will_eat_different: refeições que a pessoa já comeu hoje (ficam de
      // fora do reajuste, independente da ordem na lista).
      already_eaten_meal_ids?: string[];
      missing_food_name?: string;
    }
  ) =>
    api<SubstitutionResult>("/nootr/substitutions", token, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  // Desfaz o último ajuste do dia (volta day_plans.previous_meals). Um passo
  // só: serve pra corrigir um registro que saiu errado, não é histórico.
  undoSubstitution: (token: string) =>
    api<{ ok: boolean; meals: Meal[] }>("/nootr/substitutions/undo", token, { method: "POST" }),

  // "Estou em falta": opções da despensa com o mesmo perfil de macro do alimento que falta.
  // anchorKcal: calorias reais do alimento que falta NA refeição (a pessoa
  // escolhe de um select que já mostra a quantidade exata), pra ancorar a
  // porção certa em vez do padrão genérico de 150g do food_matcher.
  missingFoodOptions: (token: string, foodName: string, anchorKcal?: number, mealName = "") =>
    api<{ missing_food: string; profile: string; pantry_matches: PantryMatch[] }>(
      `/nootr/substitutions/missing-food-options?food_name=${encodeURIComponent(foodName)}` +
        (anchorKcal ? `&anchor_kcal=${anchorKcal}` : "") +
        (mealName ? `&meal_name=${encodeURIComponent(mealName)}` : ""),
      token
    ),
  // "Outras opções": a IA sugere o que pode substituir o item em falta. `more`
  // pede opções diferentes (são no máximo 2 buscas por alimento por dia).
  suggestAlternatives: (token: string, missingFoodName: string, anchorKcal?: number, more = false, mealName = "") =>
    api<{ suggestions: PantryMatch[]; searches_left: number }>("/nootr/substitutions/alternatives", token, {
      method: "POST",
      body: JSON.stringify({ missing_food_name: missingFoodName, anchor_kcal: anchorKcal, more, meal_name: mealName }),
    }),

  // autocomplete da TACO (nomes de exibição)
  searchFoods: (token: string, q: string) =>
    api<{ results: TacoFoodResult[] }>(`/nootr/foods/search?q=${encodeURIComponent(q)}`, token),
  // código de barras (Open Food Facts)
  lookupBarcode: (token: string, code: string) =>
    api<BarcodeFood>(`/nootr/foods/barcode/${encodeURIComponent(code)}`, token),

  // alimentos cadastrados à mão pelo usuário, permanentes na conta, pendentes
  // de revisão pra entrar na base TACO geral (ver services/repository.py)
  createCustomFood: (token: string, body: CustomFoodInput) =>
    api<CustomFood>("/nootr/foods/custom", token, { method: "POST", body: JSON.stringify(body) }),
  listCustomFoods: (token: string) => api<{ results: CustomFood[] }>("/nootr/foods/custom", token),
  updateCustomFood: (token: string, foodId: string, body: CustomFoodInput) =>
    api<CustomFood>(`/nootr/foods/custom/${foodId}`, token, { method: "PUT", body: JSON.stringify(body) }),
  deleteCustomFood: (token: string, foodId: string) =>
    api<{ ok: boolean }>(`/nootr/foods/custom/${foodId}`, token, { method: "DELETE" }),

  // receitas próprias (pratos compostos salvos à mão, ex: "Crepioca")
  listRecipes: (token: string) => api<{ results: Recipe[] }>("/nootr/recipes", token),
  // Receitas aprovadas de outros usuários (ver /aprovar), "receitas da comunidade".
  listGlobalRecipes: (token: string) => api<{ results: Recipe[] }>("/nootr/recipes/global", token),
  createRecipe: (token: string, body: { name: string; ingredients: FoodInput[] }) =>
    api<Recipe>("/nootr/recipes", token, { method: "POST", body: JSON.stringify(body) }),
  updateRecipe: (token: string, recipeId: string, body: { name: string; ingredients: FoodInput[] }) =>
    api<Recipe>(`/nootr/recipes/${recipeId}`, token, { method: "PUT", body: JSON.stringify(body) }),
  deleteRecipe: (token: string, recipeId: string) =>
    api<{ ok: boolean }>(`/nootr/recipes/${recipeId}`, token, { method: "DELETE" }),

  // Admin only (/aprovar), fila de aprovação global de receitas e alimentos
  // customizados pendentes de qualquer usuário. O backend devolve 403 pra
  // quem não é o admin (ver routes/nootr/admin.py).
  admin: {
    listFeedback: (token: string) => api<{ results: Feedback[] }>("/nootr/admin/feedback", token),
    deleteFeedback: (token: string, id: string) =>
      api<{ ok: boolean }>(`/nootr/admin/feedback/${id}`, token, { method: "DELETE" }),
    listPendingRecipes: (token: string) => api<{ results: Recipe[] }>("/nootr/admin/recipes/pending", token),
    approveRecipe: (token: string, id: string) =>
      api<Recipe>(`/nootr/admin/recipes/${id}/approve`, token, { method: "POST" }),
    rejectRecipe: (token: string, id: string) =>
      api<Recipe>(`/nootr/admin/recipes/${id}/reject`, token, { method: "POST" }),
    listPendingCustomFoods: (token: string) =>
      api<{ results: CustomFood[] }>("/nootr/admin/custom-foods/pending", token),
    approveCustomFood: (token: string, id: string) =>
      api<CustomFood>(`/nootr/admin/custom-foods/${id}/approve`, token, { method: "POST" }),
    rejectCustomFood: (token: string, id: string) =>
      api<CustomFood>(`/nootr/admin/custom-foods/${id}/reject`, token, { method: "POST" }),
    listPendingDiets: (token: string) =>
      api<{ results: AdminPendingDiet[] }>("/nootr/admin/diets/pending", token),
    updateDiet: (token: string, id: string, meals: MealInput[]) =>
      api<AdminPendingDiet>(`/nootr/admin/diets/${id}`, token, {
        method: "PUT", body: JSON.stringify({ meals }),
      }),
    approveDiet: (token: string, id: string) =>
      api<AdminPendingDiet>(`/nootr/admin/diets/${id}/approve`, token, { method: "POST" }),
    rejectDiet: (token: string, id: string) =>
      api<{ ok: boolean }>(`/nootr/admin/diets/${id}/reject`, token, { method: "POST" }),
    regenerateDiet: (token: string, id: string) =>
      api<AdminPendingDiet>(`/nootr/admin/diets/${id}/regenerate`, token, { method: "POST" }),
  },
};
