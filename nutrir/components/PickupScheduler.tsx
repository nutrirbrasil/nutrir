"use client";

import { useMemo, useState } from "react";
import {
  formatPickupDayLabel,
  getAvailableSlotsForDay,
  getNextAvailablePickupDates,
  parseISODate,
  toISODate,
  PICKUP_SLOTS,
  type PickupSelection,
  type PickupSlotId,
  getUpcomingClosure,
} from "@/lib/pickup-schedule";

function formatShortDate(d: Date): string {
  return `${String(d.getDate()).padStart(2, "0")}/${String(d.getMonth() + 1).padStart(2, "0")}`;
}

interface Props {
  title?: string;
  value: PickupSelection | null;
  onChange: (value: PickupSelection | null) => void;
  now?: Date;
  /** Reservado pra um futuro "hoje" self-service; hoje em dia sempre false, pronta entrega é só por WhatsApp. */
  allowToday?: boolean;
  /** Mostra um "Hoje" desabilitado (cinza) indicando que dá pra consultar retirada hoje pelo WhatsApp. */
  todayUnavailable?: boolean;
  /** Dias extras de antecedência exigidos (combos grandes = 1, ou seja 3 dias em vez de 2). */
  extraDays?: number;
}

export function PickupScheduler({
  title,
  value,
  onChange,
  now = new Date(),
  allowToday = false,
  todayUnavailable = false,
  extraDays = 0,
}: Props) {
  const block = getUpcomingClosure(now);
  const showDisabledToday = todayUnavailable && !allowToday;

  const todayCells = showDisabledToday ? 1 : 0;
  const [expanded, setExpanded] = useState(false);
  const dates = useMemo(
    () => getNextAvailablePickupDates(now, 12, allowToday, extraDays),
    [now, allowToday, extraDays]
  );

  const selectedDate = value?.date ? parseISODate(value.date) : null;
  const slots = selectedDate ? getAvailableSlotsForDay(selectedDate, now, allowToday, extraDays) : [];

  function selectDate(iso: string) {
    const day = parseISODate(iso);
    const daySlots = getAvailableSlotsForDay(day, now, allowToday, extraDays);
    onChange({
      date: iso,
      slot: value?.date === iso && value.slot && daySlots.includes(value.slot)
        ? value.slot
        : daySlots[0] ?? "morning",
    });
  }

  function selectSlot(slot: PickupSlotId) {
    if (!value?.date) return;
    onChange({ date: value.date, slot });
  }


  if (dates.length === 0 && !showDisabledToday) {
    return (
      <p className="text-sm text-nutrir-ink/70">
        Nenhuma data disponível no momento. Tente novamente mais tarde.
      </p>
    );
  }

  return (
    <div className="space-y-6">
      {title && (
        <h3 className="font-display text-lg font-bold uppercase tracking-wide text-nutrir-ink">
          {title}
        </h3>
      )}

      <div>
        <p className="text-sm font-medium text-nutrir-ink">Selecione a data da retirada</p>
        {block && (
          <p className="mt-1 text-xs text-nutrir-burgundy dark:text-nutrir-nude">
            Sem entregas e retiradas de {formatShortDate(block.from)} a {formatShortDate(block.to)}.
          </p>
        )}

        <div className="mt-3 grid grid-cols-5 gap-2 md:grid-cols-6">
          {showDisabledToday && (
            <div
              className="rounded-xl border-2 border-nutrir-nude-dark/40 bg-nutrir-canvas-alt/10 px-1 py-3 text-center text-nutrir-ink/40"
              title="Consulte disponibilidade de retirada hoje pelo WhatsApp"
            >
              <span className="block text-xl font-bold">Hoje</span>
              <span className="block text-[10px]">Indisponível</span>
            </div>
          )}
          {dates.map((d, index) => {
            const cell = index + todayCells;
            // Celular: 5 por linha, desktop: 6. Fechado mostra 1 linha, aberto mostra 2.
            const mobileVisible = cell < (expanded ? 10 : 5);
            const desktopVisible = cell < (expanded ? 12 : 6);
            if (!mobileVisible && !desktopVisible) return null;
            const visibility = mobileVisible
              ? desktopVisible
                ? ""
                : "md:hidden"
              : "hidden md:block";
            const iso = toISODate(d);
            const { day, weekday } = formatPickupDayLabel(d);
            const selected = value?.date === iso;
            return (
              <button
                key={iso}
                type="button"
                onClick={() => selectDate(iso)}
                className={`${visibility} rounded-xl border-2 px-1 py-3 text-center transition ${
                  selected
                    ? "border-nutrir-emerald bg-nutrir-emerald/10 text-nutrir-ink"
                    : "border-nutrir-burgundy/30 bg-nutrir-canvas text-nutrir-ink hover:border-nutrir-burgundy"
                }`}
              >
                <span className="block text-xl font-bold">{day}</span>
                <span className="block text-[10px] capitalize text-nutrir-ink/70">{weekday}</span>
              </button>
            );
          })}
        </div>
        {!expanded && dates.length + todayCells > 5 && (
          <button
            type="button"
            onClick={() => setExpanded(true)}
            className={`mt-3 text-sm font-semibold text-nutrir-burgundy underline underline-offset-2 hover:opacity-80 dark:text-nutrir-nude ${
              dates.length + todayCells > 6 ? "" : "md:hidden"
            }`}
          >
            Ver mais opções
          </button>
        )}
      </div>

      {value?.date && slots.length > 0 && (
        <div>
          <p className="text-sm font-medium text-nutrir-ink">
            Selecione o período que deseja retirar
          </p>
          <div className="mt-2 grid grid-cols-2 gap-2">
            {PICKUP_SLOTS.filter((s) => slots.includes(s.id)).map((slot) => {
              const selected = value.slot === slot.id;
              return (
                <button
                  key={slot.id}
                  type="button"
                  onClick={() => selectSlot(slot.id)}
                  className={`rounded-xl border-2 px-2 py-2.5 text-left transition sm:px-3 sm:py-3 ${
                    selected
                      ? "border-nutrir-emerald bg-nutrir-emerald/10"
                      : "border-nutrir-burgundy/30 bg-nutrir-canvas hover:border-nutrir-burgundy"
                  }`}
                >
                  <span
                    className={`block text-sm font-bold ${
                      selected ? "text-nutrir-ink" : "text-nutrir-ink"
                    }`}
                  >
                    {slot.label}
                  </span>
                  <span
                    className={`mt-0.5 block text-xs ${
                      selected ? "text-nutrir-ink/80" : "text-nutrir-ink/55"
                    }`}
                  >
                    {slot.range}
                  </span>
                </button>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
