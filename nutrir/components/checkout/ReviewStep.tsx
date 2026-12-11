"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { CouponField } from "@/components/checkout/CouponField";
import { PointsRedemptionField } from "@/components/checkout/PointsRedemptionField";
import { CheckoutShell, useCheckoutGuard } from "@/components/checkout/CheckoutShell";
import { OrderSummarySidebar } from "@/components/checkout/OrderSummarySidebar";
import { usePartnerStatus } from "@/lib/use-partner-status";
import { nutrirApi, PAYMENT_METHOD_SHORT_LABELS } from "@/lib/api";
import type { CheckoutDraft } from "@/lib/checkout-draft";
import { useCheckout } from "@/lib/checkout-context";
import {
  computeOrderPricing,
  buildGiftJuiceItem,
  getChargedItems,
  stripGiftItems,
} from "@/lib/order-pricing";
import {
  isLocalPayment,
  isOnlineCardPayment,
  isOnlinePixPayment,
  normalizePaymentMethod,
} from "@/lib/payment-utils";
import { formatPickupDisplayLines } from "@/lib/pickup-schedule";
import { formatDeliverySummary } from "@/lib/delivery-schedule";
import { composeDeliveryAddressPreview } from "@/lib/delivery-fees";
import { NUTRIR_STORE_ADDRESS, resolvePickupAddress } from "@/lib/store-info";
import { useCart } from "@/lib/cart-context";
import { useProfile } from "@/lib/profile-context";
import type { CreateOrderPayload, Order, PaymentMethod } from "@/lib/types";
import { track } from "@/lib/analytics";

function canReusePendingOrder(
  existing: Order,
  draft: CheckoutDraft,
  method: PaymentMethod
): boolean {
  if (existing.payment_status !== "pending") return false;
  if (normalizePaymentMethod(existing.payment_method) !== method) return false;

  const pricing = computeOrderPricing(
    draft.items,
    method,
    draft.coupon_code,
    draft.delivery_fee_cents ?? 0,
    draft.coupon_code
      ? {
          percent: draft.coupon_percent ?? 0,
          label: draft.coupon_label,
          freeDelivery: draft.coupon_free_delivery,
          spendBasedFreeDelivery: draft.coupon_spend_based_free_delivery,
          progressiveDayDish: draft.coupon_progressive_day_dish,
          flatPerComboCents: draft.coupon_flat_per_combo_cents,
        }
      : null,
    draft.points_redeemed_cents ?? 0
  );
  if (existing.total_cents !== pricing.total_cents) return false;
  if ((existing.coupon_code ?? "") !== (draft.coupon_code ?? "")) return false;
  if ((existing.points_redeemed_cents ?? 0) !== (draft.points_redeemed_cents ?? 0)) return false;

  const charged = getChargedItems(draft.items, method);
  if (existing.items.length !== charged.length) return false;

  return existing.items.every(
    (item, i) =>
      item.name === charged[i].name &&
      item.quantity === charged[i].quantity &&
      item.price_cents === charged[i].price_cents
  );
}

/** Troca o brinde do cupom nos itens do rascunho: tira o antigo e põe o novo (se o cupom der um). */
function withGiftItem(items: CheckoutDraft["items"], juiceItemId?: string): CheckoutDraft["items"] {
  const base = stripGiftItems(items);
  const gift = juiceItemId ? buildGiftJuiceItem(juiceItemId) : null;
  return gift ? [...base, gift] : base;
}

