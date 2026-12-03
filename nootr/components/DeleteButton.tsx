import { Icon } from "@/components/Icon";

/** Lixeira vermelha das listas (receitas, alimentos). */
export function DeleteButton({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={label}
      title={label}
      className="tap rounded-md p-1.5 text-red-500 transition-colors hover:bg-red-500/10 hover:text-red-400"
    >
      <Icon name="trash" size={18} />
    </button>
  );
}
