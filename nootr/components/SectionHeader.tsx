import type { ReactNode } from "react";
import { Icon, type IconName } from "@/components/Icon";

/** Cabeçalho de seção dentro de um cartão: ícone + título + descrição.
 * Usado no Perfil e em outras telas pra dar hierarquia visual e um toque
 * premium consistente. */
export function SectionHeader({
  icon,
  title,
  subtitle,
  right,
}: {
  icon: IconName;
  title: string;
  subtitle?: ReactNode;
  right?: ReactNode;
}) {
  return (
    <div className="flex items-start gap-3">
      <span className="icon-plain">
        <Icon name={icon} size={32} />
      </span>
      <div className="min-w-0 flex-1">
        <p className="font-display text-base leading-tight text-nootr-white sm:text-lg">{title}</p>
        {subtitle && <p className="mt-0.5 text-xs leading-relaxed text-nootr-muted">{subtitle}</p>}
      </div>
      {right && <div className="shrink-0">{right}</div>}
    </div>
  );
}
