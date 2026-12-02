import type { ReactNode } from "react";
import { Icon, type IconName } from "@/components/Icon";

/**
 * Cabeçalho padrão de página: filete laranja, selo de ícone, título display e
 * subtítulo, com entrada suave (rise-in). Um slot opcional à direita pra ações
 * (ex: seletor de país no Perfil). Mantém todas as telas visualmente coerentes.
 */
export function PageHeader({
  icon,
  badge,
  title,
  subtitle,
  right,
  compact,
}: {
  icon?: IconName;
  /** Selo próprio no lugar do ícone de traço (ex: o da Dieta). */
  badge?: ReactNode;
  title: string;
  subtitle?: ReactNode;
  right?: ReactNode;
  /** No celular esconde o subtítulo, pra sobrar tela (ex: o chat do Noo). */
  compact?: boolean;
}) {
  return (
    <div className="rise-in">
      <div className={`divider-orange ${compact ? "mb-3 sm:mb-4" : "mb-4"}`} />
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className={`flex gap-3 sm:gap-4 ${compact ? "items-center sm:items-start" : "items-start"}`}>
          {badge && <span className="mt-1 shrink-0">{badge}</span>}
          {icon && (
            <span className="icon-badge mt-1">
              <Icon name={icon} size={26} strokeWidth={1.6} className="sm:hidden" />
              <Icon name={icon} size={32} strokeWidth={1.6} className="hidden sm:block" />
            </span>
          )}
          <div>
            <h1 className="font-display text-2xl text-nootr-white sm:text-4xl">{title}</h1>
            {subtitle && (
              <p className={`mt-1.5 text-xs text-nootr-muted sm:mt-2 sm:text-sm ${compact ? "hidden sm:block" : ""}`}>
                {subtitle}
              </p>
            )}
          </div>
        </div>
        {right && <div className="shrink-0">{right}</div>}
      </div>
    </div>
  );
}
