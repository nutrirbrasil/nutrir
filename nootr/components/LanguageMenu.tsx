"use client";

import { useEffect, useRef, useState } from "react";

/* Bandeiras em SVG, não em emoji: o Windows não desenha o emoji de bandeira
   (mostra só as letras "BR", "US", "ES"). Formas simplificadas, 20x14. */
function FlagBR() {
  return (
    <svg width="20" height="14" viewBox="0 0 20 14" aria-hidden className="shrink-0 rounded-[2px]">
      <rect width="20" height="14" fill="#009C3B" />
      <path d="M10 1.8 18 7l-8 5.2L2 7z" fill="#FFDF00" />
      <circle cx="10" cy="7" r="2.9" fill="#002776" />
    </svg>
  );
}

function FlagUS() {
  return (
    <svg width="20" height="14" viewBox="0 0 20 14" aria-hidden className="shrink-0 rounded-[2px]">
      <rect width="20" height="14" fill="#fff" />
      {[0, 2, 4, 6, 8, 10, 12].map((y) => (
        <rect key={y} y={y} width="20" height="1.08" fill="#B22234" />
      ))}
      <rect width="9" height="7.6" fill="#3C3B6E" />
    </svg>
  );
}

function FlagES() {
  return (
    <svg width="20" height="14" viewBox="0 0 20 14" aria-hidden className="shrink-0 rounded-[2px]">
      <rect width="20" height="14" fill="#AA151B" />
      <rect y="3.5" width="20" height="7" fill="#F1BF00" />
    </svg>
  );
}

const LANGUAGES = [
  { code: "pt-BR", short: "PT-BR", label: "Português", Flag: FlagBR, available: true },
  { code: "en", short: "EN", label: "English", Flag: FlagUS, available: false },
  { code: "es", short: "ES", label: "Español", Flag: FlagES, available: false },
];

/** Seletor de idioma da página de vendas. Só o português existe por enquanto. */
export function LanguageMenu() {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    function onDown(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    }
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") setOpen(false);
    }
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const current = LANGUAGES[0];

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label="Idioma"
        className="num flex items-center gap-2 rounded-md px-2 py-2 text-[11px] font-semibold uppercase tracking-caps text-nootr-muted transition-colors hover:text-nootr-white focus:outline-none focus-visible:ring-2 focus-visible:ring-nootr-orangeSoft"
      >
        <current.Flag />
        <span className="hidden sm:inline">{current.short}</span>
        <svg
          width="10"
          height="10"
          viewBox="0 0 10 10"
          fill="none"
          aria-hidden
          className={`transition-transform ${open ? "rotate-180" : ""}`}
        >
          <path d="m2 3.5 3 3 3-3" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>

      {open && (
        <ul
          role="listbox"
          aria-label="Idioma"
          className="absolute right-0 z-50 mt-2 w-52 overflow-hidden rounded-xl bg-nootr-coal py-1 shadow-[0_20px_50px_-12px_rgba(0,0,0,0.8)]"
        >
          {LANGUAGES.map(({ code, label, Flag, available }) => (
            <li
              key={code}
              role="option"
              aria-selected={available}
              aria-disabled={!available}
              className={`flex items-center gap-3 px-4 py-2.5 text-sm ${
                available ? "cursor-default text-nootr-white" : "cursor-not-allowed text-nootr-faint"
              }`}
              onClick={() => available && setOpen(false)}
            >
              <span className={available ? "" : "opacity-50"}>
                <Flag />
              </span>
              <span className="flex-1">{label}</span>
              {available ? (
                <svg width="14" height="14" viewBox="0 0 14 14" fill="none" aria-hidden className="text-nootr-orangeSoft">
                  <path d="m3 7.5 2.7 2.7L11 4.8" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              ) : (
                <span className="rounded-full border border-nootr-line px-2 py-0.5 text-[10px] uppercase tracking-caps">
                  Em breve
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
