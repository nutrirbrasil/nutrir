"use client";

import { useState, type FormEvent } from "react";
import { nootrApi } from "@/lib/api";
import { FEEDBACK_LABELS, type FeedbackKind } from "@/lib/types";

const MAX = 2000;

const PLACEHOLDERS: Record<FeedbackKind, string> = {
  sugestao: "O que deixaria o Nootr melhor para você?",
  problema: "Em qual tela aconteceu e o que você esperava?",
  elogio: "Do que você gostou?",
};

/** Feedback enviado de dentro do app. Chega para o admin em /aprovar. */
export function FeedbackForm({ token }: { token: string }) {
  const [kind, setKind] = useState<FeedbackKind>("sugestao");
  const [message, setMessage] = useState("");
  const [sending, setSending] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    setSending(true);
    setError("");
    try {
      await nootrApi.sendFeedback(token, { kind, message: message.trim() });
      setMessage("");
      setSent(true);
    } catch (err) {
      // TypeError: o navegador nem conseguiu falar com o servidor.
      setError(
        err instanceof Error && !(err instanceof TypeError)
          ? err.message
          : "Não deu para enviar agora. Confira sua internet e tente de novo."
      );
    } finally {
      setSending(false);
    }
  }

  if (sent) {
    return (
      <div role="status" className="rise-in">
        <p className="text-sm text-nootr-white">Feedback enviado. Obrigado por contar para a gente.</p>
        <button type="button" onClick={() => setSent(false)} className="btn-secondary mt-4 px-5">
          Enviar outro
        </button>
      </div>
    );
  }

  return (
    <form onSubmit={submit}>
      <div role="group" aria-label="Tipo de feedback" className="flex flex-wrap gap-2">
        {(Object.keys(FEEDBACK_LABELS) as FeedbackKind[]).map((id) => (
          <button
            key={id}
            type="button"
            aria-pressed={kind === id}
            onClick={() => setKind(id)}
            className={`chip ${kind === id ? "chip-active" : ""}`}
          >
            {FEEDBACK_LABELS[id]}
          </button>
        ))}
      </div>
      <textarea
        value={message}
        onChange={(e) => setMessage(e.target.value)}
        maxLength={MAX}
        rows={5}
        aria-label="Sua mensagem"
        placeholder={PLACEHOLDERS[kind]}
        className="input-field mt-3 resize-y"
      />
      <p className="num mt-1.5 text-right text-[11px] text-nootr-faint">
        {message.length}/{MAX}
      </p>
      {error && (
        <p role="alert" className="mt-1 text-sm text-nootr-orangeSoft">
          {error}
        </p>
      )}
      <button type="submit" disabled={sending || message.trim().length < 3} className="btn-primary mt-3 px-5">
        {sending ? "Enviando…" : "Enviar feedback"}
      </button>
    </form>
  );
}
