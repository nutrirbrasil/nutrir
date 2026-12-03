import { FullBleed } from "./FullBleed";

const SITUATIONS = [
  "Jantar fora",
  "Churrasco de domingo",
  "Aniversário",
  "Happy hour",
  "Pizza na sexta",
  "Rodízio",
  "Viagem de trabalho",
  "Almoço de família",
  "Refeição livre",
  "Sobremesa que não estava no plano",
];

const PROBLEMS = [
  "Acabou o frango",
  "Só tem banana em casa",
  "Esqueci a marmita",
  "Pulei o lanche",
  "Comi a mais no almoço",
  "Sobrou comida da festa",
  "Fome fora de hora",
  "Sem o pão do café",
  "Mercado fechado",
  "Troquei o arroz",
];

const TONES = {
  orange: "border-nootr-orange bg-nootr-orange text-nootr-white",
  white: "border-nootr-white bg-nootr-white text-nootr-black",
};

function Row({
  items, tone, reverse = false,
}: { items: string[]; tone: keyof typeof TONES; reverse?: boolean }) {
  return (
    <div className="home-marquee-row">
      <div className={`home-marquee-track ${reverse ? "home-marquee-reverse" : ""}`}>
        {[...items, ...items].map((item, i) => (
          <span
            key={i}
            aria-hidden={i >= items.length}
            className={`whitespace-nowrap rounded-full border px-5 py-2.5 text-sm font-medium ${TONES[tone]}`}
          >
            {item}
          </span>
        ))}
      </div>
    </div>
  );
}

export function Marquee() {
  return (
    <FullBleed className="bg-nootr-black py-14">
      <div className="mx-auto max-w-5xl px-5 text-center">
        <p className="num text-[10px] uppercase tracking-caps text-nootr-orangeSoft">
          Nootr · imprevistos do dia a dia
        </p>
        <h2 className="mx-auto mt-3 max-w-2xl font-display text-3xl leading-tight text-nootr-white sm:text-4xl">
          Nenhuma dieta quebra na segunda de manhã. Ela quebra nos <span className="italic text-nootr-orangeSoft">imprevistos</span>.
        </h2>
        <p className="mx-auto mt-4 max-w-xl text-sm leading-relaxed text-nootr-muted">
          O Nootr se adapta a sua rotina, seja qual for o imprevisto, e recalcula o resto do dia em
          segundos.
        </p>
      </div>
      <div className="mt-10 space-y-3">
        <Row items={SITUATIONS} tone="orange" />
        <Row items={PROBLEMS} tone="white" reverse />
      </div>
    </FullBleed>
  );
}
