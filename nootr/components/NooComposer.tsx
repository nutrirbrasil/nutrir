"use client";

import { useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Icon } from "@/components/Icon";
import { RecordingBar } from "@/components/RecordingBar";
import { useVoiceRecorder } from "@/components/useVoiceRecorder";
import { setNooDraft, type NooDraft } from "@/lib/nooDraft";
import type { NooConversation } from "@/lib/types";

/** Falar com o Noo direto da Homepage: escreve (ou grava) e o chat
 * abre já enviando. `conversation` null = ainda não carregou ou falhou, aí o
 * campo segue valendo e o próprio chat aplica o limite do dia. */
export function NooComposer({ conversation }: { conversation: NooConversation | null }) {
  const router = useRouter();
  const [text, setText] = useState("");
  const [error, setError] = useState("");

  function openChat(draft: NooDraft) {
    setNooDraft(draft);
    router.push("/substituir");
  }

  const recorder = useVoiceRecorder({
    onAudio: (blob) => openChat({ kind: "audio", blob }),
    onError: setError,
  });

  const outOfMessages = conversation !== null && conversation.remaining <= 0;

  function submit() {
    const trimmed = text.trim();
    if (trimmed) openChat({ kind: "text", text: trimmed });
  }

  return (
    <section
      aria-label="Fale com o Noo"
      className="card card-sheen relative overflow-hidden border border-nootr-orange/40 bg-gradient-to-br from-nootr-ember to-nootr-card"
    >
      <span
        aria-hidden
        className="pointer-events-none absolute -right-16 -top-16 h-56 w-56 rounded-full bg-nootr-orange/20 blur-3xl"
      />
      <div className="relative flex items-center gap-3">
        <Image src="/noo-icon.png" alt="" width={48} height={48} className="shrink-0" />
        <div className="min-w-0 flex-1">
          <h2 className="font-display text-xl text-nootr-white">Fale com o Noo</h2>
          <p className="flex flex-wrap gap-x-2 text-xs text-nootr-faint">
            {conversation && (
              <span className="tabular-nums">
                {conversation.remaining}/{conversation.limit} usos hoje ·
              </span>
            )}
            <Link href="/substituir" className="text-nootr-orangeSoft underline-offset-4 hover:underline">
              Abrir conversa
            </Link>
          </p>
        </div>
      </div>

      <div className="relative mt-4">
        {error && <p className="mb-2 text-xs text-nootr-orangeSoft">{error}</p>}
        {outOfMessages ? (
          <p className="rounded-lg bg-nootr-black/40 px-3.5 py-3 text-sm text-nootr-muted">
            Você usou todos os seus usos de IA de hoje. O limite renova amanhã.
          </p>
        ) : recorder.recording ? (
          <RecordingBar seconds={recorder.seconds} onCancel={recorder.cancel} onSend={recorder.stop} />
        ) : (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              submit();
            }}
            className="flex flex-col gap-2 sm:flex-row sm:items-stretch"
          >
            <textarea
              className="input-field min-h-[64px] min-w-0 resize-none py-2.5 sm:flex-1"
              rows={2}
              value={text}
              aria-label="Mensagem para o Noo"
              placeholder="O que comeu, vai comer ou está faltando?"
              onChange={(e) => setText(e.target.value)}
              onKeyDown={(e) => {
                // Enter envia, Shift+Enter quebra linha (igual ao chat).
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  submit();
                }
              }}
            />
            <div className="flex shrink-0 justify-end gap-2 sm:flex-col">
              {recorder.canRecord && (
                <button
                  type="button"
                  onClick={() => {
                    setError("");
                    void recorder.start();
                  }}
                  aria-label="Gravar áudio para o Noo"
                  title="Falar em vez de digitar"
                  className="flex justify-center rounded-lg border border-nootr-line px-3 py-2.5 text-nootr-muted transition-colors hover:border-nootr-orange/50 hover:text-nootr-orangeSoft"
                >
                  <Icon name="mic" size={18} />
                </button>
              )}
              <button type="submit" disabled={!text.trim()} className="btn-primary flex-1 px-4 py-2.5 sm:flex-none">
                Enviar
              </button>
            </div>
          </form>
        )}
      </div>
    </section>
  );
}
