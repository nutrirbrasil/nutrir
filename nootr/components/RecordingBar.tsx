import { Icon } from "@/components/Icon";

function formatTime(totalSeconds: number): string {
  const m = Math.floor(totalSeconds / 60);
  const s = totalSeconds % 60;
  return `${m}:${String(s).padStart(2, "0")}`;
}

/** Barra mostrada enquanto grava: descartar, cronômetro e enviar. */
export function RecordingBar({
  seconds,
  onCancel,
  onSend,
}: {
  seconds: number;
  onCancel: () => void;
  onSend: () => void;
}) {
  return (
    <div className="flex items-center gap-2">
      <button
        type="button"
        onClick={onCancel}
        aria-label="Cancelar gravação"
        title="Cancelar gravação"
        className="shrink-0 rounded-lg border border-nootr-line px-3 py-2.5 text-nootr-muted transition-colors hover:border-nootr-orange/50 hover:text-nootr-orangeSoft"
      >
        <Icon name="trash" size={18} />
      </button>
      <div className="input-field flex flex-1 items-center gap-2.5">
        <span className="h-2.5 w-2.5 shrink-0 animate-pulse rounded-full bg-nootr-orange" />
        <span className="text-sm text-nootr-white">Gravando áudio…</span>
        <span className="num ml-auto text-sm text-nootr-faint">{formatTime(seconds)}</span>
      </div>
      <button
        type="button"
        onClick={onSend}
        aria-label="Parar gravação e enviar"
        title="Parar e enviar"
        className="shrink-0 rounded-lg bg-nootr-orange px-3 py-2.5 text-nootr-white transition-colors hover:bg-nootr-orangeDeep"
      >
        <Icon name="mic" size={18} />
      </button>
    </div>
  );
}
