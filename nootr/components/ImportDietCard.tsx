import { Icon, type IconName } from "@/components/Icon";

const ACCEPT =
  ".pdf,.docx,.xlsx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";

// O que a leitura do documento traz pra dentro do app.
const READS: { icon: IconName; title: string; text: string }[] = [
  { icon: "chef", title: "Refeições", text: "Montadas do jeito que estão no plano." },
  { icon: "shield", title: "Alergias e gostos", text: "Guardados no seu perfil." },
  { icon: "swap", title: "Substituições", text: "As que a nutricionista já sugeriu." },
];

const FORMATS = ["PDF", "Word", "Excel"];

/** Cartão de importar a dieta de um arquivo (em /dieta). */
export function ImportDietCard({
  file,
  importing,
  note,
  onFileChange,
  onImport,
}: {
  file: File | null;
  importing: boolean;
  note: string;
  onFileChange: (file: File | null) => void;
  onImport: () => void;
}) {
  return (
    <section className="card mt-5 overflow-hidden !rounded-2xl !p-0">
      <header className="border-b border-nootr-line px-5 py-4 sm:px-8 sm:py-5">
        <h2 className="font-display text-2xl leading-tight text-nootr-white">Importar dieta</h2>
        <p className="mt-1.5 text-sm leading-relaxed text-nootr-muted">
          Envie o arquivo da dieta montada pela nutricionista e a IA lê o documento por você.
        </p>
      </header>

      <div className="px-5 py-6 sm:px-8 sm:py-8">
        <ul className="grid gap-4 sm:grid-cols-3">
          {READS.map((item) => (
            <li key={item.title} className="flex gap-3">
              <Icon name={item.icon} size={26} className="mt-0.5 shrink-0 text-nootr-orange" />
              <div>
                <p className="text-sm font-semibold text-nootr-white">{item.title}</p>
                <p className="mt-0.5 text-xs leading-relaxed text-nootr-muted">{item.text}</p>
              </div>
            </li>
          ))}
        </ul>

        <label
          className={`mt-6 flex cursor-pointer flex-col items-center gap-3 rounded-2xl border px-5 py-8 text-center transition-colors focus-within:ring-2 focus-within:ring-nootr-orangeSoft sm:py-10 ${
            file
              ? "border-nootr-orange bg-nootr-ember/30"
              : "border-dashed border-nootr-orange/40 bg-nootr-black/50 hover:border-nootr-orange hover:bg-nootr-ember/20"
          }`}
        >
          {/* sr-only, não hidden: assim dá pra chegar nele pelo teclado. */}
          <input
            type="file"
            accept={ACCEPT}
            className="sr-only"
            disabled={importing}
            onChange={(e) => onFileChange(e.target.files?.[0] ?? null)}
          />
          <span className="flex h-14 w-14 items-center justify-center rounded-2xl bg-nootr-orange text-nootr-white">
            <Icon name={file ? "check" : "upload"} size={28} />
          </span>
          <span className="max-w-full break-all text-sm font-semibold text-nootr-white sm:text-base">
            {file ? file.name : "Escolher arquivo"}
          </span>
          {file ? (
            <span className="text-xs text-nootr-orangeSoft">Trocar arquivo</span>
          ) : (
            <span className="flex flex-wrap items-center justify-center gap-2">
              {FORMATS.map((format) => (
                <span key={format} className="num rounded-md border border-nootr-line px-2 py-0.5 text-[11px] !text-nootr-muted">
                  {format}
                </span>
              ))}
              <span className="text-xs text-nootr-faint">até 15MB</span>
            </span>
          )}
        </label>

        {note && (
          <p role="status" className="mt-4 text-sm text-nootr-gold">
            {note}
          </p>
        )}

        <button
          type="button"
          onClick={onImport}
          disabled={importing || !file}
          className="btn-primary mt-6 w-full py-3 sm:w-auto sm:px-8"
        >
          {importing ? "Lendo o documento…" : "Importar e salvar"}
        </button>
      </div>

      <p className="border-t border-nootr-line px-5 py-4 text-xs text-nootr-faint sm:px-8">
        Até 3 importações por dia.
      </p>
    </section>
  );
}
