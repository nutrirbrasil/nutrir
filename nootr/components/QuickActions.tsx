import Link from "next/link";
import { Icon, type IconName } from "@/components/Icon";

const actions: { href: string; tag: string; icon: IconName; title: string; desc: string }[] = [
  {
    href: "/substituir?acao=ate_different",
    tag: "Past",
    icon: "history",
    title: "Comeu algo diferente?",
    desc: "Registre o que comeu e ajustamos o resto do dia.",
  },
  {
    href: "/substituir?acao=will_eat_different",
    tag: "Future",
    icon: "calendar",
    title: "Vai comer algo diferente?",
    desc: "Planeje uma refeição fora do plano antes de comer.",
  },
  {
    href: "/substituir?acao=missing_food",
    tag: "Now",
    icon: "swap",
    title: "Alimento em falta?",
    desc: "Troque um alimento que não tem por outro equivalente.",
  },
];

/** As 3 funções manuais do Nootr (o Noo faz as três numa conversa só). */
export function QuickActions() {
  return (
    <div className="grid gap-3 sm:grid-cols-3 sm:gap-4">
      {actions.map((action) => (
        <Link
          key={action.href}
          href={action.href}
          className="group card card-hover relative flex items-start gap-4 overflow-hidden sm:flex-col sm:gap-5"
        >
          <span className="icon-badge shrink-0">
            <Icon name={action.icon} size={20} />
          </span>
          <div className="min-w-0 flex-1">
            <p className="num text-[10px] font-semibold uppercase tracking-caps text-nootr-orangeSoft">
              {action.tag}
            </p>
            <h3 className="mt-1 text-[15px] font-semibold text-nootr-white">{action.title}</h3>
            <p className="mt-1.5 text-sm leading-relaxed text-nootr-muted">{action.desc}</p>
          </div>
          <span
            aria-hidden
            className="absolute right-4 top-4 text-nootr-faint transition-all duration-200 group-hover:translate-x-0.5 group-hover:text-nootr-orangeSoft sm:static sm:self-end"
          >
            →
          </span>
        </Link>
      ))}
    </div>
  );
}
