"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { FiArrowLeft, FiHome, FiShoppingBag } from "react-icons/fi";
import { formatPrice } from "@/lib/api";
import { formatPhoneBR, phoneValidationMessage } from "@/lib/br-fields";
import { useCart } from "@/lib/cart-context";
import { useCheckout } from "@/lib/checkout-context";
import { useProfile } from "@/lib/profile-context";
import { PickupScheduler } from "@/components/PickupScheduler";
import { DeliveryScheduler } from "@/components/DeliveryScheduler";
import { type DeliveryAddressValue } from "@/components/DeliveryAddressForm";
import { DeliveryAddressPicker } from "@/components/DeliveryAddressPicker";
import { whatsappContactUrl } from "@/lib/legal";
import { formatItemAddonsLabel } from "@/lib/item-addons-label";
import {
  formatPickupShort,
  formatPickupSummary,
  type PickupSelection,
} from "@/lib/pickup-schedule";
import {
  formatDeliveryShort,
  formatDeliverySummary,
  isDeliveryDateEligible,
  type DeliverySelection,
} from "@/lib/delivery-schedule";
import {
  composeDeliveryAddressPreview,
  getDeliveryBairroOption,
  getDeliveryFeeCents,
  getDeliveryScheduleGroup,
  isBairroDeliverable,
} from "@/lib/delivery-fees";
import { getItemCashTotalCents } from "@/lib/order-pricing";
import { resolvePickupAddress } from "@/lib/store-info";
import { getRequiredLeadDays } from "@/lib/order-lead-time";
import type { FulfillmentType } from "@/lib/types";
import { track } from "@/lib/analytics";

const EMPTY_DELIVERY_ADDRESS: DeliveryAddressValue = {
  municipio: "",
  bairroId: "",
  street: "",
  number: "",
  complement: "",
  reference: "",
};

