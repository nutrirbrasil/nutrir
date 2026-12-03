"use client";

import { useEffect, useState } from "react";
import Image from "next/image";
import { FullBleed } from "./FullBleed";
import { CtaLink } from "./CtaLink";
import { GoogleButton } from "./GoogleButton";
import { prefersReducedMotion } from "./useInView";

const PHRASES = [
  "comi 3 fatias de pizza no jantar",
  "não tenho frango, o que uso no lugar?",
  "comi um quarteirão do McDonald's no almoço",
  "não comi o pão do café da manhã",
];

/** Digita e apaga as frases uma a uma, como alguém escrevendo pro Noo. */
function useTyping(phrases: string[]) {
  const [text, setText] = useState(phrases[0]);

  useEffect(() => {
    if (prefersReducedMotion()) return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;
    let index = 0;
    let shown = 0;
    let deleting = false;

    function tick() {
      if (cancelled) return;
      const phrase = phrases[index];
      if (!deleting) {
        shown += 1;
        setText(phrase.slice(0, shown));
        if (shown === phrase.length) {
          deleting = true;
          timer = setTimeout(tick, 1900);
          return;
        }
        timer = setTimeout(tick, 52);
      } else {
        shown -= 1;
        setText(phrase.slice(0, shown));
        if (shown === 0) {
          deleting = false;
          index = (index + 1) % phrases.length;
          timer = setTimeout(tick, 380);
          return;
        }
        timer = setTimeout(tick, 24);
      }
    }

    shown = 0;
    setText("");
    timer = setTimeout(tick, 700);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [phrases]);

  return text;
}

// Colunas de números (kcal, macros, deltas) que sobem devagar atrás do herói.
// Determinístico (sem Math.random) pra o HTML do servidor e do cliente baterem.
function columnValues(seed: number): string[] {
  const out: string[] = [];
  let x = seed;
  for (let i = 0; i < 28; i++) {
    x = (x * 1103515245 + 12345) & 0x7fffffff;
    const kind = x % 5;
    const n = (x >> 8) % 900;
    if (kind === 0) out.push(`${1400 + n} kcal`);
    else if (kind === 1) out.push(`P ${20 + (n % 60)}g`);
    else if (kind === 2) out.push(`+${40 + (n % 220)}`);
    else if (kind === 3) out.push(`−${40 + (n % 220)}`);
    else out.push(`C ${10 + (n % 90)}g`);
  }
  return out;
}

const COLUMNS = [11, 23, 37, 51, 67, 83].map(columnValues);

function Texture() {
  return (
    <div
      aria-hidden
      className="pointer-events-none absolute inset-0 flex justify-between gap-6 overflow-hidden px-4 opacity-[0.09]"
      style={{
        WebkitMaskImage: "radial-gradient(ellipse 70% 60% at 50% 45%, transparent 28%, #000 90%)",
        maskImage: "radial-gradient(ellipse 70% 60% at 50% 45%, transparent 28%, #000 90%)",
      }}
    >
      {COLUMNS.map((col, i) => (
        <div key={i} className={`${i % 2 ? "hidden sm:block" : ""} w-24 overflow-hidden`}>
          <div className="home-drift flex flex-col gap-5" style={{ animationDuration: `${70 + i * 14}s` }}>
            {[...col, ...col].map((v, j) => (
              <span key={j} className="num whitespace-nowrap text-xs text-nootr-white">
                {v}
              </span>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

export function Hero() {
  const typed = useTyping(PHRASES);

  return (
    <FullBleed className="-mt-10 overflow-hidden border-b border-nootr-line bg-nootr-black">
      <Texture />
      <div className="relative mx-auto flex min-h-[calc(100svh-4rem)] max-w-5xl flex-col items-center justify-center px-5 pb-16 pt-20 text-center">
        <p className="lp-hero-in num inline-flex items-center gap-2 rounded-full border border-nootr-line bg-nootr-coal/70 px-3.5 py-1.5 text-[10px] uppercase tracking-caps text-nootr-orangeSoft backdrop-blur">
          <Image src="/logo-fogo.png" alt="" width={116} height={160} className="h-3.5 w-auto shrink-0" />
          Nootr · proteja sua dieta dos imprevistos
        </p>

        {/* Duas linhas no desktop (pergunta e resposta), com fonte fluida pra frase caber inteira. */}
        <h1 className="lp-hero-in mt-7 font-display text-[clamp(1.75rem,5.4vw,3.5rem)] leading-[1.12] text-nootr-white">
          <span className="block sm:whitespace-nowrap">Comeu fora do plano?</span>
          <span className="block text-balance italic text-nootr-orangeSoft sm:whitespace-nowrap">O Nootr ajusta o resto do dia.</span>
        </h1>

        <p className="lp-hero-in-2 mt-7 max-w-2xl text-base leading-relaxed text-nootr-muted sm:text-lg">
          Conte o que mudou e receba o plano recalculado, com calorias e macros no alvo. Sem
          calcular caloria o dia inteiro, sem culpa.
        </p>

        <div className="lp-hero-in-3 mt-10 w-full max-w-2xl">
          <div className="flex items-center gap-3 rounded-2xl border border-nootr-line bg-nootr-coal/80 p-2 pl-4 text-left shadow-[0_24px_60px_-24px_rgba(0,0,0,0.9)] backdrop-blur-md">
            <Image src="/noo-icon.png" alt="" width={32} height={32} className="shrink-0" />
            <p className="min-h-[1.5rem] flex-1 truncate text-[15px] text-nootr-white" aria-label="Exemplo de mensagem para o Noo">
              {typed}
              <span className="home-caret ml-0.5 inline-block h-[1.05em] w-px translate-y-[3px] bg-nootr-orangeSoft" />
            </p>
            <CtaLink className="btn-primary shrink-0 px-4 py-3 sm:px-6">
              <span className="hidden sm:inline">Falar com o Noo</span>
              <span className="sm:hidden">Começar</span>
              <span aria-hidden>→</span>
            </CtaLink>
          </div>
          <div className="mt-6 flex justify-center">
            <GoogleButton />
          </div>
        </div>

        {/* Uma linha só em qualquer largura: a fonte encolhe no celular em vez de quebrar. */}
        <ul className="lp-hero-in-3 num mt-14 flex items-center justify-center gap-[clamp(0.4rem,2.2vw,1.5rem)] whitespace-nowrap text-[clamp(8px,2.15vw,11px)] uppercase tracking-[0.03em] text-nootr-muted sm:tracking-caps">
          <li>Base de dados de tabelas oficiais</li>
          <li aria-hidden className="flex">
            <Image src="/x-laranja.png" alt="" width={125} height={120} className="h-[1.1em] w-auto" />
          </li>
          <li>Criado por nutricionista</li>
        </ul>
      </div>
    </FullBleed>
  );
}
