import Link from "next/link";
import { Icon, type IconName } from "@/components/Icon";
import type { SubstitutionAction } from "@/lib/types";

const actions: { id: SubstitutionAction; tag: string; icon: IconName; title: string; desc: string }[] = [
  {
    id: "ate_different",
    tag: "Past",
    icon: "history",
    title: "Comeu algo diferente?",
    desc: "Registre o que comeu e ajustamos o resto do dia.",
  },
  {
    id: "will_eat_different",
    tag: "Future",
    icon: "calendar",
    title: "Vai comer algo diferente?",
    desc: "Planeje uma refeição fora do plano antes de comer.",
  },
  {
    id: "missing_food",
    tag: "Now",
    icon: "swap",
    title: "Alimento em falta?",
    desc: "Troque um alimento que não tem por outro equivalente.",
  },
];

const CARD = "card card-hover flex h-full w-full flex-col items-center text-center";

/**
 * As 3 funções manuais do Nootr (o Noo faz as três numa conversa só), iguais na
 * Homepage e na página do Noo. Com `onSelect` a escolha acontece ali mesmo; sem
 * ele, cada cartão leva para a página do Noo já na função escolhida.
 */
export function QuickActions({ onSelect }: { onSelect?: (action: SubstitutionAction) => void }) {
  return (
    <div className="grid gap-3 sm:grid-cols-3 sm:gap-4">
      {actions.map((action) => {
        const content = (
          <>
            <span className="icon-plain">
              <Icon name={action.icon} size={36} />
            </span>
            <span className="num mt-4 text-[10px] font-semibold uppercase tracking-caps text-nootr-orangeSoft">
              {action.tag}
            </span>
            <span className="mt-1 text-[15px] font-semibold text-nootr-white">{action.title}</span>
            <span className="mt-1.5 text-sm leading-relaxed text-nootr-muted">{action.desc}</span>
          </>
        );
        return onSelect ? (
          <button key={action.id} type="button" onClick={() => onSelect(action.id)} className={CARD}>
            {content}
          </button>
        ) : (
          <Link key={action.id} href={`/substituir?acao=${action.id}`} className={CARD}>
            {content}
          </Link>
        );
      })}
    </div>
  );
}
