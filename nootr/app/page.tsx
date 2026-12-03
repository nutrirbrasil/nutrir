import { Hero } from "@/components/home/Hero";
import { Marquee } from "@/components/home/Marquee";
import { Showcase } from "@/components/home/Showcase";
import { Stats } from "@/components/home/Stats";
import { NooDemo } from "@/components/home/NooDemo";
import { Pricing } from "@/components/home/Pricing";
import { Faq } from "@/components/home/Faq";
import { FinalCta } from "@/components/home/FinalCta";
import { FullBleed } from "@/components/home/FullBleed";
import { pageMetadata } from "@/lib/seo";

export const metadata = pageMetadata("/");

/* Home no estilo produto em movimento: herói com o Noo digitando, faixas de
   situações, vitrine que troca ao rolar, números que contam, preços e FAQ.
   Todo movimento está ligado a um dado ou a uma ação do produto, e tudo
   respeita prefers-reduced-motion (ver globals.css, bloco home-*). */
export default function HomePage() {
  return (
    <div className="-mb-10">
      <Hero />
      <Marquee />
      <Showcase />
      <Stats />
      <NooDemo />
      <Pricing />
      <FullBleed className="bg-nootr-black">
        <div className="mx-auto max-w-5xl px-5 py-20 sm:py-28">
          <Faq />
        </div>
      </FullBleed>
      <FinalCta />
    </div>
  );
}