export function ReviewStep() {
  const router = useRouter();
  const cart = useCart();
  const { profile, session } = useProfile();
  const { patchDraft, resetCheckout } = useCheckout();
  const { draft, ready } = useCheckoutGuard();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const { isPartner, pointsBalanceCents = 0 } = usePartnerStatus(session);

  if (!ready || !draft) return null;

  const d = draft;
  const method = normalizePaymentMethod(d.payment_method);
  const isDelivery = d.fulfillment_type === "delivery";
  const couponOverride = d.coupon_code
    ? {
        percent: d.coupon_percent ?? 0,
        label: d.coupon_label,
        freeDelivery: d.coupon_free_delivery,
        spendBasedFreeDelivery: d.coupon_spend_based_free_delivery,
        progressiveDayDish: d.coupon_progressive_day_dish,
        flatPerComboCents: d.coupon_flat_per_combo_cents,
        freeJuiceItemId: d.coupon_free_juice_item_id,
      }
    : null;
  const pointsRedeemed = d.points_redeemed_cents ?? 0;
  const totalBeforePoints = computeOrderPricing(
    d.items,
    method,
    d.coupon_code,
    d.delivery_fee_cents ?? 0,
    couponOverride
  ).total_cents;
  const pickupLines = formatPickupDisplayLines(d.pickup_display);

  function buildPayload(): CreateOrderPayload {
    const accountEmail = (session?.user.email ?? profile.email).trim().toLowerCase();
    return {
      customer_name: d.customer_name,
      customer_phone: d.customer_phone,
      customer_email: d.customer_email?.trim().toLowerCase() || accountEmail || undefined,
      customer_cpf: d.customer_cpf,
      delivery_address: isDelivery
        ? composeDeliveryAddressPreview(
            d.delivery_bairro_id ?? "",
            d.delivery_street ?? "",
            d.delivery_number ?? "",
            d.delivery_complement,
            d.delivery_reference
          )
        : resolvePickupAddress(),
      delivery_date: d.delivery_date,
      pickup_display: d.pickup_display,
      payment_method: method,
      user_notes: d.user_notes,
      notes: d.internal_notes,
      coupon_code: d.coupon_code,
      items: d.items,
      fulfillment_type: d.fulfillment_type,
      delivery_street: isDelivery ? d.delivery_street : undefined,
      delivery_number: isDelivery ? d.delivery_number : undefined,
      delivery_complement: isDelivery ? d.delivery_complement : undefined,
      delivery_reference: isDelivery ? d.delivery_reference : undefined,
      delivery_bairro_id: isDelivery ? d.delivery_bairro_id : undefined,
      points_redeemed_cents: pointsRedeemed > 0 ? pointsRedeemed : undefined,
    };
  }

  function finalizeLabel(): string {
    if (isLocalPayment(method)) return "Confirmar pedido";
    return "Ir para pagamento";
  }

  function redirectToCardCheckout(url: string, orderId: string) {
    patchDraft({ order_id: orderId });
    window.location.href = url;
  }

  function goToPixPage(orderId: string) {
    cart.clearCart();
    window.location.href = `/checkout/pix?order=${encodeURIComponent(orderId)}`;
  }

  async function handleFinalize() {
    setLoading(true);
    setError("");

    try {
      if ((isOnlineCardPayment(method) || isOnlinePixPayment(method)) && d.order_id) {
        try {
          const { order: existing } = await nutrirApi.getOrder(d.order_id);
          if (existing.payment_status === "confirmed") {
            cart.clearCart();
            resetCheckout();
            router.push(`/checkout/obrigado?order=${existing.id}`);
            return;
          }
          if (canReusePendingOrder(existing, d, method)) {
            if (isOnlinePixPayment(method)) {
              goToPixPage(existing.id);
              return;
            }
            const { checkout_url: url } = await nutrirApi.createCheckoutLink(existing.id, method);
            if (url) {
              redirectToCardCheckout(url, existing.id);
              return;
            }
          }
        } catch {
          patchDraft({ order_id: undefined });
        }
      }

      const payload = buildPayload();
      // Sempre manda o token quando logado (não só pra resgate de pontos) — o
      // servidor usa o e-mail autenticado pra checar restrição de "1ª compra"
      // e "uma vez por conta" sem depender de campo livre do formulário.
      const { order, checkout_url } = await nutrirApi.createOrder(payload, session?.access_token);
      track("order_created", {
        order_id: order.id,
        total_cents: order.total_cents,
        payment_method: method,
        fulfillment_type: order.fulfillment_type,
        item_count: order.items.length,
        coupon_code: order.coupon_code,
        coupon_discount_cents: order.coupon_discount_cents,
        delivery_fee_cents: order.delivery_fee_cents,
      });

      if (isLocalPayment(method)) {
        cart.clearCart();
        window.location.href = `/checkout/obrigado?order=${encodeURIComponent(order.id)}`;
        return;
      }

      if (isOnlinePixPayment(method)) {
        goToPixPage(order.id);
        return;
      }

      if (!checkout_url) {
        setError("Não foi possível abrir o pagamento. Tente novamente.");
        return;
      }

      redirectToCardCheckout(checkout_url, order.id);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Erro ao finalizar pedido.";
      track("order_failed", { payment_method: method, message });
      setError(message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <CheckoutShell title="Detalhes do seu pedido" backHref="/checkout/pagamento" layout="wide">
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(240px,300px)] lg:gap-8">
        <div className="min-w-0 space-y-4">
          <div className="card divide-y divide-nutrir-nude-dark/40 p-0">
            <section className="space-y-2 p-5">
              <div className="flex items-center justify-between gap-3">
                <p className="text-xs font-bold uppercase text-nutrir-ink/60">
                  {isDelivery ? "Entrega" : "Retirada"}
                </p>
                <Link href="/agendar" className="shrink-0 text-xs font-bold uppercase text-nutrir-burgundy">
                  Trocar
                </Link>
              </div>
              {isDelivery ? (
                <>
                  <p className="font-semibold text-nutrir-ink">
                    {d.delivery_selection
                      ? formatDeliverySummary(d.delivery_bairro_id, d.delivery_selection)
                      : d.pickup_display}
                  </p>
                  <p className="text-sm leading-relaxed text-nutrir-ink/70">
                    {composeDeliveryAddressPreview(
                      d.delivery_bairro_id ?? "",
                      d.delivery_street ?? "",
                      d.delivery_number ?? "",
                      d.delivery_complement,
                      d.delivery_reference
                    )}
                  </p>
                </>
              ) : (
                <>
                  <div className="space-y-2 font-semibold text-nutrir-ink">
                    {pickupLines.map((line, i) => (
                      <div key={i}>
                        {line.label && <p>{line.label}</p>}
                        {line.value && (
                          <p className={line.label ? "font-normal" : ""}>{line.value}</p>
                        )}
                      </div>
                    ))}
                  </div>
                  <p className="text-sm leading-relaxed text-nutrir-ink/70">
                    {NUTRIR_STORE_ADDRESS}
                  </p>
                </>
              )}
            </section>

            <section className="space-y-2 p-5">
              <div className="flex items-center justify-between gap-3">
                <p className="text-xs font-bold uppercase text-nutrir-ink/60">Pagamento</p>
                <Link href="/checkout/pagamento" className="shrink-0 text-xs font-bold uppercase text-nutrir-burgundy">
                  Trocar
                </Link>
              </div>
              <p className="font-semibold text-nutrir-ink">
                {PAYMENT_METHOD_SHORT_LABELS[method]}
              </p>
            </section>

            <section className="p-5">
              <CouponField
                cpf={d.customer_cpf}
                token={session?.access_token}
                applied={
                  d.coupon_code
                    ? {
                        code: d.coupon_code,
                        percent: d.coupon_percent ?? 0,
                        label: d.coupon_label,
                        freeDelivery: d.coupon_free_delivery,
                        spendBasedFreeDelivery: d.coupon_spend_based_free_delivery,
                        progressiveDayDish: d.coupon_progressive_day_dish,
                        flatPerComboCents: d.coupon_flat_per_combo_cents,
                        freeJuiceItemId: d.coupon_free_juice_item_id,
                      }
                    : null
                }
                onApply={(coupon) =>
                  patchDraft({
                    coupon_code: coupon.code,
                    coupon_percent: coupon.percent,
                    coupon_label: coupon.label,
                    coupon_free_delivery: coupon.freeDelivery,
                    coupon_spend_based_free_delivery: coupon.spendBasedFreeDelivery,
                    coupon_progressive_day_dish: coupon.progressiveDayDish,
                    coupon_flat_per_combo_cents: coupon.flatPerComboCents,
                    coupon_free_juice_item_id: coupon.freeJuiceItemId,
                    items: withGiftItem(d.items, coupon.freeJuiceItemId),
                    order_id: undefined,
                  })
                }
                onRemove={() =>
                  patchDraft({
                    coupon_code: undefined,
                    coupon_percent: undefined,
                    coupon_label: undefined,
                    coupon_free_delivery: undefined,
                    coupon_spend_based_free_delivery: undefined,
                    coupon_progressive_day_dish: undefined,
                    coupon_flat_per_combo_cents: undefined,
                    coupon_free_juice_item_id: undefined,
                    items: stripGiftItems(d.items),
                    order_id: undefined,
                  })
                }
              />
            </section>

            {isPartner && pointsBalanceCents > 0 && (
              <section className="p-5">
                <PointsRedemptionField
                  balanceCents={pointsBalanceCents}
                  maxCents={totalBeforePoints}
                  valueCents={pointsRedeemed}
                  onChange={(cents) => patchDraft({ points_redeemed_cents: cents, order_id: undefined })}
                />
              </section>
            )}
          </div>
        </div>

        <OrderSummarySidebar draft={{ ...d, payment_method: method }} />
      </div>

      {error && <p className="mt-4 text-sm text-red-600">{error}</p>}

      <button
        type="button"
        disabled={loading}
        onClick={handleFinalize}
        className="btn-primary mt-6 w-full py-4 text-sm font-bold uppercase tracking-wide"
      >
        {loading ? "Processando…" : finalizeLabel()}
      </button>
    </CheckoutShell>
  );
}
