"use client";

import { useEffect, useState } from "react";
import Image from "next/image";
import { CountUp } from "./CountUp";
import { prefersReducedMotion } from "./useInView";

/* Telas de exemplo do app, feitas em JSX (não imagem) pra usar a tipografia e
   os números reais do produto. Tudo é ilustrativo, e a moldura diz isso.

   Cada tela acontece por etapas quando fica ativa (`play`): a conversa chega
   uma peça por vez (mensagem da pessoa, o Noo digitando, a resposta) e os itens
   do resultado entram um a um. Sem movimento (prefers-reduced-motion), tudo
   aparece pronto. */

/** Etapa atual (0..delays.length) de uma sequência que recomeça a cada vez que
 * `play` vira true. `delays` são os instantes (ms) em que cada etapa começa. */
function useStages(play: boolean, delays: number[]): number {
  const [stage, setStage] = useState(0);

  useEffect(() => {
    if (prefersReducedMotion()) {
      setStage(delays.length);
      return;
    }
    if (!play) return;
    setStage(0);
    const timers = delays.map((delay, i) => setTimeout(() => setStage(i + 1), delay));
    return () => timers.forEach(clearTimeout);
    // `delays` é fixo por tela, só `play` dispara a sequência.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [play]);

  return stage;
}

/** Classes de entrada: o elemento ocupa o lugar desde o começo (a tela não
 * pula) e só fica visível quando chega a vez dele. */
function appear(show: boolean): string {
  return `transition-all duration-500 ease-out ${show ? "translate-y-0 opacity-100" : "translate-y-2 opacity-0"}`;
}

function TypingDots() {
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

export function AppFrame({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex h-full flex-col overflow-hidden rounded-2xl border border-nootr-line bg-nootr-black text-nootr-white shadow-[0_40px_80px_-30px_rgba(0,0,0,0.55)]">
      <div className="flex items-center border-b border-nootr-line px-5 py-3.5">
        <span className="font-display text-lg font-semibold italic">
          Nootr<span className="not-italic text-nootr-orange">.</span>
        </span>
      </div>
      <div className="flex-1 overflow-hidden px-5 py-4">{children}</div>
      <div className="flex items-center border-t border-nootr-line px-5 py-3 text-[10px] uppercase tracking-caps text-nootr-faint">
        <span className="num flex items-center gap-2">
          <Image src="/logo-fogo.png" alt="" width={116} height={160} className="h-3.5 w-auto shrink-0" />
          Exemplo ilustrativo
        </span>
      </div>
    </div>
  );
}

function MacroBar({
  label,
  value,
  target,
  play,
}: {
  label: string;
  value: number;
  target: number;
  play: boolean;
}) {
  const pct = Math.min(100, (value / target) * 100);
  return (
    <div>
      <div className="flex items-baseline justify-between">
        <span className="num text-[10px] uppercase tracking-caps text-nootr-muted">{label}</span>
        <span className="num text-xs">
          <CountUp to={value} play={play} duration={1100} />
          <span className="text-nootr-faint"> / {target} g</span>
        </span>
      </div>
      <div className="mt-1.5 h-1 overflow-hidden rounded-full bg-nootr-line">
        <div
          className="h-full rounded-full bg-nootr-orangeSoft transition-[width] duration-[1100ms] ease-out"
          style={{ width: play ? `${pct}%` : "0%" }}
        />
      </div>
    </div>
  );
}

function MealRow({ name, time, kcal, show }: { name: string; time: string; kcal: number; show: boolean }) {
  return (
    <div className={`flex items-baseline justify-between border-b border-nootr-line/70 py-2.5 ${appear(show)}`}>
      <span className="text-sm">
        {name} <span className="num ml-1.5 text-[10px] text-nootr-faint">{time}</span>
      </span>
      <span className="num text-xs text-nootr-muted">{kcal} kcal</span>
    </div>
  );
}

/** Balão da pessoa, à direita. */
function UserBubble({ show, children }: { show: boolean; children: React.ReactNode }) {
  return (
    <div className={`flex justify-end ${appear(show)}`}>
      <div className="max-w-[82%] rounded-2xl rounded-br-sm bg-nootr-orange/90 px-4 py-2.5 text-sm">{children}</div>
    </div>
  );
}

/** Resposta do Noo: aparece o nome, depois os pontinhos de "digitando" e por
 * fim o texto, tudo no mesmo lugar (a tela não pula). */
function NooReply({
  stage,
  typingAt,
  replyAt,
  children,
}: {
  stage: number;
  typingAt: number;
  replyAt: number;
  children: React.ReactNode;
}) {
  return (
    <>
      <div className={`mt-3.5 flex items-center gap-2 ${appear(stage >= typingAt)}`}>
        <Image src="/noo-icon.png" alt="" width={26} height={26} className="shrink-0" />
        <span className="text-xs font-semibold text-nootr-orangeSoft">Noo</span>
      </div>
      <div className="relative mt-2">
        <div
          className={`absolute left-0 top-0 transition-opacity duration-300 ${
            stage >= typingAt && stage < replyAt ? "opacity-100" : "opacity-0"
          }`}
          aria-hidden
        >
          <TypingDots />
        </div>
        <div
          className={`max-w-[92%] rounded-2xl rounded-tl-sm border border-nootr-line bg-nootr-coal px-4 py-3 text-sm leading-relaxed text-nootr-white/90 ${appear(stage >= replyAt)}`}
        >
          {children}
        </div>
      </div>
    </>
  );
}

/* 1. Montar */
export function MockBuild({ play }: { play: boolean }) {
  const stage = useStages(play, [150, 450, 750, 1050, 1350, 1650, 1950, 2250]);
  const foods = [
    ["Pão de forma sem glúten", "2 fatias (50g)", "133"],
    ["Ovo de galinha", "2 unidades (120g)", "175"],
    ["Leite desnatado", "1 copo (200ml)", "74"],
    ["Whey protein", "1 colher (15g)", "60"],
  ];
  return (
    <AppFrame>
      <div className={`mb-5 flex justify-center gap-2 ${appear(stage >= 1)}`}>
        <span className="chip">Importar PDF</span>
        <span className="chip">Montar Dieta Manual</span>
      </div>
      <p className="num text-[10px] uppercase tracking-caps text-nootr-faint">Café da manhã · 07:00</p>
      <div className="mt-2 divide-y divide-nootr-line/70 border-y border-nootr-line">
        {foods.map(([n, q, k], i) => (
          <div key={n} className={`flex items-baseline justify-between py-2.5 ${appear(stage >= 2 + i)}`}>
            <span className="text-sm">{n}</span>
            <span className="flex items-baseline gap-4">
              <span className="num text-[11px] text-nootr-muted">{q}</span>
              <span className="num w-14 text-right text-xs text-nootr-orangeSoft">{k} kcal</span>
            </span>
          </div>
        ))}
      </div>
      <div className="mt-4">
        <MealRow name="Almoço" time="12:00" kcal={826} show={stage >= 6} />
        <MealRow name="Lanche da tarde" time="16:00" kcal={398} show={stage >= 7} />
        <MealRow name="Jantar" time="20:00" kcal={855} show={stage >= 8} />
      </div>
    </AppFrame>
  );
}

/* 2. Registrar */
export function MockRegister({ play }: { play: boolean }) {
  const stage = useStages(play, [300, 1200, 2600, 3300, 3750, 4200, 4650, 5100]);
  return (
    <AppFrame>
      <UserBubble show={stage >= 1}>
        Não comi o arroz do almoço e no lugar comi 200g de batata doce com azeite
      </UserBubble>
      <NooReply stage={stage} typingAt={2} replyAt={3}>
        Entendi, troquei o arroz por batata doce com azeite no almoço e já ajustei o lanche da tarde
        e jantar para o dia continuar fechando na sua meta.
      </NooReply>
      <div className="ledger mt-4">
        <div className={`ledger-row ${appear(stage >= 4)}`}>
          <span className="flex items-baseline gap-2.5">
            <span className="ledger-tag">−</span>
            <span className="text-nootr-faint line-through">Arroz branco, 150g</span>
          </span>
          <span className="num text-xs text-nootr-faint">Almoço</span>
        </div>
        <div className={`ledger-row ${appear(stage >= 5)}`}>
          <span className="flex items-baseline gap-2.5">
            <span className="ledger-tag text-nootr-orangeSoft">+</span>
            <span>Batata doce cozida, 200g</span>
          </span>
          <span className="num text-xs text-nootr-orangeSoft">Almoço</span>
        </div>
        <div className={`ledger-row ${appear(stage >= 6)}`}>
          <span className="flex items-baseline gap-2.5">
            <span className="ledger-tag text-nootr-orangeSoft">+</span>
            <span>Azeite, 1 colher de sopa</span>
          </span>
          <span className="num text-xs text-nootr-orangeSoft">Almoço</span>
        </div>
        <div className={`ledger-row ${appear(stage >= 7)}`}>
          <span className="flex items-baseline gap-2.5">
            <span className="ledger-tag">↓</span>
            <span>Pão de forma, 2 fatias → 1 fatia</span>
          </span>
          <span className="num text-xs text-nootr-muted">Lanche</span>
        </div>
        <div className={`ledger-row ${appear(stage >= 8)}`}>
          <span className="flex items-baseline gap-2.5">
            <span className="ledger-tag">↓</span>
            <span>Arroz branco, 200g → 150g</span>
          </span>
          <span className="num text-xs text-nootr-muted">Jantar</span>
        </div>
      </div>
    </AppFrame>
  );
}

/* 3. Adaptar */
export function MockRecalc({ play }: { play: boolean }) {
  const stage = useStages(play, [200, 700, 1200, 1700, 2300, 2900]);
  return (
    <AppFrame>
      <div className={`flex items-baseline justify-between ${appear(stage >= 1)}`}>
        <p className="num text-[10px] uppercase tracking-caps text-nootr-faint">Almoço · 12:00</p>
        <p className="num text-sm">
          <span className="text-nootr-faint line-through">731</span>
          <span className="mx-2 text-nootr-faint">→</span>
          <CountUp from={731} to={795} play={play && stage >= 4} duration={1100} className="text-nootr-white" />
          <span className="text-nootr-muted"> kcal</span>
        </p>
      </div>
      <div className="ledger mt-2">
        <div className={`ledger-row ${appear(stage >= 2)}`}>
          <span className="flex items-baseline gap-2.5">
            <span className="ledger-tag">−</span>
            <span className="text-nootr-faint line-through">Arroz branco, 150g</span>
          </span>
          <span className="num text-xs text-nootr-faint">−197 kcal</span>
        </div>
        <div className={`ledger-row ${appear(stage >= 3)}`}>
          <span className="flex items-baseline gap-2.5">
            <span className="ledger-tag text-nootr-orangeSoft">+</span>
            <span>Batata doce cozida, 200g</span>
          </span>
          <span className="num text-xs text-nootr-orangeSoft">+164 kcal</span>
        </div>
        <div className={`ledger-row ${appear(stage >= 4)}`}>
          <span className="flex items-baseline gap-2.5">
            <span className="ledger-tag text-nootr-orangeSoft">+</span>
            <span>Azeite, 1 colher de sopa (12ml)</span>
          </span>
          <span className="num text-xs text-nootr-orangeSoft">+97 kcal</span>
        </div>
      </div>
      <div className={appear(stage >= 5)}>
        <p className="num mt-6 text-[10px] uppercase tracking-caps text-nootr-faint">Jantar · 20:00, reajustado</p>
        <div className="ledger mt-2">
          <div className="ledger-row">
            <span className="flex items-baseline gap-2.5">
              <span className="ledger-tag">↓</span>
              <span>Arroz branco, 200g → 150g</span>
            </span>
            <span className="num text-xs text-nootr-muted">−64 kcal</span>
          </div>
        </div>
      </div>
      <div className={`mt-6 space-y-3.5 ${appear(stage >= 6)}`}>
        <MacroBar label="Proteína" value={227} target={228} play={play && stage >= 6} />
        <MacroBar label="Carboidrato" value={259} target={261} play={play && stage >= 6} />
        <MacroBar label="Gordura" value={72} target={72} play={play && stage >= 6} />
      </div>
    </AppFrame>
  );
}

/* 4. Lapidar */
export function MockRefine({ play }: { play: boolean }) {
  const stage = useStages(play, [300, 1200, 2600, 3300, 3750, 4200, 4650]);
  return (
    <AppFrame>
      <UserBubble show={stage >= 1}>
        No almoço prefiro arroz integral no lugar da batata doce, e não tenho azeite
      </UserBubble>
      <NooReply stage={stage} typingAt={2} replyAt={3}>
        Feito. Troquei a batata doce por arroz integral, tirei o azeite e adicionei um ovo para
        manter sua meta de gordura e calorias.
      </NooReply>
      <div className="ledger mt-4">
        <div className={`ledger-row ${appear(stage >= 4)}`}>
          <span className="flex items-baseline gap-2.5">
            <span className="ledger-tag">−</span>
            <span className="text-nootr-faint line-through">Batata doce cozida, 200g</span>
          </span>
          <span className="num text-xs text-nootr-faint">Almoço</span>
        </div>
        <div className={`ledger-row ${appear(stage >= 5)}`}>
          <span className="flex items-baseline gap-2.5">
            <span className="ledger-tag text-nootr-orangeSoft">+</span>
            <span>Arroz integral cozido, 150g</span>
          </span>
          <span className="num text-xs text-nootr-orangeSoft">Almoço</span>
        </div>
        <div className={`ledger-row ${appear(stage >= 6)}`}>
          <span className="flex items-baseline gap-2.5">
            <span className="ledger-tag">−</span>
            <span className="text-nootr-faint line-through">Azeite, 1 colher de sopa</span>
          </span>
          <span className="num text-xs text-nootr-faint">Almoço</span>
        </div>
        <div className={`ledger-row ${appear(stage >= 7)}`}>
          <span className="flex items-baseline gap-2.5">
            <span className="ledger-tag text-nootr-orangeSoft">+</span>
            <span>Ovo de galinha, 1 unidade (60g)</span>
          </span>
          <span className="num text-xs text-nootr-orangeSoft">Jantar</span>
        </div>
      </div>
    </AppFrame>
  );
}

/* 5. Seguir */
export function MockFollow({ play }: { play: boolean }) {
  const stage = useStages(play, [200, 600, 950, 1300, 1650, 2100, 2700]);
  const meals: [string, string][] = [
    ["Café da manhã", "Já comi"],
    ["Almoço", "Ajustado"],
    ["Lanche da tarde", "Mantido"],
    ["Jantar", "Reajustado"],
  ];
  return (
    <AppFrame>
      <div className={`flex items-end justify-between ${appear(stage >= 1)}`}>
        <div>
          <p className="num text-[10px] uppercase tracking-caps text-nootr-faint">Dia ajustado</p>
          <p className="num mt-1 text-3xl">
            <CountUp to={2608} play={play && stage >= 1} duration={1200} />
            <span className="ml-1.5 text-sm text-nootr-muted">kcal</span>
          </p>
        </div>
        <span className="num rounded-full border border-nootr-gold/50 px-3 py-1 text-[10px] uppercase tracking-caps text-nootr-gold">
          Meta batida
        </span>
      </div>
      <div className="mt-5 divide-y divide-nootr-line/70 border-y border-nootr-line">
        {meals.map(([m, s], i) => (
          <div key={m} className={`flex items-center justify-between py-3 ${appear(stage >= 2 + i)}`}>
            <span className="flex items-center gap-3 text-sm">
              <span className="flex h-5 w-5 items-center justify-center rounded-full bg-nootr-ember text-[11px] text-nootr-orangeSoft">
                ✓
              </span>
              {m}
            </span>
            <span className="num text-[10px] uppercase tracking-caps text-nootr-muted">{s}</span>
          </div>
        ))}
      </div>
      <div className={`mt-6 space-y-3.5 ${appear(stage >= 6)}`}>
        <MacroBar label="Proteína" value={227} target={228} play={play && stage >= 6} />
        <MacroBar label="Carboidrato" value={259} target={261} play={play && stage >= 6} />
      </div>
      <p className={`mt-6 text-xs leading-relaxed text-nootr-muted ${appear(stage >= 7)}`}>
        Amanhã, sua dieta volta ao normal automaticamente.
      </p>
    </AppFrame>
  );
}
