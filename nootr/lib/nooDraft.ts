/**
 * Mensagem que a pessoa escreveu (ou gravou) na Homepage e que o chat do Noo
 * envia ao abrir. Fica só em memória: sobrevive à navegação dentro do app, não
 * vai pra URL nem pro armazenamento do navegador, e some se a página recarregar.
 */
export type NooDraft = { kind: "text"; text: string } | { kind: "audio"; blob: Blob };

let pending: NooDraft | null = null;

export function setNooDraft(draft: NooDraft) {
  pending = draft;
}

/** Entrega a mensagem pendente uma única vez. */
export function takeNooDraft(): NooDraft | null {
  const draft = pending;
  pending = null;
  return draft;
}
