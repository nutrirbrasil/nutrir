import { computeCouponDiscountCents, getCoupon, normalizeCouponCode, type CouponDefinition } from "./coupons";
import { getComboCardTotalCents } from "./combo-builder-data";
import { getKitContentLines } from "./kit-contents-data";
import { KIT_PRODUCTS, MENU_SECTIONS, type MarmitaSize } from "./menu-data";
import { getBebidaById } from "./bebida-data";
import { getJuiceCatalogPricing, type JuiceSize } from "./juice-data";
import { isCardPayment, isCashDiscountPayment, normalizePaymentMethod } from "./payment-utils";
import { getPratoDoDia, pratoDoDiaPercentForRank } from "./pratododia";
import type { OrderItem, PaymentMethod } from "./types";

/** Marmita avulsa: cartão = +R$ 2,00 acima do pix/dinheiro (ex.: 22,99 → 24,99). */
export const MARMITA_CARD_SURCHARGE_CENTS = 200;

export function getMarmitaCardPriceCents(cashPriceCents: number): number {
  return cashPriceCents + MARMITA_CARD_SURCHARGE_CENTS;
}

export function getItemAddonsCents(item: OrderItem): number {
  return item.addons_cents ?? 0;
}

export function getItemCashTotalCents(item: OrderItem): number {
  return item.price_cents + getItemAddonsCents(item);
}

function isSingleMarmitaItem(item: OrderItem): boolean {
  return (
    !!item.section_id &&
    item.section_id !== "kit" &&
    item.section_id !== "combo" &&
    item.section_id !== "suco" &&
    item.section_id !== "bebida"
  );
}

function parseKitMenuId(menuId: string | null | undefined) {
  if (!menuId) return null;
  const base = menuId.split("-addons-")[0] ?? menuId;
  const match = base.match(/^kit-(premium|frango|carne|misto)-(\d+)-(P|G)$/);
  if (!match) return null;
  return {
    kitId: match[1] as "premium" | "frango" | "carne" | "misto",
    meals: Number(match[2]),
    size: match[3] as MarmitaSize,
  };
}

/** Preço de referência (valor "De" / cartão). */
export function getItemListPriceCents(item: OrderItem): number {
  const addons = getItemAddonsCents(item);

  if (item.section_id === "combo" || item.item_id === "combo-build") {
    return getComboCardTotalCents(item.price_cents) + addons;
  }

  const kit = parseKitMenuId(item.menu_id ?? undefined);
  if (kit) {
    const product = KIT_PRODUCTS.find((p) => p.id === kit.kitId);
    const tier = product?.tiers.find((t) => t.meals === kit.meals);
    const pricing = tier?.prices[kit.size];
    if (pricing) return pricing.card_total_cents + addons;
  }

  if (item.section_id === "suco") {
    const juicePricing = getJuiceCatalogPricing(item.item_id, item.size as JuiceSize | undefined);
    if (juicePricing) return juicePricing.card_cents + addons;
  }

  if (item.section_id === "bebida") {
    const bebida = getBebidaById(item.item_id);
    if (bebida) return bebida.price_cents + addons;
  }

  if (isSingleMarmitaItem(item)) {
    return getMarmitaCardPriceCents(getItemCashTotalCents(item));
  }

  return getMarmitaCardPriceCents(item.price_cents) + addons;
}

export function getItemChargeCents(item: OrderItem, method?: PaymentMethod): number {
  if (isCardPayment(method)) return getItemListPriceCents(item);
  return getItemCashTotalCents(item);
}

function getComboBuildMealCount(name: string): number {
  const match = name.match(/^Combo,\s*(\d+)\s*marmitas/);
  return match ? Number(match[1]) : 0;
}

/** "Combo, 5 marmitas (Frango da Casa P ×2, Carne da Casa G ×3)" -> soma as unidades cujo nome (sem tamanho) está em dishNames. */
function countComboBuildDishUnits(name: string, dishNames: Set<string>): number {
  const inner = name.match(/\(([^)]*)\)$/)?.[1];
  if (!inner) return 0;
  let total = 0;
  for (const part of inner.split(",")) {
    const match = part.trim().match(/^(.*)\s+(P|G)\s*×(\d+)$/);
    if (!match) continue;
    if (dishNames.has(match[1].trim())) total += Number(match[3]);
  }
  return total;
}

