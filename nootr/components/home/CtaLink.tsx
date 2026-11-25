import Link from "next/link";
import { appUrl } from "@/lib/site";

/** Botão de chamada da página de vendas: leva para o login do app. Quem já
 * está logado cai direto na dieta, o login redireciona. */
export function CtaLink({
  children,
  className = "btn-primary",
  path = "/login",
}: {
  children: React.ReactNode;
  className?: string;
  path?: string;
}) {
  return (
    <Link href={appUrl(path)} className={className}>
      {children}
    </Link>
  );
}
