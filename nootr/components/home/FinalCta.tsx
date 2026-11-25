import { FullBleed } from "./FullBleed";
import { CtaLink } from "./CtaLink";
import { Reveal } from "./Reveal";

export function FinalCta() {
  return (
    <FullBleed className="overflow-hidden border-t border-nootr-line bg-nootr-black">
      <div className="relative mx-auto max-w-5xl px-5 py-24 text-center sm:py-32">
        <Reveal>
          <p className="num text-[10px] uppercase tracking-caps text-nootr-orangeSoft">Nootr | Dieta Adaptativa</p>
          <h2 className="mx-auto mt-4 max-w-3xl font-display text-5xl leading-[1.04] text-nootr-white sm:text-6xl">
            O próximo imprevisto vai acontecer.
            <br />
            <span className="italic text-nootr-orangeSoft">Dessa vez, sua dieta sobrevive.</span>
          </h2>
          <p className="mx-auto mt-6 max-w-md text-[15px] leading-relaxed text-nootr-muted">
            Sem mais cálculos o tempo todo, deixe os ajustes do dia a dia com o Nootr.
          </p>
          <div className="mt-10">
            <CtaLink className="btn-primary px-9 py-4 text-base">
              Criar minha conta <span aria-hidden>→</span>
            </CtaLink>
          </div>
          <p className="mt-5 text-xs text-nootr-faint">
            Por menos de R$0,67 por dia você aumenta muito as chances da sua dieta dar certo dessa vez.
          </p>
        </Reveal>
      </div>
    </FullBleed>
  );
}
