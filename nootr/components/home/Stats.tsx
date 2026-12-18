"use client";

import { FullBleed } from "./FullBleed";
import { CountUp } from "./CountUp";
import { useInView } from "./useInView";
import { NumbersTexture } from "./NumbersTexture";

/* Os números dos blocos pequenos são fatos do produto (base TACO, tolerância do
   motor, modos de registro). O gráfico é um exemplo ilustrativo, e diz isso. */

const TILES = [
  {
    value: 1150, suffix: "", prefix: "+", label: "alimentos oficiais",
    note: "Base de dados grande de tabelas oficiais, além de alimentos e receitas de usuários reais.",
  },
  {
    value: 4, suffix: "", label: "metas ajustáveis",
    note: "Você define suas próprias metas diárias de calorias, proteína, carboidrato e gordura.",
  },
  {
    value: 1, suffix: "%", label: "de tolerância",
    note: "Tolerância máxima de 1% na meta estabelecida, sempre que houver margem para ajustes.",
  },
  {
    value: 3, suffix: "", accent: "+1", label: "funções essenciais",
    note: "3 modos manuais + Noo, seu companheiro de dieta que engloba as 3 funções em um só lugar.",
  },
];

/* "O Nootr é único e individualizado": o caminho que a pessoa percorre pra o
   Nootr trabalhar com os dados dela. */
const JOURNEY = [
  { text: "Defina suas metas e dados pessoais" },
  { text: "Defina suas preferências, alimentos do dia a dia, intolerâncias, alergias, aversões..." },
  { text: "Adicione observações e detalhes pessoais para melhorar as escolhas nas trocas da IA." },
  { text: "Crie seus próprios alimentos e receitas personalizadas e salve para que a IA possa usar." },
];

function JourneyIcon({ index }: { index: number }) {
  const common = { width: 22, height: 22, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 1.6, strokeLinecap: "round" as const, strokeLinejoin: "round" as const, "aria-hidden": true };
  if (index === 0) {
    // alvo: metas e dados pessoais
    return (
      <svg {...common}>
        <circle cx="12" cy="12" r="9" />
        <circle cx="12" cy="12" r="5" />
        <circle cx="12" cy="12" r="1.2" />
      </svg>
    );
  }
  if (index === 1) {
    // coração: preferências, alergias, aversões
    return (
      <svg {...common}>
        <path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z" />
      </svg>
    );
  }
  if (index === 2) {
    // bloco de notas: observações e detalhes pessoais
    return (
      <svg {...common}>
        <path d="M6 3h9l4 4v14H6z" />
        <path d="M14 3v5h5M9 13h7M9 17h5" />
      </svg>
    );
  }
  // prato com talheres: alimentos e receitas próprios
  return (
    <svg {...common}>
      <path d="M7 3v8M5 3v5a2 2 0 0 0 4 0V3M7 11v10" />
      <path d="M17 3c-2 1.5-3 4-3 7h3v11" />
    </svg>
  );
}

/** Caminho em 4 passos: a linha se desenha e cada ícone acende em sequência
 * quando a seção aparece. */
function Journey() {
  const [ref, seen] = useInView<HTMLDivElement>(0.35);
  const step = 450; // ms entre um passo e o próximo
  // o véu desfocado (before:) apaga de leve os números do fundo atrás deste bloco
  return (
    <div
      ref={ref}
      className="relative isolate mt-16 before:absolute before:-inset-x-6 before:-inset-y-8 before:-z-10 before:rounded-[3rem] before:bg-nootr-coal/95 before:blur-xl before:content-[''] sm:mt-20"
    >
      <h3 className="text-center font-display text-2xl leading-tight text-nootr-white sm:text-3xl">
        O Nootr é único e <span className="italic text-nootr-orangeSoft">individualizado</span>
      </h3>
      <ol className="relative mt-10 grid gap-8 md:grid-cols-4 md:gap-6">
        {/* linha do caminho: horizontal no desktop, vertical no celular */}
        <span aria-hidden className="absolute left-6 top-6 bottom-6 w-px bg-nootr-line md:hidden" />
        <span aria-hidden className="absolute left-[12.5%] right-[12.5%] top-6 hidden h-px bg-nootr-line md:block" />
        <span
          aria-hidden
          className="absolute left-6 top-6 bottom-6 w-px origin-top bg-nootr-orange transition-transform ease-linear motion-reduce:transition-none md:hidden"
          style={{ transform: seen ? "scaleY(1)" : "scaleY(0)", transitionDuration: `${step * 3}ms` }}
        />
        <span
          aria-hidden
          className="absolute left-[12.5%] right-[12.5%] top-6 hidden h-px origin-left bg-nootr-orange transition-transform ease-linear motion-reduce:transition-none md:block"
          style={{ transform: seen ? "scaleX(1)" : "scaleX(0)", transitionDuration: `${step * 3}ms` }}
        />
        {JOURNEY.map((item, i) => (
          <li key={i} className="relative flex gap-4 md:flex-col md:items-center md:gap-4 md:text-center">
            <span
              className={`relative z-10 flex h-12 w-12 shrink-0 items-center justify-center rounded-full border transition-colors duration-500 motion-reduce:transition-none ${
                seen ? "border-nootr-orange bg-nootr-orange text-nootr-white" : "border-nootr-line bg-nootr-coal text-nootr-faint"
              }`}
              style={{ transitionDelay: seen ? `${i * step}ms` : "0ms" }}
            >
              <JourneyIcon index={i} />
            </span>
            <p
              className={`text-sm leading-relaxed transition-opacity duration-500 motion-reduce:transition-none md:max-w-[15rem] ${
                seen ? "text-nootr-white/90 opacity-100" : "text-nootr-muted opacity-40"
              }`}
              style={{ transitionDelay: seen ? `${i * step}ms` : "0ms" }}
            >
              {item.text}
            </p>
          </li>
        ))}
      </ol>
    </div>
  );
}

