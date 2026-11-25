import Link from "next/link";
import { appUrl } from "@/lib/site";

function GoogleG() {
  return (
    <svg width="20" height="20" viewBox="0 0 48 48" aria-hidden className="shrink-0">
      <path fill="#EA4335" d="M24 9.5c3.5 0 6.6 1.2 9.1 3.6l6.8-6.8C35.8 2.4 30.3 0 24 0 14.6 0 6.5 5.4 2.6 13.2l7.9 6.1C12.4 13.6 17.7 9.5 24 9.5z" />
      <path fill="#4285F4" d="M46.1 24.5c0-1.6-.1-3.1-.4-4.5H24v9h12.4c-.5 2.9-2.2 5.3-4.6 6.9l7.1 5.5c4.2-3.9 6.6-9.6 6.6-16.9z" />
      <path fill="#FBBC05" d="M10.5 28.7a14.5 14.5 0 0 1 0-9.4l-7.9-6.1a24 24 0 0 0 0 21.6l7.9-6.1z" />
      <path fill="#34A853" d="M24 48c6.5 0 11.9-2.1 15.9-5.8l-7.1-5.5c-2 1.4-4.9 2.3-8.8 2.3-6.3 0-11.6-4.1-13.5-9.8l-7.9 6.1C6.5 42.6 14.6 48 24 48z" />
    </svg>
  );
}

/** "Continuar com o Google": abre o login do APP já pedindo o Google (a conta é
 * criada ali). O login precisa começar no endereço do app, não no site, porque
 * o retorno do Google só acha a sessão iniciada no mesmo endereço. */
export function GoogleButton({ className = "" }: { className?: string }) {
  return (
    <Link
      href={appUrl("/login?google=1")}
      className={`inline-flex items-center justify-center gap-3 rounded-full bg-white px-7 py-3 text-[15px] font-semibold text-neutral-900 shadow-[0_10px_30px_-12px_rgba(0,0,0,0.8)] transition-colors hover:bg-neutral-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-nootr-orangeSoft focus-visible:ring-offset-2 focus-visible:ring-offset-nootr-black ${className}`}
    >
      <GoogleG />
      Continuar com o Google
    </Link>
  );
}