/**
 * Preço (em centavos) de cada unidade do "prato do dia" presente no pedido, uma
 * entrada por unidade, na ordem em que aparecem nos itens. Usado só para
 * distribuir o desconto progressivo do cupom PRATODODIA (ver lib/pratododia.ts).
 * Cobre marmita avulsa (exata), kit pronto (composição fixa por tier/tamanho) e
 * "monte seu combo" (composição só existe no texto do nome do item, ver
 * countComboBuildDishUnits, mesmo nível de "melhor esforço" já aceito para o
 * preço dos combos, que também não é reconferido linha a linha no servidor).
 */
function getPratoDoDiaUnitPricesCents(
  items: OrderItem[],
  method: PaymentMethod | undefined,
  date: Date
): number[] {
  const today = getPratoDoDia(date);
  const dishItemIds = new Set(today.dishes.map((d) => d.itemId));
  const dishNames = new Set(today.dishes.map((d) => d.name));
  const card = isCardPayment(method);
  const prices: number[] = [];

  for (const item of items) {
    if (isSingleMarmitaItem(item) && item.item_id && dishItemIds.has(item.item_id)) {
      const unitPrice = getItemChargeCents(item, method);
      for (let i = 0; i < item.quantity; i++) prices.push(unitPrice);
      continue;
    }

    const kit = parseKitMenuId(item.menu_id ?? undefined);
    if (kit) {
      const product = KIT_PRODUCTS.find((p) => p.id === kit.kitId);
      const tier = product?.tiers.find((t) => t.meals === kit.meals);
      const pricing = tier?.prices[kit.size];
      if (!pricing) continue;
      const unitsPerKit = getKitContentLines(kit.kitId, kit.meals)
        .filter((line) => dishNames.has(line.label))
        .reduce((sum, line) => sum + line.count, 0);
      if (unitsPerKit <= 0) continue;
      const perMealCents = card ? pricing.card_per_meal_cents : pricing.cash_per_meal_cents;
      for (let box = 0; box < item.quantity; box++) {
        for (let i = 0; i < unitsPerKit; i++) prices.push(perMealCents);
      }
      continue;
    }

    if (item.section_id === "combo" || item.item_id === "combo-build") {
      const totalMeals = getComboBuildMealCount(item.name);
      const dishUnits = countComboBuildDishUnits(item.name, dishNames);
      if (totalMeals <= 0 || dishUnits <= 0) continue;
      const avgUnitCents = Math.round(getItemChargeCents(item, method) / totalMeals);
      for (let box = 0; box < item.quantity; box++) {
        for (let i = 0; i < dishUnits; i++) prices.push(avgUnitCents);
      }
    }
  }

  return prices;
}

export function computePratoDoDiaDiscountCents(
  items: OrderItem[],
  method?: PaymentMethod,
  date: Date = new Date()
): number {
  const prices = getPratoDoDiaUnitPricesCents(items, method, date);
  const total = prices.reduce(
    (sum, priceCents, index) => sum + (priceCents * pratoDoDiaPercentForRank(index + 1)) / 100,
    0
  );
  return Math.round(total);
}

/** Desconto fixo por combo (kit pronto ou monte seu combo) no pedido, não por marmita nem percentual. Cada combo = uma unidade de item.quantity nas linhas com section_id "kit" ou "combo". */
export function computeFlatPerComboDiscountCents(items: OrderItem[], perComboCents: number): number {
  return items.reduce((sum, item) => {
    if (item.section_id === "kit" || item.section_id === "combo") {
      return sum + perComboCents * item.quantity;
    }
    return sum;
  }, 0);
}

/** Cupom de brinde: 1 suco (P) grátis. O cliente precisa ter o suco no carrinho; se pediu o G, só o valor do P é abatido. */
export function hasFreeJuiceInCart(items: OrderItem[], juiceItemId: string): boolean {
  return items.some((i) => i.section_id === "suco" && i.item_id === juiceItemId && i.quantity > 0);
}

export function computeFreeJuiceDiscountCents(
  items: OrderItem[],
  juiceItemId: string,
  useCardPrice: boolean
): number {
  if (!hasFreeJuiceInCart(items, juiceItemId)) return 0;
  const pricing = getJuiceCatalogPricing(juiceItemId, "P");
  if (!pricing) return 0;
  return useCardPrice ? pricing.card_cents : pricing.cash_cents;
}

