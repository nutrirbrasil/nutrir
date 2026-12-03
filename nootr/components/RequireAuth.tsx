"use client";

import { useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { useAuth } from "@/components/AuthProvider";
import { LOADING, NootrLoader } from "@/components/Loaders";
import { checkAccess, knownAccess } from "@/lib/billing";

// Telas que quem ainda não assinou precisa abrir: cadastro, assinatura e conta.
const FREE_PATHS = ["/onboarding", "/plano", "/configuracoes"];

/**
 * Envolve páginas que exigem login. Enquanto a sessão carrega mostra um
 * placeholder; sem sessão, redireciona para /login. Fora das telas livres, quem
 * não tem assinatura vai para /plano (só quando o pagamento está ligado). Passa
 * o access_token para o children via render prop, já que toda chamada ao backend
 * precisa dele.
 */
export function RequireAuth({
  children,
  fallback,
}: {
  children: (token: string) => React.ReactNode;
  /** Tela de espera própria da página, pra não piscar o placeholder genérico. */
  fallback?: React.ReactNode;
}) {
  const { session, loading } = useAuth();
  const router = useRouter();
  const needsPlan = !FREE_PATHS.includes(usePathname());
  const userId = session?.user.id;
  const token = session?.access_token;
  const [allowedUser, setAllowedUser] = useState<string | null>(null);

  useEffect(() => {
    if (!loading && !session) {
      router.replace("/login");
    }
  }, [loading, session, router]);

  useEffect(() => {
    if (!needsPlan || !userId || !token) return;
    let active = true;
    checkAccess(token, userId).then((ok) => {
      if (!active) return;
      if (ok) setAllowedUser(userId);
      else router.replace("/plano");
    });
    return () => {
      active = false;
    };
    // O token renova sozinho: a conferência acompanha a conta, não o token.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [needsPlan, userId, router]);

  const waiting = <>{fallback ?? <NootrLoader message={LOADING.geral} />}</>;
  if (loading) return waiting;
  if (!session) {
    return <NootrLoader message={LOADING.login} />;
  }
  if (needsPlan && allowedUser !== session.user.id && !knownAccess(session.user.id)) return waiting;
  return <>{children(session.access_token)}</>;
}
