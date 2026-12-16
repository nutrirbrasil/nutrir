import Link from "next/link";
import { Icon, type IconName } from "@/components/Icon";
import { DIET_DISCLAIMER, GENERATE_DIET_STEPS, GENERATE_DIET_WARNING, NOOTRICIONISTA_PATH } from "@/lib/plan";

// Na mesma ordem de GENERATE_DIET_STEPS: montar, revisar, receber.
const STEP_ICONS: IconName[] = ["sparkle", "shield", "gift"];

// A primeira frase do aviso é o que não pode passar batido: vira o título dele.
const SPLIT = GENERATE_DIET_WARNING.indexOf(". ") + 1;
const WARNING_LEAD = GENERATE_DIET_WARNING.slice(0, SPLIT);
const WARNING_REST = GENERATE_DIET_WARNING.slice(SPLIT).trim();

/**
 * Cartão da dieta gerada pelo Nootr (em /dieta): o caminho em três passos, o
 * aviso de que vale uma vez só e o botão.
 */
export function GenerateDietCard({
  used,
  hasTarget,
  generating,
  message,
  onGenerate,
}: {
  used: boolean;
  hasTarget: boolean;
  generating: boolean;
  message: string;
  onGenerate: () => void;
}) {
  return (
    <section className="card mt-5 overflow-hidden !rounded-2xl !p-0">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-nootr-line px-5 py-4 sm:px-8 sm:py-5">
        <h2 className="font-display text-2xl leading-tight text-nootr-white">Gerar dieta</h2>
        <span className="num rounded-full border border-nootr-orange/40 px-3 py-1 text-[11px] !text-nootr-orangeSoft">
          Receba em até 24h
        </span>
      </header>

      {used ? (
        <p className="px-5 py-6 text-sm text-nootr-muted sm:px-8">
          Você já utilizou sua geração gratuita de dieta, esse recurso vale uma única vez por conta.
        </p>
      ) : (
        <div className="px-5 py-6 sm:px-8 sm:py-8">
          {/* No celular o caminho desce; no computador segue para o lado. */}
          <ol className="grid sm:grid-cols-3 sm:gap-6">
            {GENERATE_DIET_STEPS.map((step, i) => {
              const last = i === GENERATE_DIET_STEPS.length - 1;
              return (
                <li key={step} className="relative flex gap-4 pb-6 last:pb-0 sm:block sm:pb-0">
                  {!last && (
                    <span
                      aria-hidden
                      className="absolute bottom-1 left-[21px] top-12 w-px bg-gradient-to-b from-nootr-orange/60 to-nootr-line sm:bottom-auto sm:left-14 sm:right-[-12px] sm:top-[21px] sm:h-px sm:w-auto sm:bg-gradient-to-r"
                    />
                  )}
                  <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full border border-nootr-orange/40 bg-nootr-ember/40 text-nootr-orange">
                    <Icon name={STEP_ICONS[i]} size={22} />
                  </span>
                  <div className="sm:mt-4">
                    <p className="num text-[11px] !text-nootr-faint">Passo {i + 1}</p>
                    <p className="mt-1 text-sm leading-relaxed text-nootr-muted">{step}</p>
                  </div>
                </li>
              );
            })}
          </ol>

          <div className="mt-8 rounded-xl border border-nootr-orange/30 bg-nootr-ember/25 px-4 py-4 sm:px-5">
            <p className="text-sm font-semibold text-nootr-white">{WARNING_LEAD}</p>
            <p className="mt-1 text-sm leading-relaxed text-nootr-muted">{WARNING_REST}</p>
          </div>

          <div className="mt-6">
            {!hasTarget && (
              <p className="mb-3 text-sm text-nootr-orangeSoft">
                Defina sua meta calórica em{" "}
                <Link href="/perfil" className="underline">
                  Perfil
                </Link>{" "}
                antes de gerar.
              </p>
            )}
            {message && (
              <p role="status" className="mb-3 text-sm text-nootr-gold">
                {message}
              </p>
            )}
            <button
              type="button"
              onClick={onGenerate}
              disabled={generating || !hasTarget}
              className="btn-primary w-full py-3 sm:w-auto sm:px-8"
            >
              {generating ? "Enviando…" : "Gerar minha dieta"}
            </button>
          </div>
        </div>
      )}

      {!used && (
        <p className="border-t border-nootr-line px-5 py-4 text-xs leading-relaxed text-nootr-faint sm:px-8">
          {DIET_DISCLAIMER} Se você quiser um acompanhamento nutricional e um desconto exclusivo para
          assinantes do Nootr, acesse{" "}
          <Link
            href={NOOTRICIONISTA_PATH}
            className="text-nootr-orangeSoft underline decoration-nootr-orange/50 hover:text-nootr-white"
          >
            Nootricionista
          </Link>
          .
        </p>
      )}
    </section>
  );
}
