"use client";

import { useEffect, useState } from "react";
import { Icon } from "@/components/Icon";
import { nootrApi } from "@/lib/api";
import { PANTRY_MINIMUM } from "@/lib/plan";
import type { PantryCheck } from "@/lib/types";

const COUNTS_NONE = { total: 0, protein: 0, carb: 0, fat: 0 };

/**
 * O mínimo de alimentos da despensa, como lista: vermelho enquanto falta, verde
 * com ✓ quando cumprido. Quem conta e classifica (proteína, carboidrato, gordura)
 * é o servidor, com a mesma regra que bloqueia o salvar.
 */
export function PantryChecklist({
  token,
  names,
  onStatus,
}: {
  token: string;
  names: string[];
  /** true quando tudo está cumprido, false quando falta algo. */
  onStatus?: (complete: boolean) => void;
}) {
  const [check, setCheck] = useState<PantryCheck | null>(null);
  const key = names.join("\n");

  useEffect(() => {
    if (names.length === 0) {
      setCheck({ ...COUNTS_NONE, minimum: PANTRY_MINIMUM });
      return;
    }
    let active = true;
    const timer = setTimeout(() => {
      nootrApi
        .checkPantry(token, names)
        .then((result) => active && setCheck(result))
        .catch(() => {
          // Sem resposta, a lista fica como estava: quem barra de verdade é o salvar.
        });
    }, 250);
    return () => {
      active = false;
      clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, token]);

  const minimum = check?.minimum ?? PANTRY_MINIMUM;
  const rows = [
    { id: "total", label: `Mínimo ${minimum.total} alimentos` },
    { id: "protein", label: `${minimum.protein} fontes de proteína` },
    { id: "carb", label: `${minimum.carb} fontes de carboidrato` },
    { id: "fat", label: `${minimum.fat} fontes de gordura` },
  ] as const;
  const counts = check ?? { ...COUNTS_NONE, minimum };
  const complete = rows.every((row) => counts[row.id] >= minimum[row.id]);

  useEffect(() => {
    if (check) onStatus?.(complete);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [check, complete]);

  return (
    <ul aria-label="O que falta escolher" className="space-y-2">
      {rows.map((row) => {
        const done = counts[row.id] >= minimum[row.id];
        return (
          <li
            key={row.id}
            className={`flex items-center gap-2 text-sm font-medium transition-colors ${
              done ? "text-green-500" : "text-red-500"
            }`}
          >
            <Icon name={done ? "check" : "close"} size={16} strokeWidth={2.5} />
            <span>{row.label}</span>
            <span className="num text-xs font-normal opacity-80">
              {Math.min(counts[row.id], minimum[row.id])}/{minimum[row.id]}
            </span>
          </li>
        );
      })}
    </ul>
  );
}