/** R$1 de desconto no frete a cada R$20 do subtotal (arredondado pra baixo por faixa de R$20 cheia). */
const SPEND_PER_DISCOUNT_UNIT_CENTS = 2000;
const DELIVERY_DISCOUNT_UNIT_CENTS = 100;

/** Quanto de subtotal (em centavos) é preciso pra render targetCents de desconto (arredondado pra cima, "pool" cresce só em degraus de R$20). */
function minSpendForDeliveryDiscount(targetCents: number): number {
  return Math.ceil(targetCents / DELIVERY_DISCOUNT_UNIT_CENTS) * SPEND_PER_DISCOUNT_UNIT_CENTS;
}

/**
 * Desconto no frete em dois degraus (sem valor intermediário): "pool" de R$1 a
 * cada R$20 gastos. Pool >= metade do frete -> desconto de exatamente 50% do
 * frete. Pool >= frete inteiro -> frete 100% grátis. Abaixo da metade, 0.
 */
export function computeSpendBasedFreeDeliveryCents(
  subtotalCents: number,
  deliveryFeeCents: number
): number {
  if (deliveryFeeCents <= 0 || subtotalCents <= 0) return 0;
  const pool = Math.floor(subtotalCents / SPEND_PER_DISCOUNT_UNIT_CENTS) * DELIVERY_DISCOUNT_UNIT_CENTS;
  if (pool >= deliveryFeeCents) return deliveryFeeCents;
  const halfFeeCents = Math.round(deliveryFeeCents / 2);
  if (pool >= halfFeeCents) return halfFeeCents;
  return 0;
}

export interface FreeDeliveryProgress {
  /** Falta pra atingir 50% de desconto no frete — ausente se já atingiu ou passou. */
  halfShortfallCents?: number;
  /** Falta pra atingir 100% (frete grátis) — ausente se já atingiu. */
  fullShortfallCents?: number;
  /** Progresso (0 a 1) do subtotal até o gasto que destrava o frete grátis — pra barra visual. */
  progressFraction: number;
}

/** Quanto falta de subtotal pros dois marcos do desconto de frete (50% e grátis) — usado só pra exibir "adicione mais R$X" e a barra de progresso. */
export function getFreeDeliveryProgress(
  subtotalCents: number,
  deliveryFeeCents: number
): FreeDeliveryProgress {
  if (deliveryFeeCents <= 0) return { progressFraction: 0 };

  const pool = Math.floor(Math.max(0, subtotalCents) / SPEND_PER_DISCOUNT_UNIT_CENTS) * DELIVERY_DISCOUNT_UNIT_CENTS;
  const halfFeeCents = Math.round(deliveryFeeCents / 2);
  const fullTargetCents = minSpendForDeliveryDiscount(deliveryFeeCents);
  const progress: FreeDeliveryProgress = {
    progressFraction: fullTargetCents > 0 ? Math.min(1, Math.max(0, subtotalCents) / fullTargetCents) : 0,
  };

  if (pool < halfFeeCents) {
    progress.halfShortfallCents = Math.max(0, minSpendForDeliveryDiscount(halfFeeCents) - subtotalCents);
  }
  if (pool < deliveryFeeCents) {
    progress.fullShortfallCents = Math.max(0, minSpendForDeliveryDiscount(deliveryFeeCents) - subtotalCents);
  }
  return progress;
}

export interface OrderPricing {
  subtotal_cents: number;
  pix_discount_cents: number;
  coupon_code?: string;
  coupon_percent?: number;
  coupon_discount_cents: number;
  delivery_fee_cents: number;
  points_discount_cents: number;
  total_cents: number;
  show_pix_discount: boolean;
  show_coupon_discount: boolean;
  show_points_discount: boolean;
  /** Só definidos com cupom tipo ENTREGA (spendBasedFreeDelivery) quando ainda falta gasto pro marco. */
  free_delivery_half_shortfall_cents?: number;
  free_delivery_shortfall_cents?: number;
  /** 0 a 1, só definido com cupom tipo ENTREGA — pra desenhar a barra de progresso. */
  free_delivery_progress_fraction?: number;
}