export function OrderForm() {
  const router = useRouter();
  const cart = useCart();
  const { profile, updateProfile } = useProfile();
  const { setDraft } = useCheckout();

  const items = cart.items;
  const [error, setError] = useState("");
  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [fulfillmentType, setFulfillmentType] = useState<FulfillmentType>("pickup");
  const [pickupUnified, setPickupUnified] = useState<PickupSelection | null>(null);
  const [deliverySelection, setDeliverySelection] = useState<DeliverySelection | null>(null);
  const [deliveryAddress, setDeliveryAddress] = useState<DeliveryAddressValue>(EMPTY_DELIVERY_ADDRESS);

  const [form, setForm] = useState({
    customer_name: profile.name,
    customer_phone: profile.phone,
    customer_email: profile.email,
    notes: "",
  });

  const requiredLeadDays = useMemo(() => getRequiredLeadDays(items), [items]);
  // "Hoje" não é self-service (sem estoque pra confirmar): pronta entrega só pelo WhatsApp.
  const allowTodayPickup = false;
  const allowTodayDelivery = false;

  useEffect(() => {
    setForm((f) => ({
      ...f,
      customer_name: profile.name || f.customer_name,
      customer_phone: profile.phone || f.customer_phone,
      customer_email: profile.email || f.customer_email,
    }));
  }, [profile]);

  // Cada bairro pode ter dias de entrega diferentes (Piçarras/Penha, Barra Velha,
  // Navegantes), se o cliente troca de bairro depois de já ter escolhido uma
  // data, essa data pode não valer mais nesse novo grupo, então reseta.
  const deliveryGroupRef = useRef<string | null>(null);
  useEffect(() => {
    const option = getDeliveryBairroOption(deliveryAddress.bairroId);
    const group = option ? getDeliveryScheduleGroup(option) : null;
    if (deliveryGroupRef.current !== null && deliveryGroupRef.current !== group) {
      setDeliverySelection(null);
    }
    deliveryGroupRef.current = group;
  }, [deliveryAddress.bairroId]);

  const total = items.reduce((sum, i) => sum + getItemCashTotalCents(i) * i.quantity, 0);

  function buildPickupDisplay(): string {
    if (fulfillmentType === "delivery") {
      return deliverySelection ? formatDeliveryShort(deliverySelection) : "";
    }

    return pickupUnified ? formatPickupShort(pickupUnified) : "";
  }

  function buildInternalNotes(): string | undefined {
    const parts: string[] = [];

    if (fulfillmentType === "delivery") {
      if (deliverySelection) parts.push(formatDeliverySummary(deliveryAddress.bairroId, deliverySelection));
      if (form.notes) parts.push(form.notes);
      parts.push("Entrega");
      return parts.filter(Boolean).join(" · ") || undefined;
    }

    if (pickupUnified) parts.push(formatPickupSummary(pickupUnified));
    if (form.notes) parts.push(form.notes);
    parts.push("Retirada na loja");

    return parts.filter(Boolean).join(" · ") || undefined;
  }

  function getPrimaryDeliveryDate(): string {
    if (fulfillmentType === "delivery") {
      return deliverySelection?.date ?? "";
    }
    return pickupUnified?.date ?? "";
  }

  function validatePickup(): string | null {
    if (fulfillmentType === "delivery") {
      if (!deliveryAddress.bairroId || !isBairroDeliverable(deliveryAddress.bairroId)) {
        return "Selecione um bairro dentro da área de entrega.";
      }
      if (
        !deliverySelection?.date ||
        !isDeliveryDateEligible(
          deliveryAddress.bairroId,
          deliverySelection.date,
          new Date(),
          allowTodayDelivery,
          requiredLeadDays
        )
      ) {
        return "Selecione uma data válida para entrega.";
      }
      if (!deliveryAddress.street.trim() || !deliveryAddress.number.trim()) {
        return "Informe o endereço de entrega (rua e número).";
      }
      return null;
    }

    if (!pickupUnified?.date || !pickupUnified.slot) {
      return "Selecione a data e o horário de retirada.";
    }
    return null;
  }

  function goToStep(next: 1 | 2 | 3) {
    setError("");
    setStep(next);
    if (typeof window !== "undefined") window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (items.length === 0) {
      setError("Adicione pelo menos um item ao pedido.");
      return;
    }

    if (step === 1) {
      goToStep(2);
      return;
    }

    const pickupError = validatePickup();
    if (pickupError) {
      setError(pickupError);
      if (step === 3) setStep(2);
      return;
    }

    if (step === 2) {
      goToStep(3);
      return;
    }

    const phoneErr = phoneValidationMessage(form.customer_phone);
    if (phoneErr) {
      setError(phoneErr);
      return;
    }

    const phone = formatPhoneBR(form.customer_phone);
    const name = form.customer_name.trim();
    const email = form.customer_email?.trim() || undefined;
    const isDelivery = fulfillmentType === "delivery";

    // Salva nome/telefone/e-mail no perfil (local e no servidor, via
    // updateProfile) assim que a pessoa segue pro pagamento, pra já vir
    // preenchido no próximo pedido. Só sobrescreve o e-mail se foi digitado
    // algo, pra não apagar um e-mail já salvo por causa de um campo vazio.
    updateProfile({ name, phone, ...(email ? { email } : {}) });

    setDraft({
      items: [...items],
      customer_name: name,
      customer_phone: phone,
      customer_email: email,
      customer_cpf: profile.cpf || undefined,
      delivery_address: isDelivery
        ? composeDeliveryAddressPreview(
            deliveryAddress.bairroId,
            deliveryAddress.street.trim(),
            deliveryAddress.number.trim(),
            deliveryAddress.complement,
            deliveryAddress.reference
          )
        : resolvePickupAddress(),
      delivery_date: getPrimaryDeliveryDate(),
      pickup_display: buildPickupDisplay(),
      user_notes: form.notes.trim() || undefined,
      internal_notes: buildInternalNotes(),
      pickup_unified: pickupUnified,
      fulfillment_type: fulfillmentType,
      delivery_selection: isDelivery ? deliverySelection : null,
      delivery_street: isDelivery ? deliveryAddress.street.trim() : undefined,
      delivery_number: isDelivery ? deliveryAddress.number.trim() : undefined,
      delivery_complement: isDelivery ? deliveryAddress.complement.trim() || undefined : undefined,
      delivery_reference: isDelivery ? deliveryAddress.reference.trim() || undefined : undefined,
      delivery_bairro_id: isDelivery ? deliveryAddress.bairroId : undefined,
      delivery_fee_cents: isDelivery ? getDeliveryFeeCents(deliveryAddress.bairroId) ?? 0 : 0,
    });

    track("checkout_schedule_completed", {
      fulfillment_type: fulfillmentType,
      delivery_date: getPrimaryDeliveryDate(),
      bairro_id: isDelivery ? deliveryAddress.bairroId : undefined,
      has_notes: !!form.notes.trim(),
      item_count: items.length,
    });
    router.push("/checkout/pagamento");
  }

  const whatsappLead = whatsappContactUrl("Olá! Preciso de um pedido com menos de 2 dias de antecedência.");
  const leadNotice =
    requiredLeadDays > 0
      ? "Combos grandes precisam de no mínimo 3 dias de antecedência."
      : "Pedidos devem ser feitos com no mínimo 2 dias de antecedência.";

  const fulfillmentOptions: {
    type: FulfillmentType;
    title: string;
    description: string;
    icon: React.ReactNode;
  }[] = [
    {
      type: "pickup",
      title: "Retirar na loja",
      description: "Retirada de segunda a sexta",
      icon: <FiShoppingBag className="h-6 w-6" />,
    },
    {
      type: "delivery",
      title: "Receber em casa",
      description: "Piçarras, Penha, Barra Velha e Navegantes",
      icon: <FiHome className="h-6 w-6" />,
    },
  ];

  return (
    <form onSubmit={handleSubmit} className="space-y-6">
      <div className="space-y-2" aria-label={`Passo ${step} de 3`}>
        <div className="flex gap-1.5">
          {[1, 2, 3].map((n) => (
            <span
              key={n}
              className={`h-1.5 flex-1 rounded-full transition ${
                n <= step ? "bg-nutrir-burgundy dark:bg-nutrir-nude" : "bg-nutrir-nude-dark/50"
              }`}
            />
          ))}
        </div>
        <p className="text-center text-xs font-semibold uppercase tracking-[0.18em] text-nutrir-ink/55">
          Passo {step} de 3
        </p>
      </div>

      {step === 1 && (
        <div className="card space-y-5">
          <h2 className="text-center font-display text-2xl font-bold text-nutrir-ink">
            Como você quer receber o pedido?
          </h2>
          <div className="grid gap-3 sm:grid-cols-2">
            {fulfillmentOptions.map((option) => {
              const selected = fulfillmentType === option.type;
              return (
                <button
                  key={option.type}
                  type="button"
                  onClick={() => {
                    track("fulfillment_selected", { fulfillment_type: option.type });
                    setFulfillmentType(option.type);
                  }}
                  aria-pressed={selected}
                  className={`flex flex-col items-center gap-2 rounded-2xl border-2 px-4 py-6 text-center transition ${
                    selected
                      ? "border-nutrir-emerald bg-nutrir-emerald/10 text-nutrir-ink"
                      : "border-nutrir-burgundy/30 bg-nutrir-canvas text-nutrir-ink hover:border-nutrir-burgundy"
                  }`}
                >
                  <span className="text-nutrir-burgundy dark:text-nutrir-nude">{option.icon}</span>
                  <span className="text-base font-bold">{option.title}</span>
                  <span className="text-xs text-nutrir-ink/65">{option.description}</span>
                </button>
              );
            })}
          </div>
        </div>
      )}

      {step === 2 && (
        <div className="card space-y-6">
          <div>
            <h2 className="font-display text-xl font-bold uppercase tracking-wide text-nutrir-ink">
              {fulfillmentType === "delivery" ? "Agende sua entrega" : "Agende sua retirada"}
            </h2>
            <div className="mt-2 space-y-1 text-xs leading-relaxed text-nutrir-ink/60">
              {fulfillmentType === "delivery" ? (
                <p>Os dias e horários de entrega dependem da cidade e bairro.</p>
              ) : (
                <p>Retirada de segunda a sexta.</p>
              )}
              <p>
                {leadNotice} Precisa antes?{" "}
                <a
                  href={whatsappLead}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="font-semibold text-nutrir-burgundy underline underline-offset-2 dark:text-nutrir-nude"
                >
                  Nos chame no WhatsApp
                </a>
                .
              </p>
            </div>
          </div>

          {fulfillmentType === "delivery" ? (
            <>
              <DeliveryAddressPicker
                value={deliveryAddress}
                onChange={(patch) => setDeliveryAddress((prev) => ({ ...prev, ...patch }))}
              />

              <DeliveryScheduler
                bairroId={deliveryAddress.bairroId}
                value={deliverySelection}
                onChange={setDeliverySelection}
                allowToday={allowTodayDelivery}
                extraDays={requiredLeadDays}
              />
            </>
          ) : (
            <PickupScheduler
              value={pickupUnified}
              onChange={setPickupUnified}
              allowToday={allowTodayPickup}
              extraDays={requiredLeadDays}
            />
          )}
        </div>
      )}

      {step === 3 && (
        <>
          {items.length > 0 && (
            <div className="card">
              <h3 className="font-semibold text-nutrir-ink">Itens do pedido</h3>
              <ul className="mt-3 space-y-2">
                {items.map((item, i) => (
                  <li key={`${item.name}-${i}`} className="flex items-center justify-between text-sm">
                    <span className="mr-2 flex-1">
                      {item.name}
                      <span className="mt-0.5 block text-xs text-nutrir-ink/55">
                        {formatItemAddonsLabel(item)}
                      </span>
                    </span>
                    <div className="flex items-center gap-2">
                      <button type="button" onClick={() => cart.updateQty(i, -1)} className="btn-secondary px-2 py-1">
                        −
                      </button>
                      <span>{item.quantity}</span>
                      <button type="button" onClick={() => cart.updateQty(i, 1)} className="btn-secondary px-2 py-1">
                        +
                      </button>
                      <span className="ml-2 font-medium">
                        {formatPrice(getItemCashTotalCents(item) * item.quantity)}
                      </span>
                    </div>
                  </li>
                ))}
              </ul>
              <p className="mt-4 border-t pt-3 text-right font-bold">Total: {formatPrice(total)}</p>
            </div>
          )}

          <div className="card space-y-4">
            <div>
              <h2 className="font-display text-xl font-bold uppercase tracking-wide text-nutrir-ink">
                Seus dados
              </h2>
              <p className="mt-2 text-xs leading-relaxed text-nutrir-ink/60">
                Complete seus dados para facilitar sua identificação e concorrer a prêmios futuros.
              </p>
            </div>
            <div className="grid gap-4 md:grid-cols-2">
              <div>
                <label className="mb-1 block text-sm font-medium text-nutrir-ink">Nome</label>
                <input
                  required
                  className="input-field"
                  value={form.customer_name}
                  onChange={(e) => setForm({ ...form, customer_name: e.target.value })}
                />
              </div>
              <div>
                <label className="mb-1 block text-sm font-medium">Telefone / WhatsApp</label>
                <input
                  required
                  type="tel"
                  inputMode="tel"
                  autoComplete="tel"
                  maxLength={15}
                  className="input-field"
                  value={form.customer_phone}
                  onChange={(e) => setForm({ ...form, customer_phone: formatPhoneBR(e.target.value) })}
                  placeholder="(47) 99999-9999"
                />
              </div>
              <div className="md:col-span-2">
                <label className="mb-1 block text-sm font-medium">E-mail (opcional)</label>
                <input
                  type="email"
                  className="input-field"
                  value={form.customer_email}
                  onChange={(e) => setForm({ ...form, customer_email: e.target.value })}
                />
              </div>
              <div className="md:col-span-2">
                <label className="mb-1 block text-sm font-medium">Observações</label>
                <textarea
                  className="input-field min-h-[80px]"
                  value={form.notes}
                  onChange={(e) => setForm({ ...form, notes: e.target.value })}
                  placeholder="Alergias, preferências, etc."
                />
              </div>
            </div>
          </div>
        </>
      )}

      {error && <p className="text-sm text-red-600">{error}</p>}

      <div className="flex flex-col-reverse gap-3 sm:flex-row sm:items-center sm:justify-between">
        {step > 1 ? (
          <button
            type="button"
            onClick={() => goToStep((step - 1) as 1 | 2)}
            className="inline-flex items-center justify-center gap-2 text-sm font-semibold text-nutrir-burgundy hover:underline dark:text-nutrir-nude"
          >
            <FiArrowLeft className="h-4 w-4" />
            Voltar
          </button>
        ) : (
          <span />
        )}
        <button type="submit" className="btn-primary w-full sm:w-auto">
          Continuar
        </button>
      </div>
    </form>
  );
}
