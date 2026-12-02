"use client";

import { useMemo, useState } from "react";
import {
  formatDeliverySummary,
  getDeliveryWindow,
  getNextAvailableDeliveryDates,
  getUpcomingDeliveryBlock,
  toISODate,
  type DeliverySelection,
} from "@/lib/delivery-schedule";
import { formatPickupDayLabel, parseISODate } from "@/lib/pickup-schedule";
import { getDeliveryBairroOption, getDeliveryScheduleGroup } from "@/lib/delivery-fees";

function formatShortDate(d: Date): string {
  return `${String(d.getDate()).padStart(2, "0")}/${String(d.getMonth() + 1).padStart(2, "0")}`;
}

interface Props {
  bairroId: string;
  value: DeliverySelection | null;
  onChange: (value: DeliverySelection | null) => void;
  now?: Date;
  /** Reservado pra um futuro "hoje" self-service; hoje em dia sempre false, pronta entrega é só por WhatsApp. */
  allowToday?: boolean;
  /** Mostra um "Hoje" desabilitado (cinza) indicando que dá pra consultar entrega hoje pelo WhatsApp (só quando o bairro é elegível pra entrega no mesmo dia). */
  todayUnavailable?: boolean;
  /** Dias extras de antecedência exigidos (combos grandes = 1, ou seja 3 dias em vez de 2). */
  extraDays?: number;
}

export function DeliveryScheduler({
  bairroId,
  value,
  onChange,
  now = new Date(),
  allowToday = false,
  todayUnavailable = false,
  extraDays = 0,
}: Props) {
  const option = getDeliveryBairroOption(bairroId);
  const group = option ? getDeliveryScheduleGroup(option.municipio) : null;

  const block = getUpcomingDeliveryBlock(now);
  const showDisabledToday = todayUnavailable && !allowToday;

  const todayCells = showDisabledToday ? 1 : 0;
  const [expanded, setExpanded] = useState(false);
  const dates = useMemo(
    () => (group ? getNextAvailableDeliveryDates(group, now, 12, allowToday, extraDays) : []),
    [group, now, allowToday, extraDays]
  );


  function selectDate(iso: string) {
    onChange({ date: iso });
  }

  if (!group) {
    return (
      <p className="text-sm text-nutrir-ink/70">
        Escolha o bairro de entrega abaixo para ver as datas disponíveis.
      </p>
    );
  }

  return (
    <div className="space-y-4">
      <div>
        <p className="text-sm font-medium text-nutrir-ink">Selecione a data da entrega</p>
        {block && (
          <p className="mt-1 text-xs text-nutrir-burgundy dark:text-nutrir-nude">
            Sem entregas de {formatShortDate(block.from)} a {formatShortDate(block.to)}. A retirada segue normal.
          </p>
        )}

        {dates.length === 0 && !showDisabledToday ? (
          <p className="mt-2 text-sm text-nutrir-ink/70">
            Nenhuma data disponível no momento. Tente novamente mais tarde.
          </p>
        ) : (
          <>
          <div className="mt-3 grid grid-cols-5 gap-2 md:grid-cols-6">
            {showDisabledToday && (
              <div
                className="rounded-xl border-2 border-nutrir-nude-dark/40 bg-nutrir-canvas-alt/10 px-1 py-3 text-center text-nutrir-ink/40"
                title="Consulte disponibilidade de entrega hoje pelo WhatsApp"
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
          </>
        )}
      </div>

      {value?.date && (
        <p className="text-sm text-nutrir-ink/70">
          Janela de entrega:{" "}
          <strong className="text-nutrir-ink">
            {getDeliveryWindow(group, parseISODate(value.date).getDay()).label}
          </strong>
        </p>
      )}

      {value?.date && (
        <p className="text-sm font-medium text-nutrir-ink">
          {formatDeliverySummary(bairroId, value)}
        </p>
      )}
    </div>
  );
}