export function computeOrderPricing(
  items: OrderItem[],
  method?: PaymentMethod,
  couponCode?: string | null,
  deliveryFeeCents = 0,
  /** Cupom de parceiro (não está na lista fixa de lib/coupons.ts) — quando informado, ignora getCoupon(). */
  couponOverride?: CouponDefinition | null,
  /** Pontos de parceiro usados como desconto — sempre limitado ao total do pedido aqui dentro. */
  pointsDiscountCents = 0
): OrderPricing {
  const listTotal = items.reduce(
    (sum, item) => sum + getItemListPriceCents(item) * item.quantity,
    0
  );
  const cashTotal = items.reduce(
    (sum, item) => sum + getItemCashTotalCents(item) * item.quantity,
    0
  );

  const coupon = couponOverride ?? getCoupon(couponCode);
  const appliedCouponCode = coupon && couponCode ? normalizeCouponCode(couponCode) : undefined;

  if (isCardPayment(method)) {
    /** ENTREGA e cupons parecidos abatem a taxa de entrega, isso não conta pro cálculo de pontos, que é só sobre os itens. */
    const deliveryDiscount = coupon?.freeDelivery
      ? deliveryFeeCents
      : coupon?.spendBasedFreeDelivery
      ? computeSpendBasedFreeDeliveryCents(listTotal, deliveryFeeCents)
      : 0;
    const deliveryProgress = coupon?.spendBasedFreeDelivery
      ? getFreeDeliveryProgress(listTotal, deliveryFeeCents)
      : { progressFraction: 0 };
    const itemCouponDiscount = coupon
      ? coupon.progressiveDayDish
        ? computePratoDoDiaDiscountCents(items, method)
        : coupon.flatPerComboCents
        ? Math.min(computeFlatPerComboDiscountCents(items, coupon.flatPerComboCents), listTotal)
        : coupon.freeJuiceItemId
        ? Math.min(computeFreeJuiceDiscountCents(items, coupon.freeJuiceItemId, true), listTotal)
        : computeCouponDiscountCents(listTotal, coupon)
      : 0;
    const couponDiscount = itemCouponDiscount + deliveryDiscount;
    const beforePoints = Math.max(0, listTotal - itemCouponDiscount);
    const pointsDiscount = Math.max(0, Math.min(pointsDiscountCents, beforePoints));
    const total = Math.max(0, beforePoints - pointsDiscount) + deliveryFeeCents - deliveryDiscount;
    return {
      subtotal_cents: listTotal,
      pix_discount_cents: 0,
      coupon_code: appliedCouponCode,
      coupon_percent: coupon?.percent,
      coupon_discount_cents: couponDiscount,
      delivery_fee_cents: deliveryFeeCents,
      points_discount_cents: pointsDiscount,
      total_cents: total,
      show_pix_discount: false,
      show_coupon_discount: couponDiscount > 0,
      show_points_discount: pointsDiscount > 0,
      free_delivery_half_shortfall_cents: deliveryProgress.halfShortfallCents,
      free_delivery_shortfall_cents: deliveryProgress.fullShortfallCents,
      free_delivery_progress_fraction: coupon?.spendBasedFreeDelivery ? deliveryProgress.progressFraction : undefined,
    };
  }

  const pixDiscount = Math.max(0, listTotal - cashTotal);
  const deliveryDiscount = coupon?.freeDelivery
    ? deliveryFeeCents
    : coupon?.spendBasedFreeDelivery
    ? computeSpendBasedFreeDeliveryCents(cashTotal, deliveryFeeCents)
    : 0;
  const deliveryProgress = coupon?.spendBasedFreeDelivery
    ? getFreeDeliveryProgress(cashTotal, deliveryFeeCents)
    : { progressFraction: 0 };
  const itemCouponDiscount = coupon
    ? coupon.progressiveDayDish
      ? computePratoDoDiaDiscountCents(items, method)
      : coupon.flatPerComboCents
      ? Math.min(computeFlatPerComboDiscountCents(items, coupon.flatPerComboCents), cashTotal)
      : coupon.freeJuiceItemId
      ? Math.min(computeFreeJuiceDiscountCents(items, coupon.freeJuiceItemId, false), cashTotal)
      : computeCouponDiscountCents(cashTotal, coupon)
    : 0;
  const couponDiscount = itemCouponDiscount + deliveryDiscount;
  const beforePoints = Math.max(0, cashTotal - itemCouponDiscount);
  const pointsDiscount = Math.max(0, Math.min(pointsDiscountCents, beforePoints));
  const total = Math.max(0, beforePoints - pointsDiscount) + deliveryFeeCents - deliveryDiscount;

  return {
    subtotal_cents: listTotal,
    pix_discount_cents: pixDiscount,
    coupon_code: appliedCouponCode,
    coupon_percent: coupon?.percent,
    coupon_discount_cents: couponDiscount,
    delivery_fee_cents: deliveryFeeCents,
    points_discount_cents: pointsDiscount,
    total_cents: total,
    show_pix_discount: isCashDiscountPayment(method) && pixDiscount > 0,
    show_coupon_discount: couponDiscount > 0,
    show_points_discount: pointsDiscount > 0,
    free_delivery_half_shortfall_cents: deliveryProgress.halfShortfallCents,
    free_delivery_shortfall_cents: deliveryProgress.fullShortfallCents,
    free_delivery_progress_fraction: coupon?.spendBasedFreeDelivery ? deliveryProgress.progressFraction : undefined,
  };
}

