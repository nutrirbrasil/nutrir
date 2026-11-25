"use client";

import { useEffect, useRef, useState } from "react";
import { FullBleed } from "./FullBleed";
import { CtaLink } from "./CtaLink";
import { MockBuild, MockRegister, MockRecalc, MockRefine, MockFollow } from "./Mockups";
import { useInView } from "./useInView";

const STEPS = [
  {
    tab: "Montar",
    kicker: "Monte sua dieta",
    title: "Monte uma única vez e edite sempre que precisar",
    text: "Monte sua dieta do zero com base em dados de tabelas oficiais ou importe o PDF da sua nutricionista. Se ainda não tiver dieta, ao assinar o plano Pro você recebe um plano alimentar revisado por nutricionista de brinde.",
    link: "Montar minha dieta",
  },
  {
    tab: "Registrar",
    kicker: "Conte só o que mudou",
    title: "Registre o imprevisto em uma frase ou áudio",
    text: "Escolha uma das 3 funções ou fale direto com o Noo, por texto ou enviando áudio. Você não precisa descrever o dia inteiro, somente o imprevisto que saiu do plano.",
    link: "Registrar imprevisto",
  },
  {
    tab: "Adaptar",
    kicker: "Adapta e Ajusta",
    title: "O resto do dia se ajusta sozinho",
    text: "As outras refeições mudam as quantidades para fechar calorias e todos os macronutrientes. Se necessário, é possível remover ou adicionar novos alimentos.",
    link: "Reajustar",
  },
  {
    tab: "Lapidar",
    kicker: "Deixe do seu jeito",
    title: "Lapide o ajuste até ficar prático e realista",
    text: "Não gostou de alguma mudança? Fale o que gostaria de mudar e o Noo refina. Troque um alimento por outro, ajuste quantidades ou reinicie e dê um novo comando. Vocês lapidam o plano até ele ficar ainda mais prático e realista para o seu dia.",
    link: "Falar com o Noo",
  },
  {
    tab: "Seguir",
    kicker: "Siga sem culpa",
    title: "Siga o dia ajustado",
    text: "O plano de hoje com as alterações fica salvo até virar o dia. Amanhã a dieta volta ao normal automaticamente para caso surja um novo imprevisto.",
    link: "Criar minha conta",
  },
];

/** Ícone de cada passo, ao lado do número (traço fino, herda a cor do texto). */
function StepIcon({ index, size = 22 }: { index: number; size?: number }) {
  const common = { width: size, height: size, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 1.6, strokeLinecap: "round" as const, strokeLinejoin: "round" as const, "aria-hidden": true };
  if (index === 0) {
    return (
      <svg {...common}>
        <rect x="3" y="3" width="7" height="7" rx="1.5" />
        <rect x="14" y="3" width="7" height="7" rx="1.5" />
        <rect x="3" y="14" width="7" height="7" rx="1.5" />
        <rect x="14" y="14" width="7" height="7" rx="1.5" />
      </svg>
    );
  }
  if (index === 1) {
    return (
      <svg {...common}>
        <path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z" />
        <path d="M8.5 12h.01M12 12h.01M15.5 12h.01" />
      </svg>
    );
  }
  if (index === 2) {
    return (
      <svg {...common}>
        <path d="M20 12a8 8 0 0 0-14-5.3L4 9M4 4v5h5" />
        <path d="M4 12a8 8 0 0 0 14 5.3L20 15M20 20v-5h-5" />
      </svg>
    );
  }
  if (index === 3) {
    return (
      <svg {...common}>
        <path d="M4 7h9M19 7h1M4 17h1M11 17h9" />
        <circle cx="16" cy="7" r="2.2" />
        <circle cx="8" cy="17" r="2.2" />
      </svg>
    );
  }
  return (
    <svg {...common}>
      <circle cx="12" cy="12" r="9" />
      <path d="m8 12.5 2.8 2.8L16.5 9.5" />
    </svg>
  );
}

function Mock({ index, active }: { index: number; active: boolean }) {
  if (index === 0) return <MockBuild play={active} />;
  if (index === 1) return <MockRegister play={active} />;
  if (index === 2) return <MockRecalc play={active} />;
  if (index === 3) return <MockRefine play={active} />;
  return <MockFollow play={active} />;
}

// Tamanho "de projeto" das telas de exemplo: elas são desenhadas nesta caixa e
// encolhidas pra caber na largura disponível (celular e desktop), então nada é
// cortado em nenhum tamanho de tela.
const MOCK_W = 520;
const MOCK_H = 560;

