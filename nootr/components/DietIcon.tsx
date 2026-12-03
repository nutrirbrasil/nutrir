/** Ícone da Dieta: um plano alimentar em branco sobre fundo laranja. Traz as
 * próprias cores, então não segue o `currentColor` dos ícones de traço. */
export function DietIcon({ size = 22, className }: { size?: number; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" width={size} height={size} className={className} aria-hidden>
      <rect width="24" height="24" rx="6" className="fill-nootr-orange" />
      <rect x="5.5" y="5" width="13" height="15.5" rx="2" className="fill-nootr-white" />
      <rect
        x="8.75"
        y="3.25"
        width="6.5"
        height="3.75"
        rx="1.25"
        className="fill-nootr-white stroke-nootr-orange"
        strokeWidth="1"
      />
      <path
        d="M8.5 10.5h7M8.5 13.5h7M8.5 16.5h4"
        className="stroke-nootr-orange"
        strokeWidth="1.4"
        strokeLinecap="round"
        fill="none"
      />
    </svg>
  );
}
