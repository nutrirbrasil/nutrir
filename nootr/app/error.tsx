"use client";

import { useEffect } from "react";
import Image from "next/image";

/** O que a pessoa vê se uma tela quebrar, no lugar do aviso cru do navegador.
 * (O balão vermelho "1 error" é outra coisa: só existe no modo de desenvolvimento.) */
export default function ErrorPage({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <div role="alert" className="flex min-h-[55vh] flex-col items-center justify-center text-center">
      <Image src="/logo.png" alt="" width={64} height={64} className="h-16 w-16 rounded-2xl" />
      <h1 className="mt-5 font-display text-2xl text-nootr-white">Algo deu errado nesta tela</h1>
      <p className="mt-2 max-w-xs text-sm text-nootr-muted">
        Tente de novo. Se continuar, escreva para a gente em &ldquo;Fale com a gente&rdquo;.
      </p>
      <div className="mt-6 flex flex-wrap justify-center gap-2">
        <button type="button" onClick={reset} className="btn-primary">
          Tentar de novo
        </button>
        {/* Navegação "dura" de propósito: recarrega o app do zero. */}
        <a href="/" className="btn-secondary">
          Voltar ao início
        </a>
      </div>
    </div>
  );
}
