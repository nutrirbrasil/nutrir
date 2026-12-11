"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { buildPerfilUrl } from "@/lib/auth-next";
import { whatsappContactUrl } from "@/lib/legal";
import { useProfile } from "@/lib/profile-context";

const REVIEWED_KEY = "nutrir-premio-avaliou";
const FOLLOWED_KEY = "nutrir-premio-seguiu";
const PAULA_INSTAGRAM_URL = "https://www.instagram.com/paulipastorino/";

const WHATSAPP_MESSAGE = "Olá, já avaliei vocês no google, gostaria de saber mais sobre o prêmio.";

function StepNumber({ n, done }: { n: number; done?: boolean }) {
  return (
    <span
      className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-sm font-bold ${
        done ? "bg-nutrir-emerald text-nutrir-cream" : "bg-nutrir-burgundy text-nutrir-cream"
      }`}
    >
      {done ? "✓" : n}
    </span>
  );
}

export default function PremioPage() {
  const { isLoggedIn, authLoading } = useProfile();
  const [reviewClicked, setReviewClicked] = useState(false);
  const [followClicked, setFollowClicked] = useState(false);

  useEffect(() => {
    try {
      if (localStorage.getItem(REVIEWED_KEY) === "1") setReviewClicked(true);
      if (localStorage.getItem(FOLLOWED_KEY) === "1") setFollowClicked(true);
    } catch {
      /* sem armazenamento, o check vale só até recarregar a página */
    }
  }, []);

  function handleReviewClick() {
    setReviewClicked(true);
    try {
      localStorage.setItem(REVIEWED_KEY, "1");
    } catch {
      /* ignora */
    }
  }

  function handleFollowClick() {
    setFollowClicked(true);
    try {
      localStorage.setItem(FOLLOWED_KEY, "1");
    } catch {
      /* ignora */
    }
  }

  const loginDone = !authLoading && isLoggedIn;
  const showReview = loginDone;
  const showFollow = loginDone && reviewClicked;
  const showWhatsapp = showFollow && followClicked;

  return (
    <div className="mx-auto max-w-xl px-4 py-10 md:py-16">
      <div className="card space-y-6">
        <div className="space-y-3 text-center">
          <p className="text-xs font-bold uppercase tracking-[0.22em] text-nutrir-burgundy dark:text-nutrir-nude">
            Pedido premiado
          </p>
          <h1 className="font-display text-3xl font-bold text-nutrir-ink md:text-4xl">Parabéns!</h1>
          <p className="text-base text-nutrir-ink/80">
            Você ganhou <strong>1 suco de laranja</strong> no seu próximo pedido. É só seguir os 4 passos
            abaixo para resgatar.
          </p>
        </div>

        <ol className="space-y-5">
          <li className="flex gap-4">
            <StepNumber n={1} done={loginDone} />
            <div className="space-y-2">
              <p className="font-semibold text-nutrir-ink">Entre na sua conta Nutrir</p>
              <p className="text-sm text-nutrir-ink/70">
                O prêmio fica vinculado à sua conta e vale uma única vez.
              </p>
              {!authLoading &&
                (isLoggedIn ? (
                  <p className="text-sm font-medium text-nutrir-emerald dark:text-nutrir-nude">
                    Conta conectada.
                  </p>
                ) : (
                  <Link href={buildPerfilUrl("/premio")} className="btn-primary inline-block text-center">
                    Entrar ou criar conta
                  </Link>
                ))}
            </div>
          </li>

          {showReview && (
          <li className="flex gap-4">
            <StepNumber n={2} done={reviewClicked} />
            <div className="space-y-2">
              <p className="font-semibold text-nutrir-ink">Avalie a Nutrir no Google</p>
              <p className="text-sm text-nutrir-ink/70">
                Leva menos de um minuto e ajuda muito a gente.
              </p>
              <a
                href="/review"
                target="_blank"
                rel="noopener noreferrer"
                onClick={handleReviewClick}
                className="btn-primary inline-block text-center"
              >
                {reviewClicked ? "Abrir avaliação de novo" : "Avaliar no Google"}
              </a>
            </div>
          </li>
          )}

          {showFollow && (
          <li className="flex gap-4">
            <StepNumber n={3} done={followClicked} />
            <div className="space-y-2">
              <p className="font-semibold text-nutrir-ink">Siga a nutricionista Paula no Instagram</p>
              <p className="text-sm text-nutrir-ink/70">
                Acompanhe as dicas de alimentação da nutricionista Paula Pastorino.
              </p>
              <a
                href={PAULA_INSTAGRAM_URL}
                target="_blank"
                rel="noopener noreferrer"
                onClick={handleFollowClick}
                className="btn-primary inline-block text-center"
              >
                {followClicked ? "Abrir Instagram de novo" : "Seguir no Instagram"}
              </a>
            </div>
          </li>
          )}

          {showWhatsapp && (
          <li className="flex gap-4">
            <StepNumber n={4} />
            <div className="space-y-2">
              <p className="font-semibold text-nutrir-ink">Chame a gente no WhatsApp</p>
              <p className="text-sm text-nutrir-ink/70">
                Depois de avaliar, é só nos avisar. Vamos te enviar o cupom do prêmio.
              </p>
              <a
                href={whatsappContactUrl(WHATSAPP_MESSAGE)}
                target="_blank"
                rel="noopener noreferrer"
                className="btn-primary inline-block text-center"
              >
                Falar no WhatsApp
              </a>
            </div>
          </li>
          )}
        </ol>

        <p className="text-center text-xs text-nutrir-ink/60">
          Com o cupom em mãos, você pode usá-lo no checkout do site ou pedir pelo WhatsApp no seu próximo
          pedido. O suco de laranja (300 ml) é adicionado por nossa conta.
        </p>
      </div>
    </div>
  );
}
