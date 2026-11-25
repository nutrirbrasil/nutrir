"use client";

import Image from "next/image";
import Link from "next/link";
import { RequireAuth } from "@/components/RequireAuth";
import { QuickActions } from "@/components/QuickActions";
import { useAuth } from "@/components/AuthProvider";

function InicioContent() {
  const { session } = useAuth();
  const fullName = session?.user.user_metadata?.full_name as string | undefined;
  const firstName = fullName?.trim().split(" ")[0];

  return (
    <div className="mx-auto max-w-3xl space-y-10">
      <header>
        <div className="divider-orange mb-4" />
        <p className="num text-[10px] uppercase tracking-caps text-nootr-orangeSoft">Homepage</p>
        <h1 className="mt-2 font-display text-3xl text-nootr-white sm:text-4xl">
          {firstName ? `Olá, ${firstName}.` : "Olá."} O que mudou hoje?
        </h1>
        <p className="mt-3 max-w-xl text-sm leading-relaxed text-nootr-muted">
          Conte o que saiu do plano e o Nootr recalcula o resto do dia, com calorias e macros no alvo.
        </p>
      </header>

      {/* O Noo é o caminho mais rápido: faz as 3 funções de uma vez, por texto ou áudio. */}
      <Link
        href="/substituir"
        className="group card card-sheen relative flex flex-col gap-5 overflow-hidden border border-nootr-orange/40 bg-gradient-to-br from-nootr-ember to-nootr-card p-6 transition-all duration-300 hover:-translate-y-0.5 hover:border-nootr-orange sm:flex-row sm:items-center sm:gap-7 sm:p-8"
      >
        <span
          aria-hidden
          className="pointer-events-none absolute -right-16 -top-16 h-56 w-56 rounded-full bg-nootr-orange/20 blur-3xl"
        />
        <Image src="/noo-icon.png" alt="" width={84} height={84} className="relative shrink-0" />
        <div className="relative flex-1">
          <p className="num text-[10px] uppercase tracking-caps text-nootr-orangeSoft">Seu companheiro de dieta</p>
          <h2 className="mt-1.5 font-display text-2xl text-nootr-white">Fale com o Noo</h2>
          <p className="mt-2 text-sm leading-relaxed text-nootr-muted">
            Conte o que comeu, o que vai comer ou o que faltou, por texto ou áudio. Ele faz as 3 funções
            abaixo numa conversa só, e ajusta o dia inteiro de uma vez.
          </p>
        </div>
        <span className="btn-primary relative shrink-0 self-start px-5 sm:self-center">
          Conversar <span aria-hidden>→</span>
        </span>
      </Link>

      <section>
        <p className="label-caps mb-1">3 funções em um só lugar</p>
        <p className="mb-4 text-xs text-nootr-faint">Prefere escolher você mesmo? Use o ajuste manual.</p>
        <QuickActions />
      </section>
    </div>
  );
}

/** Início do app (a raiz de app.nootr.com.br): o Noo e as 3 funções manuais. */
export default function InicioPage() {
  return <RequireAuth>{() => <InicioContent />}</RequireAuth>;
}
