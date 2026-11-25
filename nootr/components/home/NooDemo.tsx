"use client";

import { useEffect, useState } from "react";
import Image from "next/image";
import { FullBleed } from "./FullBleed";
import { CountUp } from "./CountUp";
import { useInView, prefersReducedMotion } from "./useInView";
import { Reveal } from "./Reveal";

function Dots() {
  return (
    <div className="flex w-fit items-center gap-1 rounded-2xl rounded-tl-sm border border-nootr-line bg-nootr-coal px-4 py-3.5">
      {[0, 1, 2].map((i) => (
        <span
          key={i}
          className="home-dot h-1.5 w-1.5 rounded-full bg-nootr-orangeSoft"
          style={{ animationDelay: `${i * 0.15}s` }}
        />
      ))}
    </div>
  );
}

/* Conversa de exemplo que chega uma peça por vez quando a seção entra na tela:
   mensagem da pessoa, o Noo digitando, a resposta, o resultado do dia. */
function Conversation() {
  const [ref, seen] = useInView<HTMLDivElement>(0.4);
  const [stage, setStage] = useState(0);

  useEffect(() => {
    if (!seen) return;
    if (prefersReducedMotion()) {
      setStage(4);
      return;
    }
    const timers = [
      setTimeout(() => setStage(1), 300),
      setTimeout(() => setStage(2), 1500),
      setTimeout(() => setStage(3), 3000),
      setTimeout(() => setStage(4), 4000),
    ];
    return () => timers.forEach(clearTimeout);
  }, [seen]);

  return (
    <div
      ref={ref}
      className="mx-auto w-full max-w-sm rounded-[28px] border border-nootr-line bg-nootr-black p-4 shadow-[0_40px_80px_-30px_rgba(0,0,0,0.9)]"
    >
      <div className="flex items-center gap-2.5 border-b border-nootr-line px-1 pb-3">
        <Image src="/noo-icon.png" alt="" width={30} height={30} />
        <div>
          <p className="text-sm font-semibold leading-none text-nootr-white">Noo</p>
          <p className="num mt-1 text-[10px] uppercase tracking-caps text-nootr-faint">Seu companheiro de dieta</p>
        </div>
      </div>
      <div className="min-h-[330px] space-y-3 px-1 pt-4">
        {stage >= 1 && (
          <div className="rise-in flex justify-end">
            <div className="max-w-[85%] rounded-2xl rounded-br-sm bg-nootr-orange/90 px-3.5 py-2 text-sm">
              Vou comer 3 fatias de pizza no lugar da janta
            </div>
          </div>
        )}
        {stage === 2 && (
          <div className="rise-in">
            <Dots />
          </div>
        )}
        {stage >= 3 && (
          <div className="rise-in max-w-[90%] rounded-2xl rounded-tl-sm border border-nootr-line bg-nootr-coal px-3.5 py-2.5 text-sm leading-relaxed text-nootr-white/90">
            Combinado: coloquei as 3 fatias de pizza no lugar do jantar e tirei alguns itens das
            refeições anteriores para manter suas metas.
          </div>
        )}
        {stage >= 4 && (
          <div className="rise-in ledger">
            <div className="flex items-baseline justify-between px-4 py-2.5">
              <span className="num text-[10px] uppercase tracking-caps text-nootr-faint">Dia</span>
              <span className="num text-sm">
                <CountUp from={2740} to={2608} play duration={1000} />
                <span className="text-nootr-muted"> kcal</span>
              </span>
            </div>
            <div className="ledger-row">
              <span className="flex items-baseline gap-2.5">
                <span className="ledger-tag text-nootr-orangeSoft">+</span>
                <span>Pizza, 300g</span>
              </span>
              <span className="num text-xs text-nootr-orangeSoft">Jantar</span>
            </div>
            <div className="ledger-row">
              <span className="flex items-baseline gap-2.5">
                <span className="ledger-tag">↓</span>
                <span>Azeite, pão e queijo</span>
              </span>
              <span className="num text-xs text-nootr-muted">Café e almoço</span>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

const POINTS = [
  ["Nada de achismo", "Faltou informação? Ele pergunta de volta antes de mudar qualquer coisa."],
  [
    "Conversa real",
    "Não gostou do ajuste? Diga o que deseja mudar, e vocês lapidam juntos até ficar do seu jeito.",
  ],
  ["Noo te escuta", "No plano Pro, envie um áudio, o Noo entende, transcreve e segue sua ordem."],
];

export function NooDemo() {
  return (
    <FullBleed className="bg-nootr-black">
      <div className="mx-auto max-w-5xl px-5 py-20 sm:py-28">
        <div className="grid items-center gap-14 lg:grid-cols-2">
          <Reveal>
            <p className="num text-[10px] uppercase tracking-caps text-nootr-orangeSoft">Conheça o Noo</p>
            <h2 className="mt-3 font-display text-4xl leading-[1.05] text-nootr-white sm:text-5xl">
              Uma frase ou áudio, e o dia inteiro se ajusta.
            </h2>
            <p className="mt-5 max-w-md text-[15px] leading-relaxed text-nootr-muted">
              Sem tempo de marcar item por item? Conte pro Noo, por texto ou áudio. Ele ajusta várias
              refeições de uma vez.
            </p>
            <ul className="mt-8 space-y-5">
              {POINTS.map(([t, d]) => (
                <li key={t} className="flex gap-4 border-t border-nootr-line pt-4">
                  <Image src="/x-laranja.png" alt="" width={125} height={120} className="mt-1 h-3.5 w-auto shrink-0" />
                  <p className="text-sm leading-relaxed text-nootr-muted">
                    <strong className="text-nootr-white">{t}:</strong> {d}
                  </p>
                </li>
              ))}
            </ul>
          </Reveal>
          <Reveal delay={150}>
            <Conversation />
          </Reveal>
        </div>
      </div>
    </FullBleed>
  );
}
