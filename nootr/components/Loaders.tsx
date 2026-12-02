import Image from "next/image";

/** O que cada tela diz enquanto carrega. A aba do Noo tem o loader dela. */
export const LOADING = {
  geral: "Só um momento.",
  inicio: "Carregando dados mais recentes.",
  dieta: "Aguarde um momento, estamos carregando sua dieta.",
  perfil: "Carregando seu perfil.",
  preferencias: "Carregando suas preferências.",
  plano: "Carregando sua assinatura.",
  configuracoes: "Carregando suas configurações.",
  receitas: "Buscando suas receitas.",
  alimentos: "Buscando seus alimentos.",
  nootricionista: "Carregando sua parceria com a nutricionista.",
  aprovar: "Carregando a fila de revisão.",
  onboarding: "Preparando seus primeiros passos.",
  login: "Levando você para o login.",
} as const;

/** O ícone do Nootr e o que está vindo. `compact`: dentro de uma seção da página. */
export function NootrLoader({ message, compact = false }: { message: string; compact?: boolean }) {
  return (
    <div
      role="status"
      className={`flex flex-col items-center justify-center text-center ${compact ? "gap-3 py-10" : "min-h-[60vh] gap-5"}`}
    >
      <Image
        src="/logo.png"
        alt=""
        width={72}
        height={72}
        priority
        className={`rounded-2xl motion-safe:animate-pulse ${compact ? "h-11 w-11" : "h-[72px] w-[72px]"}`}
      />
      <p className="max-w-xs text-sm leading-relaxed text-nootr-muted">{message}</p>
    </div>
  );
}

/** Espera da aba do Noo, como se ele estivesse falando com a pessoa. */
export function NooLoader() {
  return (
    <div role="status" className="flex min-h-[60vh] items-center justify-center">
      <div className="rise-in flex items-end gap-3">
        <Image src="/noo-icon.png" alt="Noo" width={64} height={64} priority className="shrink-0" />
        <div className="mb-2 max-w-[16rem] rounded-2xl rounded-bl-sm bg-nootr-card px-4 py-3">
          <p className="text-sm leading-relaxed text-nootr-white">
            Só um momento, estou carregando nossas conversas.
          </p>
          <span aria-hidden className="mt-2 flex gap-1.5 text-nootr-orangeSoft">
            {[0, 150, 300].map((delay) => (
              <span
                key={delay}
                className="h-1.5 w-1.5 rounded-full bg-current motion-safe:animate-pulse"
                style={{ animationDelay: `${delay}ms` }}
              />
            ))}
          </span>
        </div>
      </div>
    </div>
  );
}