function getMarmitaCatalogPriceCents(
  itemId: string,
  size: MarmitaSize | undefined
): number | undefined {
  if (!size) return undefined;
  for (const section of MENU_SECTIONS) {
    const found = section.items.find((item) => item.id === itemId && !item.comingSoon);
    if (found) return found.prices[size];
  }
  return undefined;
}

/**
 * Confere o preço-base (sem adicionais) de itens conhecidos do cardápio contra
 * o catálogo do servidor, para impedir que um cliente malicioso poste um
 * price_cents arbitrário direto na API. Combos ainda não são cobertos aqui
 * (dependem da composição de linhas, não só do total) — ver order-route.
 */
export function validateCatalogItemPrice(item: OrderItem): string | null {
  const kit = parseKitMenuId(item.menu_id ?? undefined);
  if (kit) {
    const product = KIT_PRODUCTS.find((p) => p.id === kit.kitId);
    const tier = product?.tiers.find((t) => t.meals === kit.meals);
    const catalogPrice = tier?.prices[kit.size]?.cash_total_cents;
    if (catalogPrice === undefined) return `Kit inválido: ${item.menu_id}`;
    if (item.price_cents !== catalogPrice) {
      return "Preço de um dos kits não confere com o cardápio.";
    }
    return null;
  }

  if (item.section_id === "kit" || item.menu_id?.startsWith("kit-")) {
    return `Kit inválido: ${item.menu_id}`;
  }

  if (item.section_id === "suco" && item.item_id) {
    const juicePricing = getJuiceCatalogPricing(item.item_id, item.size as JuiceSize | undefined);
    if (!juicePricing) return `Suco inválido: ${item.item_id}`;
    if (item.price_cents !== juicePricing.cash_cents) {
      return "Preço de um dos sucos não confere com o cardápio.";
    }
    return null;
  }

  if (item.section_id === "bebida") {
    const bebida = getBebidaById(item.item_id);
    if (!bebida) return `Bebida inválida: ${item.item_id}`;
    if (item.price_cents !== bebida.price_cents) {
      return "Preço de uma das bebidas não confere com o cardápio.";
    }
    return null;
  }

  if (isSingleMarmitaItem(item) && item.item_id) {
    const catalogPrice = getMarmitaCatalogPriceCents(
      item.item_id,
      item.size === "UN" ? undefined : item.size
    );
    if (catalogPrice === undefined) return `Item inválido: ${item.item_id}`;
    if (item.price_cents !== catalogPrice) {
      return "Preço de um dos itens não confere com o cardápio.";
    }
    return null;
  }

  return null;
}

/**
 * Preço base atual do catálogo para o item (pix/dinheiro). `undefined` = item sem
 * preço de catálogo (ex.: "monte seu combo"); `null` = item que não existe mais.
 * Usado pra atualizar sacolas salvas no navegador depois de mudança de preços.
 */
export function getCatalogBasePriceCents(item: OrderItem): number | null | undefined {
  const kit = parseKitMenuId(item.menu_id ?? undefined);
  if (kit) {
    const product = KIT_PRODUCTS.find((p) => p.id === kit.kitId);
    const tier = product?.tiers.find((t) => t.meals === kit.meals);
    return tier?.prices[kit.size]?.cash_total_cents ?? null;
  }
  if (item.section_id === "kit" || item.menu_id?.startsWith("kit-")) return null;
  if (item.section_id === "suco" && item.item_id) {
    return getJuiceCatalogPricing(item.item_id, item.size as JuiceSize | undefined)?.cash_cents ?? null;
  }
  if (item.section_id === "bebida") {
    return getBebidaById(item.item_id)?.price_cents ?? null;
  }
  if (isSingleMarmitaItem(item) && item.item_id) {
    return (
      getMarmitaCatalogPriceCents(item.item_id, item.size === "UN" ? undefined : item.size) ?? null
    );
  }
  return undefined;
}