function ScaledMocks({ active, ready, phone = false }: { active: number; ready: boolean; phone?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  const [box, setBox] = useState({ scale: 0.7, height: MOCK_H * 0.7, width: MOCK_W });

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const update = () => {
      const w = el.clientWidth;
      if (phone) {
        // Celular: moldura mais larga que alta, como a do Dalea (~0,8 de altura
        // por largura, entre 347 e 450px). A tela é desenhada numa caixa mais
        // larga (width/scale), então o conteúdo se espalha em vez de ficar
        // espremido, e a moldura não toma a página inteira.
        const height = Math.min(450, Math.max(347, w * 0.8));
        const scale = height / MOCK_H;
        setBox({ scale, height, width: w / scale });
      } else {
        const scale = Math.min(1, w / MOCK_W);
        setBox({ scale, height: MOCK_H * scale, width: MOCK_W });
      }
    };
    update();
    const ro = new ResizeObserver(update);
    ro.observe(el);
    return () => ro.disconnect();
  }, [phone]);

  return (
    <div ref={ref} className="relative w-full overflow-hidden rounded-2xl" style={{ height: box.height }}>
      {STEPS.map((s, i) => (
        <div
          key={s.tab}
          aria-hidden={active !== i}
          className={`absolute left-0 top-0 origin-top-left transition-opacity duration-500 ${
            active === i ? "opacity-100" : "pointer-events-none opacity-0"
          }`}
          style={{ width: box.width, height: MOCK_H, transform: `scale(${box.scale})` }}
        >
          <Mock index={i} active={ready && active === i} />
        </div>
      ))}
    </div>
  );
}

