"use client";

import { useEffect, useRef, useState } from "react";

/**
 * Pergunta antes de a pessoa perder o que ainda não salvou. Pega qualquer link
 * (barra de baixo, menu, rodapé), os botões marcados com `data-leaves` (os que
 * descartam o rascunho sem sair da página), o "voltar" do navegador e o
 * fechamento da aba (neste último o aviso é o do próprio navegador).
 */
export function UnsavedChangesGuard({ when }: { when: boolean }) {
  // O que fazer se a pessoa confirmar a saída. Null = popup fechado.
  const [leave, setLeave] = useState<(() => void) | null>(null);
  const allow = useRef(false);

  useEffect(() => {
    if (!when) return;
    allow.current = false;

    function onClick(e: MouseEvent) {
      if (allow.current || e.metaKey || e.ctrlKey || e.shiftKey) return;
      const el = (e.target as Element).closest?.<HTMLElement>("a[href], [data-leaves]");
      if (!el || el.getAttribute("target") === "_blank") return;
      e.preventDefault();
      e.stopPropagation();
      setLeave(() => () => {
        allow.current = true;
        el.click();
        allow.current = false;
      });
    }

    function onBeforeUnload(e: BeforeUnloadEvent) {
      e.preventDefault();
      e.returnValue = "";
    }

    // Uma entrada extra no histórico segura o primeiro "voltar". O estado do
    // Next é copiado junto, senão ele recarrega a página ao voltar.
    function hold() {
      window.history.pushState({ ...window.history.state, nootrGuard: true }, "", window.location.href);
    }
    if (!window.history.state?.nootrGuard) hold();

    function onPopState() {
      if (allow.current) return;
      hold();
      setLeave(() => () => {
        allow.current = true;
        window.history.go(-2);
      });
    }

    document.addEventListener("click", onClick, true);
    window.addEventListener("beforeunload", onBeforeUnload);
    window.addEventListener("popstate", onPopState);
    return () => {
      document.removeEventListener("click", onClick, true);
      window.removeEventListener("beforeunload", onBeforeUnload);
      window.removeEventListener("popstate", onPopState);
    };
  }, [when]);

  if (!leave) return null;

  return (
    <div
      className="fixed inset-0 z-[200] flex items-center justify-center bg-black/75 p-5 backdrop-blur-sm"
      // Sem isso o clique no popup fecharia o menu de onde a saída partiu.
      onMouseDown={(e) => e.stopPropagation()}
      onKeyDown={(e) => e.key === "Escape" && setLeave(null)}
    >
      <div
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="unsaved-title"
        aria-describedby="unsaved-text"
        className="card rise-in w-full max-w-sm border border-nootr-orange/40"
      >
        <h2 id="unsaved-title" className="font-display text-xl text-nootr-white">
          Alterações não salvas
        </h2>
        <p id="unsaved-text" className="mt-2 text-sm text-nootr-muted">
          Você tem alterações não salvas. Sair mesmo assim?
        </p>
        <div className="mt-5 flex flex-col gap-2 sm:flex-row-reverse">
          <button type="button" autoFocus onClick={() => setLeave(null)} className="btn-primary sm:flex-1">
            Continuar editando
          </button>
          <button
            type="button"
            onClick={() => {
              setLeave(null);
              leave();
            }}
            className="btn-secondary sm:flex-1"
          >
            Sair sem salvar
          </button>
        </div>
      </div>
    </div>
  );
}