export function getChargedItems(items: OrderItem[], method?: PaymentMethod): OrderItem[] {
  return items.map((item) => ({
    ...item,
    price_cents: getItemChargeCents(item, method),
  }));
}

/** Desfaz preço já cobrado no item para recalcular outro método de pagamento. */
export function restoreBaseOrderItems(
  items: OrderItem[],
  fromMethod?: PaymentMethod
): OrderItem[] {
  const from = normalizePaymentMethod(fromMethod);
  if (!isCardPayment(from) && !isCashDiscountPayment(from)) return items;
  return items.map((item) => restoreBaseOrderItem(item, from));
}

function restoreBaseOrderItem(item: OrderItem, from: PaymentMethod): OrderItem {
  const addons = getItemAddonsCents(item);
  const charged = item.price_cents;

  if (isCashDiscountPayment(from)) {
    return { ...item, price_cents: Math.max(0, charged - addons) };
  }

  if (item.section_id === "combo" || item.item_id === "combo-build") {
    const listWithoutAddons = charged - addons;
    let cashBase = listWithoutAddons;
    while (cashBase > 0 && getComboCardTotalCents(cashBase) > listWithoutAddons) cashBase--;
    while (getComboCardTotalCents(cashBase + 1) <= listWithoutAddons) cashBase++;
    return { ...item, price_cents: cashBase };
  }

  const kit = parseKitMenuId(item.menu_id ?? undefined);
  if (kit) {
    const product = KIT_PRODUCTS.find((p) => p.id === kit.kitId);
    const tier = product?.tiers.find((t) => t.meals === kit.meals);
    const cashBase = tier?.prices[kit.size]?.cash_total_cents ?? Math.max(0, charged - addons);
    return { ...item, price_cents: cashBase };
  }

  if (item.section_id === "suco") {
    const juicePricing = getJuiceCatalogPricing(item.item_id, item.size as JuiceSize | undefined);
    const cashBase = juicePricing?.cash_cents ?? Math.max(0, charged - addons);
    return { ...item, price_cents: cashBase };
  }

  if (item.section_id === "bebida") {
    const bebida = getBebidaById(item.item_id);
    return { ...item, price_cents: bebida?.price_cents ?? Math.max(0, charged - addons) };
  }

  if (isSingleMarmitaItem(item)) {
    return { ...item, price_cents: Math.max(0, charged - addons - MARMITA_CARD_SURCHARGE_CENTS) };
  }

  return { ...item, price_cents: Math.max(0, charged - addons - MARMITA_CARD_SURCHARGE_CENTS) };
}

export interface OrderItemPricingBreakdown {
  paidCents: number;
  listCents: number;
  discountCents: number;
}

/**
 * Preço pago x preço de lista por item de um pedido JÁ SALVO. Os itens
 * armazenados vêm com price_cents já cobrado (base + adicionais somados,
 * conforme o método de pagamento do pedido) — addons_cents ali é só
 * metadado pro texto de adicionais, somá-lo de novo contaria em dobro.
 * Reconstrói o preço base via restoreBaseOrderItems pra achar o preço de
 * lista real, e distribui o cupom proporcionalmente ao peso de cada item
 * no total cobrado (mesmo método usado no resumo do checkout).
 */
export function getOrderItemPricingBreakdown(
  items: OrderItem[],
  paymentMethod: PaymentMethod | undefined,
  couponDiscountCents = 0
): OrderItemPricingBreakdown[] {
  const baseItems = restoreBaseOrderItems(items, paymentMethod);
  const paidBeforeCoupon = items.map((item) => item.price_cents * item.quantity);
  const chargeTotal = paidBeforeCoupon.reduce((sum, cents) => sum + cents, 0);

  return items.map((item, i) => {
    const listCents = getItemListPriceCents(baseItems[i]) * item.quantity;
    const couponCut =
      couponDiscountCents > 0 && chargeTotal > 0
        ? Math.round((paidBeforeCoupon[i] * couponDiscountCents) / chargeTotal)
        : 0;
    const paidCents = Math.max(0, paidBeforeCoupon[i] - couponCut);
    return {
      paidCents,
      listCents,
      discountCents: Math.max(0, listCents - paidCents),
    };
  });
}