export function Showcase() {
  const [active, setActive] = useState(0);
  const blocks = useRef<(HTMLDivElement | null)[]>([]);
  // As telas só começam a se animar quando a seção aparece (senão tocariam fora da tela).
  const [viewRef, seen] = useInView<HTMLDivElement>(0.12);

  // Cada passo é um bloco de rolagem (no celular, um espaço vazio: o texto e a
  // imagem moram no painel fixo). O passo ativo é o último bloco cujo topo já
  // passou do meio da tela. Calculado pela posição, não por eventos de entrada
  // e saída, porque dois blocos encostados cruzam a mesma faixa ao mesmo tempo
  // e o estado ficava preso no passo errado ao rolar de volta pra cima.
  useEffect(() => {
    let raf = 0;
    function update() {
      raf = 0;
      const mid = window.innerHeight * 0.5;
      let idx = 0;
      blocks.current.forEach((el, i) => {
        if (el && el.getBoundingClientRect().top <= mid) idx = i;
      });
      setActive(idx);
    }
    function onScroll() {
      if (!raf) raf = requestAnimationFrame(update);
    }
    update();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    return () => {
      if (raf) cancelAnimationFrame(raf);
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
    };
  }, []);

  function goTo(i: number) {
    blocks.current[i]?.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  return (
    <FullBleed id="como-funciona" className="scroll-mt-16 bg-nootr-white text-nootr-black">
      <div className="mx-auto max-w-5xl px-5 py-20 sm:py-28">
        <div className="text-center">
          <p className="num text-[10px] uppercase tracking-caps text-nootr-orangeDeep">Do imprevisto ao dia ajustado</p>
          <h2 className="mx-auto mt-3 max-w-2xl font-display text-3xl leading-[1.1] sm:text-4xl">
            A ferramenta completa para sua dieta <span className="italic text-nootr-orange">sobreviver</span> à rotina
          </h2>
          <p className="mx-auto mt-4 max-w-xl text-sm leading-relaxed text-nootr-inkMuted sm:text-[15px]">
            Monte sua dieta, registre o que saiu do plano e deixe o Nootr refazer a conta. Cinco
            passos, um deles seu.
          </p>
          <p className="mt-8 inline-flex items-center gap-2 text-sm text-nootr-inkMuted">
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden>
              <path d="M8 3v10M4 9l4 4 4-4" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
            Role para explorar
          </p>
        </div>

        <div ref={viewRef} className="mt-12 grid gap-12 md:grid-cols-[1fr_1.05fr] md:gap-10 lg:gap-16">
          {/* Passos */}
          <div>
            {/* Celular, como no Dalea: UM painel fixo com abas, imagem e texto, que
                trocam juntos conforme a rolagem (a rolagem só avança pelos blocos
                vazios logo abaixo). */}
            <div className="sticky top-[65px] z-20 -mx-5 bg-nootr-white px-5 pb-4 pt-3 md:hidden">
              <div className="mb-3 grid grid-cols-5 gap-1.5 rounded-xl bg-nootr-black/[0.06] p-1.5">
                {STEPS.map((s, i) => (
                  <button
                    key={s.tab}
                    type="button"
                    aria-label={s.tab}
                    aria-pressed={active === i}
                    onClick={() => goTo(i)}
                    className={`flex h-11 items-center justify-center rounded-lg transition-colors duration-300 ${
                      active === i ? "bg-nootr-black text-nootr-white" : "text-nootr-inkMuted"
                    }`}
                  >
                    <StepIcon index={i} size={22} />
                  </button>
                ))}
              </div>
              <ScaledMocks active={active} ready={seen} phone />
              <div className="mt-4 grid">
                {STEPS.map((s, i) => (
                  <div
                    key={s.tab}
                    aria-hidden={active !== i}
                    className={`transition-opacity duration-500 [grid-area:1/1] ${
                      active === i ? "opacity-100" : "pointer-events-none opacity-0"
                    }`}
                  >
                    <p className="num text-[10px] uppercase tracking-caps text-nootr-orangeDeep">
                      {String(i + 1).padStart(2, "0")} / {s.kicker}
                    </p>
                    <h3 className="mt-2 font-display text-xl leading-tight">{s.title}</h3>
                    <p className="mt-2 text-sm leading-relaxed text-nootr-inkMuted">{s.text}</p>
                    <div className="mt-3">
                      <CtaLink className="group inline-flex items-center gap-2 border-b border-nootr-orangeDeep/40 pb-1 text-sm font-semibold text-nootr-orangeDeep">
                        {s.link}
                        <span aria-hidden>→</span>
                      </CtaLink>
                    </div>
                  </div>
                ))}
              </div>
            </div>
            {STEPS.map((s, i) => (
              <div
                key={s.tab}
                data-step={i}
                ref={(el) => {
                  blocks.current[i] = el;
                }}
                className="h-[40vh] md:flex md:h-auto md:min-h-[72vh] md:flex-col md:justify-center md:py-10"
              >
                {/* Desktop: o texto de cada passo rola ao lado da imagem fixa. */}
                <div className="hidden md:block">
                  <div
                    className={`flex items-center gap-4 transition-colors duration-500 ${
                      active === i ? "text-nootr-orangeDeep" : "text-nootr-inkMuted"
                    }`}
                  >
                    <span className="font-display text-4xl leading-none">{String(i + 1).padStart(2, "0")}</span>
                    <span className="h-px w-14 bg-current opacity-40" />
                    <StepIcon index={i} />
                  </div>
                  <p
                    className={`num mt-6 text-[10px] uppercase tracking-caps transition-colors duration-500 ${
                      active === i ? "text-nootr-orangeDeep" : "text-nootr-inkMuted"
                    }`}
                  >
                    {s.kicker}
                  </p>
                  <h3
                    className={`mt-3 font-display text-3xl leading-tight transition-opacity duration-500 ${
                      active === i ? "opacity-100" : "opacity-35"
                    }`}
                  >
                    {s.title}
                  </h3>
                  <p
                    className={`mt-4 max-w-lg text-lg leading-relaxed text-nootr-inkMuted transition-opacity duration-500 ${
                      active === i ? "opacity-100" : "opacity-40"
                    }`}
                  >
                    {s.text}
                  </p>
                  <div className="mt-6">
                    <CtaLink className="group inline-flex items-center gap-2 border-b border-nootr-orangeDeep/40 pb-1 text-sm font-semibold text-nootr-orangeDeep transition-colors hover:border-nootr-orangeDeep">
                      {s.link}
                      <span aria-hidden className="transition-transform group-hover:translate-x-0.5">
                        →
                      </span>
                    </CtaLink>
                  </div>
                </div>
              </div>
            ))}
          </div>

          {/* Mockup fixo, troca conforme o passo ativo (só no desktop) */}
          <div className="hidden md:block">
            <div className="sticky top-24">
              <div className="mb-4 flex gap-1.5 rounded-xl bg-nootr-black/[0.06] p-1.5">
                {STEPS.map((s, i) => (
                  <button
                    key={s.tab}
                    type="button"
                    onClick={() => goTo(i)}
                    className={`flex flex-1 flex-col items-center gap-1.5 rounded-lg px-2 py-2.5 text-[11px] font-semibold transition-colors duration-300 ${
                      active === i
                        ? "bg-nootr-black text-nootr-white"
                        : "text-nootr-inkMuted hover:text-nootr-black"
                    }`}
                  >
                    <StepIcon index={i} size={20} />
                    {s.tab}
                  </button>
                ))}
              </div>
              <ScaledMocks active={active} ready={seen} />
              <div className="mt-4 h-px overflow-hidden bg-nootr-black/10">
                <div
                  className="h-full bg-nootr-orange transition-all duration-500"
                  style={{ width: `${((active + 1) / STEPS.length) * 100}%` }}
                />
              </div>
            </div>
          </div>
        </div>
      </div>
    </FullBleed>
  );
}
