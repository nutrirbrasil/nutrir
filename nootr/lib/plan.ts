import type { IconName } from "@/components/Icon";

// Uma assinatura só, no mensal ou no anual, com os mesmos recursos. Fonte única
// dos preços e do que está incluído, usada na página de vendas, no onboarding e
// em /plano. A cobrança é feita pelo Stripe (BILLING_ENABLED no backend): os
// preços cadastrados lá precisam ser IGUAIS aos daqui. O anual é cobrado à vista
// (ANNUAL_TOTAL), o valor "por mês" dele é o equivalente, pra comparar.
export const PLAN_PRICES = { mensal: 65, anual: 29.9 } as const;
export const ANNUAL_TOTAL = 359;
export const ANNUAL_OFF = Math.round((1 - PLAN_PRICES.anual / PLAN_PRICES.mensal) * 100);
// Quanto o anual custa a menos que 12 meses no mensal.
export const ANNUAL_SAVINGS = PLAN_PRICES.mensal * 12 - ANNUAL_TOTAL;

export type BillingCycle = "mensal" | "anual";

// Mínimo da despensa/favoritos pedido no cadastro e no Perfil. Quem confere de
// verdade é o servidor (food_matcher.PANTRY_MIN_*): este é só o que a tela mostra
// antes da primeira resposta, e precisa ser o mesmo.
export const PANTRY_MINIMUM = { total: 10, protein: 3, carb: 4, fat: 2 };

// Prazo para pagar uma renovação que falhou, antes de a assinatura ser cancelada.
// Quem cancela é o Stripe: o número precisa ser o mesmo configurado lá.
export const PAYMENT_GRACE_DAYS = 7;

export function formatCurrency(value: number): string {
  return `R$ ${value.toFixed(2).replace(".", ",")}`;
}

// Lista completa de países mora em lib/countries.ts (COUNTRY_OPTIONS).

// Bônus mostrado no cartão da assinatura (ver components/PricingCard.tsx). O
// percentual de desconto de cada ciclo está em NUTRITIONIST_DISCOUNT_PCT_*.
export const PLAN_BONUS: { icon: IconName; lead: string; text: string }[] = [
  {
    icon: "gift",
    lead: "Ganhe uma dieta:",
    text: "Caso não tenha um plano alimentar, receba uma dieta feita pelo Nootr e revisada por nutricionista.",
  },
  {
    icon: "percent",
    lead: "Desconto em consultas",
    text: "com a nutricionista cofundadora do Nootr, referência em emagrecimento e hipertrofia no país.",
  },
];

// Aviso legal de responsabilidade da dieta gerada automaticamente, exibido
// só na tela de gerar dieta (components/DietBuilder.tsx), não no card do plano.
export const DIET_DISCLAIMER = "Essa é uma dieta básica e não substitui um acompanhamento nutricional individual.";

// Aviso de unicidade/qualidade exibido em destaque junto do botão de gerar
// dieta, a geração só acontece uma vez por usuário (ver
// profiles.ai_diet_generated_at / POST /nootr/diets/generate), então reforça
// revisar perfil e preferências antes de prosseguir.
export const GENERATE_DIET_WARNING =
  "Você só tem direito a uma dieta gerada pelo Nootr. Confira se seus dados e preferências estão certos antes de continuar: a dieta é montada 100% a partir deles, então quanto mais completo seu perfil, melhor o resultado.";

// Passo a passo exibido na tela de gerar dieta (components/DietBuilder.tsx).
export const GENERATE_DIET_STEPS = [
  'O Nootr monta uma dieta de acordo com sua meta calórica e preferências definidas em "Perfil"',
  "Um nutricionista parceiro revisa o plano e faz as alterações necessárias antes de chegar até você.",
  "Você recebe a dieta por aqui mesmo, dentro do prazo de 24h.",
];

// Desconto no acompanhamento individualizado da nutricionista cofundadora do
// Nootr, um dos objetivos do app é gerar fluxo de pacientes pra ela, então
// todo assinante tem desconto, e o anual ganha um percentual maior como
// incentivo de compromisso. Sem integração de pagamento/cupom real ainda: é só
// um link informativo, o desconto é combinado diretamente com ela.
export const NUTRITIONIST_DISCOUNT_PCT_MONTHLY = 10;
export const NUTRITIONIST_DISCOUNT_PCT_ANNUAL = 20;

// Página interna que explica a parceria e direciona pro agendamento, é ela
// que aparece nos CTAs do app, nunca o link externo direto (ver
// app/nootricionista/page.tsx).
export const NOOTRICIONISTA_PATH = "/nootricionista";