type BarRow = { label: string; pct: number; tone: "meta" | "muted" | "brand"; display?: string };

const CHART: { metric: string; rows: BarRow[] }[] = [
  {
    metric: "Calorias do dia",
    rows: [
      { label: "Meta", pct: 100, tone: "meta" },
      { label: "Sem ajuste", pct: 112, tone: "muted" },
      { label: "Com o Nootr", pct: 100, tone: "brand", display: "99% a 101%" },
    ],
  },
  {
    metric: "Proteína do dia",
    rows: [
      { label: "Meta", pct: 100, tone: "meta" },
      { label: "Sem ajuste", pct: 77, tone: "muted" },
      { label: "Com o Nootr", pct: 99, tone: "brand", display: "99% a 101%" },
    ],
  },
];

const TONE: Record<BarRow["tone"], string> = {
  meta: "border border-nootr-faint/60 bg-transparent",
  muted: "bg-nootr-faint",
  brand: "bg-nootr-orangeSoft",
};

// Escala do gráfico: 120% é a largura total da trilha.
const SCALE = 120;

function Chart() {
  const [ref, seen] = useInView<HTMLDivElement>(0.35);
  return (
    <div ref={ref} className="card h-full">
      <p className="num text-[10px] uppercase tracking-caps text-nootr-orangeSoft">Exemplo: o jantar virou pizza</p>
      <h3 className="mt-3 font-display text-2xl leading-tight text-nootr-white sm:text-3xl">
        O dia continua batendo a meta
      </h3>
      <div className="mt-8 space-y-8">
        {CHART.map((g) => (
          <div key={g.metric}>
            <p className="num text-[10px] uppercase tracking-caps text-nootr-muted">{g.metric}</p>
            <div className="mt-3 space-y-2.5">
              {g.rows.map((r, i) => (
                <div key={r.label} className="flex items-center gap-3">
                  <span className="w-24 shrink-0 text-xs text-nootr-muted">{r.label}</span>
                  <div className="relative h-3 flex-1 rounded-sm bg-nootr-line/40">
                    <div
                      className={`h-full rounded-sm transition-[width] duration-[1200ms] ease-out ${TONE[r.tone]}`}
                      style={{
                        width: seen ? `${(r.pct / SCALE) * 100}%` : "0%",
                        transitionDelay: `${i * 140}ms`,
                      }}
                    />
                    <div
                      className="absolute -bottom-1 -top-1 w-px bg-nootr-white/40"
                      style={{ left: `${(100 / SCALE) * 100}%` }}
                    />
                  </div>
                  <span className="num w-[5.5rem] shrink-0 text-right text-xs">
                    {r.display ? (
                      <span className={`transition-opacity duration-700 ${seen ? "opacity-100" : "opacity-0"}`}>
                        {r.display}
                      </span>
                    ) : (
                      <CountUp to={r.pct} play={seen} duration={1200} suffix="%" />
                    )}
                  </span>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function Tile({ tile, i }: { tile: (typeof TILES)[number]; i: number }) {
  const [ref, seen] = useInView<HTMLDivElement>(0.5);
  return (
    <div ref={ref} className="card">
      <p className="font-display text-4xl leading-none text-nootr-white">
        <CountUp
          to={tile.value}
          play={seen}
          duration={1000 + i * 150}
          prefix={tile.prefix ?? ""}
          suffix={tile.suffix}
        />
        {/* O "+1" é o Noo, por isso a cor de marca dele (laranja). */}
        {tile.accent && <span className="text-nootr-orange">{tile.accent}</span>}
      </p>
      <p className="mt-2 text-sm font-semibold text-nootr-white">{tile.label}</p>
      <p className="mt-5 text-xs leading-relaxed text-nootr-muted">{tile.note}</p>
    </div>
  );
}

export function Stats() {
  return (
    <FullBleed className="overflow-clip bg-nootr-coal">
      <NumbersTexture rows={72} mask="radial-gradient(ellipse 560px 250px at max(min(50%, 356px), calc(50% - 156px)) 210px, transparent 55%, #000 100%)" />
      <div className="h-px w-full bg-gradient-to-r from-transparent via-nootr-orange to-transparent" />
      <div className="relative mx-auto max-w-5xl px-5 py-20 sm:py-28">
        <p className="num text-[10px] uppercase tracking-caps text-nootr-orangeSoft">Como funcionam os cálculos?</p>
        <h2 className="mt-3 max-w-2xl text-balance font-display text-3xl leading-[1.1] text-nootr-white sm:text-4xl">
          Contas exatas, zero palpites de <span className="text-nootr-orange">IA</span>.
        </h2>
        <p className="mt-5 max-w-2xl text-[15px] leading-relaxed text-nootr-muted">
          O ajuste do dia é calculado a partir de tabelas oficiais de composição de alimentos seguindo
          suas preferências, alergias, intolerâncias...
          <br />
          A IA entende e traduz o que você enviou, e o resto fica por conta da estrutura matemática do
          Nootr, totalmente relacionada com as tabelas e informações individuais salvas.
        </p>
        <div className="mt-12 grid gap-4 lg:grid-cols-[1.15fr_1fr]">
          <Chart />
          <div className="grid grid-cols-2 gap-4">
            {TILES.map((t, i) => (
              <Tile key={t.label} tile={t} i={i} />
            ))}
          </div>
        </div>
        <Journey />
      </div>
    </FullBleed>
  );
}
