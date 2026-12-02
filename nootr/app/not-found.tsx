import Image from "next/image";
import Link from "next/link";

export const metadata = { title: "Página não encontrada" };

/** Endereço que não existe, no idioma e no visual do Nootr. */
export default function NotFound() {
  return (
    <div className="flex min-h-[55vh] flex-col items-center justify-center text-center">
      <Image src="/logo.png" alt="" width={64} height={64} className="h-16 w-16 rounded-2xl" />
      <h1 className="mt-5 font-display text-2xl text-nootr-white">Página não encontrada</h1>
      <p className="mt-2 max-w-xs text-sm text-nootr-muted">
        O endereço pode ter mudado ou sido digitado errado.
      </p>
      <Link href="/" className="btn-primary mt-6">
        Voltar ao início
      </Link>
    </div>
  );
}
