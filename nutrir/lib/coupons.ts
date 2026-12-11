export interface CouponDefinition {
  /** Percentual de desconto (0–100) sobre a base informada no checkout. */
  percent: number;
  label?: string;
  /** Só vale se o cliente nunca tiver feito um pedido antes (pelo e-mail autenticado). */
  firstPurchaseOnly?: boolean;
  /** Só vale para quem está cadastrado como paciente (ver findPacienteByCpf). */
  patientOnly?: boolean;
  /** Data limite (yyyy-mm-dd, fuso do servidor) até quando o cupom pode ser usado, inclusive. */
  expiresAt?: string;
  /** Zera a taxa de entrega do pedido incondicionalmente (não mexe no desconto sobre os itens). */
  freeDelivery?: boolean;
  /** Desconto no frete proporcional ao gasto: R$1 a cada R$20 do subtotal, até o valor total do frete. Ver computeSpendBasedFreeDeliveryCents em lib/order-pricing.ts. */
  spendBasedFreeDelivery?: boolean;
  /** Desconto progressivo por unidade do "prato do dia" (ver lib/pratododia.ts e computePratoDoDiaDiscountCents). Percent aqui fica 0, o valor real vem do cálculo por unidade. */
  progressiveDayDish?: boolean;
  /** Só pode ser usado uma vez por conta (e-mail autenticado). Ver hasUsedCouponByEmail em lib/supabase-db.ts. */
  oncePerCustomer?: boolean;
  /** Desconto fixo em centavos por combo (kit pronto ou monte seu combo) no pedido, não por marmita nem percentual. */
  flatPerComboCents?: number;
  /** Brinde: ao usar o cupom, 1 suco (tamanho P) com esse id entra no pedido com preço 0 (ver buildGiftJuiceItem em order-pricing.ts). */
  freeJuiceItemId?: string;
}

// NUTRIPAULA não entra aqui: é um cupom de parceiro de verdade (nutrir_partners,
// coupon_code = NUTRIPAULA), 5% de desconto pro cliente + pontos pra Paula, igual
// qualquer outro parceiro — ver lib/partners.ts.
const COUPONS: Record<string, CouponDefinition> = {
  PRIMEIRACOMPRA: { percent: 10, label: "10% DE DESCONTO", firstPurchaseOnly: true },
  PACIENTEVIP: { percent: 10, label: "10% DE DESCONTO", patientOnly: true },
  ENTREGA: { percent: 0, label: "DESCONTO NO FRETE", spendBasedFreeDelivery: true },
  PRATODODIA: { percent: 0, label: "PRATO DO DIA", progressiveDayDish: true },
  OBRIGADO10: { percent: 10, label: "10% DE DESCONTO", oncePerCustomer: true },
  // Brinde da sacola (QR code em /premio): 1 suco de laranja P grátis, uma vez por conta.
  PREMIO: { percent: 0, label: "1 SUCO DE LARANJA GRÁTIS", oncePerCustomer: true, freeJuiceItemId: "suco-laranja" },
};

/** Lista os cupons fixos (não inclui os de parceiro, que vêm do banco — ver lib/partners.ts). */
export function listCoupons(): (CouponDefinition & { code: string })[] {
  return Object.entries(COUPONS).map(([code, coupon]) => ({ code, ...coupon }));
}

export function normalizeCouponCode(code: string): string {
  return code.trim().toUpperCase();
}

export function getCoupon(code?: string | null): CouponDefinition | null {
  if (!code?.trim()) return null;
  return COUPONS[normalizeCouponCode(code)] ?? null;
}

export function computeCouponDiscountCents(baseCents: number, coupon: CouponDefinition): number {
  if (baseCents <= 0 || coupon.percent <= 0) return 0;
  return Math.round((baseCents * coupon.percent) / 100);
}

export interface CouponValidationContext {
  isFirstPurchase?: boolean;
  isPatient?: boolean;
  /** Só relevante quando coupon.oncePerCustomer. Telefone já usou esse cupom antes? */
  alreadyUsedByCustomer?: boolean;
}

/** Confere as restrições de um cupom (primeira compra, paciente, validade, uso único). Retorna null se estiver ok, ou a mensagem de erro. */
export function validateCouponRestrictions(
  coupon: CouponDefinition,
  ctx: CouponValidationContext
): string | null {
  if (coupon.expiresAt) {
    const today = new Date().toISOString().slice(0, 10);
    if (today > coupon.expiresAt) return "Este cupom expirou.";
  }
  if (coupon.firstPurchaseOnly && !ctx.isFirstPurchase) {
    return "Este cupom vale apenas na primeira compra.";
  }
  if (coupon.patientOnly && !ctx.isPatient) {
    return "Este cupom é exclusivo para pacientes VIP.";
  }
  if (coupon.oncePerCustomer && ctx.alreadyUsedByCustomer) {
    return "Este cupom já foi usado nessa conta.";
  }
  return null;
}
