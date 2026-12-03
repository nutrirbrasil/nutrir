"use client";

import { useState } from "react";
import Link from "next/link";
import { PageHeader } from "@/components/PageHeader";
import { useAuth } from "@/components/AuthProvider";
import { FeedbackForm } from "@/components/FeedbackForm";
import { LOADING, NootrLoader } from "@/components/Loaders";
import { SUPPORT_EMAIL, SUPPORT_MAILTO } from "@/lib/support";

/** "Fale com a gente": feedback de dentro do app (com login) e o e-mail, que dá
 * para abrir ou copiar (no computador sem programa de e-mail configurado, só o
 * link não faz nada). */
export default function SuportePage() {
  const [copied, setCopied] = useState(false);
  const { session, loading } = useAuth();

  async function copy() {
    try {
      await navigator.clipboard.writeText(SUPPORT_EMAIL);
      setCopied(true);
      setTimeout(() => setCopied(false), 2500);
    } catch {
      // Sem permissão de área de transferência: o endereço está na tela.
    }
  }

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader
        icon="speaker"
        title="Fale com a gente"
        subtitle="Dúvida, problema ou sugestão sobre o Nootr? Escreva para nós."
      />

      <section className="card mt-8">
        <p className="label-caps">Enviar feedback</p>
        {loading ? (
          <NootrLoader compact message={LOADING.geral} />
        ) : session ? (
          <div className="mt-3">
            <FeedbackForm token={session.access_token} />
          </div>
        ) : (
          <p className="text-sm text-nootr-muted">
            <Link href="/login" className="text-nootr-orangeSoft hover:underline">
              Entre na sua conta
            </Link>{" "}
            para enviar por aqui, ou use o e-mail abaixo.
          </p>
        )}
      </section>

      <section className="card mt-6">
        <p className="label-caps">E-mail de suporte</p>
        <p className="break-all text-lg text-nootr-white">{SUPPORT_EMAIL}</p>
        <div className="mt-4 flex flex-wrap gap-2">
          <a href={SUPPORT_MAILTO} className="btn-primary px-5">
            Enviar e-mail
          </a>
          <button type="button" onClick={copy} className="btn-secondary px-5">
            {copied ? "Endereço copiado" : "Copiar endereço"}
          </button>
        </div>
        <p className="mt-4 text-xs leading-relaxed text-nootr-faint">
          Se for um problema no app, conte em qual tela aconteceu e o que você esperava que acontecesse.
        </p>
      </section>
    </div>
  );
}
