import type { SVGProps } from "react";

/**
 * Ícones de traço fino (line icons) compartilhados pelo app, coerentes com o
 * estilo das opções de "Vamos começar" e dos cabeçalhos de seção. Todos usam
 * currentColor, então herdam a cor do container (ex: .icon-badge). Tamanho
 * padrão 20px; passe width/height pra ajustar.
 */
export type IconName =
  | "user"
  | "crown"
  | "flame"
  | "pie"
  | "heart"
  | "sliders"
  | "swap"
  | "chef"
  | "barcode"
  | "calendar"
  | "sparkle"
  | "globe"
  | "handshake"
  | "lock"
  | "mic"
  | "trash"
  | "home"
  | "history"
  | "printer"
  | "pencil"
  | "plus"
  | "gift"
  | "percent"
  | "speaker"
  | "gear"
  | "shield"
  | "ban"
  | "search"
  | "eye"
  | "eyeOff"
  | "close"
  | "check"
  | "upload";

const PATHS: Record<IconName, React.ReactNode> = {
  user: (
    <>
      <circle cx="12" cy="8" r="3.5" />
      <path d="M5 20c0-3.5 3-5.5 7-5.5s7 2 7 5.5" />
    </>
  ),
  crown: (
    <>
      <path d="M4 9l3.2 2.2L12 5l4.8 6.2L20 9l-1.6 9.5H5.6z" />
      <path d="M5.6 18.5h12.8" />
    </>
  ),
  flame: (
    <path d="M12 3c2.2 3.2 5.5 4.8 5.5 9a5.5 5.5 0 0 1-11 0c0-1.9.9-3.3 2.3-4.6.3 1.2 1 2 2 2.4C10.8 6.8 10.7 5 12 3z" />
  ),
  pie: (
    <>
      <path d="M12 3a9 9 0 1 0 9 9" />
      <path d="M12 3v9h9a9 9 0 0 0-9-9z" />
    </>
  ),
  heart: (
    <path d="M12 20s-6.6-4.2-6.6-9A3.4 3.4 0 0 1 12 7.3 3.4 3.4 0 0 1 18.6 11c0 4.8-6.6 9-6.6 9z" />
  ),
  sliders: (
    <>
      <path d="M4 7h9M18 7h2M4 17h2M11 17h9" />
      <circle cx="15.5" cy="7" r="2" />
      <circle cx="8.5" cy="17" r="2" />
    </>
  ),
  swap: (
    <>
      <path d="M4 8h13l-3.2-3.2M20 16H7l3.2 3.2" />
    </>
  ),
  chef: (
    <>
      <path d="M7 14v5h10v-5" />
      <path d="M7 14a4 4 0 0 1-1-7.85A4 4 0 0 1 13 4a4 4 0 0 1 5 2.15A4 4 0 0 1 17 14z" />
    </>
  ),
  barcode: <path d="M4 6v12M7.5 6v12M11 6v9M14.5 6v12M18 6v9M20.5 6v12" />,
  calendar: (
    <>
      <rect x="4" y="5" width="16" height="16" rx="2" />
      <path d="M4 9.5h16M8.5 3v4M15.5 3v4" />
    </>
  ),
  sparkle: (
    <>
      <path d="M12 3.5l1.8 5.2 5.2 1.8-5.2 1.8L12 17.5l-1.8-5.2L5 10.5l5.2-1.8z" />
      <path d="M18.5 16.5l.7 2 2 .7-2 .7-.7 2-.7-2-2-.7 2-.7z" />
    </>
  ),
  globe: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M3 12h18M12 3c2.5 2.4 3.8 5.6 3.8 9S14.5 18.6 12 21c-2.5-2.4-3.8-5.6-3.8-9S9.5 5.4 12 3z" />
    </>
  ),
  handshake: (
    <>
      <path d="M8 12l2.5 2.5a1.5 1.5 0 0 0 2.1 0L18 9" />
      <path d="M3 8l3-2 6 2 6-2 3 2v6l-3 2-2-2M6 6v8" />
    </>
  ),
  lock: (
    <>
      <rect x="5" y="11" width="14" height="9" rx="2" />
      <path d="M8 11V7a4 4 0 0 1 8 0v4" />
    </>
  ),
  mic: (
    <>
      <rect x="9" y="3" width="6" height="11" rx="3" />
      <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
    </>
  ),
  home: (
    <>
      <path d="M4 11l8-7 8 7" />
      <path d="M6 10v9a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1v-9" />
      <path d="M10 20v-5h4v5" />
    </>
  ),
  history: (
    <>
      <path d="M4 12a8 8 0 1 0 2.4-5.7" />
      <path d="M4 4v4h4" />
      <path d="M12 8v4l3 2" />
    </>
  ),
  printer: (
    <>
      <path d="M7 8V4h10v4" />
      <path d="M7 17H5a1 1 0 0 1-1-1v-6a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v6a1 1 0 0 1-1 1h-2" />
      <path d="M7 14h10v6H7z" />
    </>
  ),
  plus: <path d="M12 5v14M5 12h14" />,
  gift: (
    <>
      <rect x="3" y="8" width="18" height="4" rx="1" />
      <path d="M12 8v13M5 12v8a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-8" />
      <path d="M7.5 8a2.5 2.5 0 0 1 0-5C10 3 12 8 12 8s2-5 4.5-5a2.5 2.5 0 0 1 0 5" />
    </>
  ),
  percent: (
    <>
      <path d="M19 5L5 19" />
      <circle cx="7" cy="7" r="2.5" />
      <circle cx="17" cy="17" r="2.5" />
    </>
  ),
  speaker: (
    <>
      <path d="M11 5L6.5 9H4a1 1 0 0 0-1 1v4a1 1 0 0 0 1 1h2.5L11 19z" />
      <path d="M15 9a4.2 4.2 0 0 1 0 6M18 6a8.5 8.5 0 0 1 0 12" />
    </>
  ),
  gear: (
    <>
      <circle cx="12" cy="12" r="3" />
      <path d="M10.3 3h3.4l.5 2.6 1.6.9 2.5-.9 1.7 3-2 1.7v1.9l2 1.7-1.7 3-2.5-.9-1.6.9-.5 2.6h-3.4l-.5-2.6-1.6-.9-2.5.9-1.7-3 2-1.7v-1.9L4 8.6l1.7-3 2.5.9 1.6-.9z" />
    </>
  ),
  shield: <path d="M12 3l7 3v5.5c0 4.5-3 7.8-7 9.5-4-1.7-7-5-7-9.5V6z" />,
  ban: (
    <>
      <circle cx="12" cy="12" r="8.5" />
      <path d="M6 6l12 12" />
    </>
  ),
  search: (
    <>
      <circle cx="11" cy="11" r="6.5" />
      <path d="M16 16l4.5 4.5" />
    </>
  ),
  eye: (
    <>
      <path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z" />
      <circle cx="12" cy="12" r="3" />
    </>
  ),
  eyeOff: (
    <>
      <path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z" />
      <circle cx="12" cy="12" r="3" />
      <path d="M4 4l16 16" />
    </>
  ),
  close: <path d="M6 6l12 12M18 6L6 18" />,
  check: <path d="M5 12.5l4.5 4.5L19 7" />,
  upload: <path d="M12 15V4M7.5 8.5 12 4l4.5 4.5M5 15v3.5A1.5 1.5 0 0 0 6.5 20h11a1.5 1.5 0 0 0 1.5-1.5V15" />,
  pencil: (
    <>
      <path d="M4 20l1-4L15.5 5.5a2.1 2.1 0 0 1 3 3L8 19z" />
      <path d="M13.5 7.5l3 3" />
    </>
  ),
  trash: (
    <>
      <path d="M5 7h14M9 7V5a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2m2 0-.7 12.1a2 2 0 0 1-2 1.9H8.7a2 2 0 0 1-2-1.9L6 7h12z" />
      <path d="M10 11v6M14 11v6" />
    </>
  ),
};

export function Icon({
  name,
  size = 20,
  ...props
}: { name: IconName; size?: number } & Omit<SVGProps<SVGSVGElement>, "name">) {
  return (
    <svg
      viewBox="0 0 24 24"
      width={size}
      height={size}
      fill="none"
      stroke="currentColor"
      strokeWidth={1.5}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden
      {...props}
    >
      {PATHS[name]}
    </svg>
  );
}
