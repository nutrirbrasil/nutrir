"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { supabase } from "@/lib/supabase";
import { authErrorMessage } from "@/lib/authErrors";
import { isValidPassword } from "@/lib/password";
import { PasswordInput } from "@/components/PasswordInput";

type Mode = "signin" | "signup" | "forgot";

const COPY: Record<Mode, { title: string; subtitle: string; submit: string }> = {
  signin: { title: "Entrar", subtitle: "Acesse sua dieta e os ajustes do dia.", submit: "Entrar" },
  signup: {
    title: "Criar conta",
    subtitle: "Comece do zero: monte sua dieta e adapte quando precisar.",
    submit: "Criar conta",
  },
  forgot: {
    title: "Esqueci minha senha",
    subtitle: "Informe o e-mail da conta e enviamos um link para criar uma nova senha.",
    submit: "Enviar link",
  },
};

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<Mode>("signin");
  // Criar conta vem em duas etapas: primeiro o e-mail, depois a senha.
  const [emailConfirmed, setEmailConfirmed] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");
  // Cadastro feito, esperando a pessoa clicar no link: no lugar de "Criar conta"
  // fica o botão de reenviar.
  const [awaitingEmail, setAwaitingEmail] = useState(false);

  const emailStep = mode === "signup" && !emailConfirmed;
  const passwordStep = mode === "signup" && emailConfirmed;

  // Vindo do site de vendas: "Continuar com o Google" (?google=1) já abre o
  // Google, e "Registrar minha dieta" (?modo=cadastro) abre em criar conta. O
  // OAuth precisa começar AQUI (endereço do app), senão o retorno não acha a
  // sessão iniciada.
  const started = useRef(false); // o StrictMode do dev roda o efeito 2x: o OAuth não pode abrir duas vezes
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    const params = new URLSearchParams(window.location.search);
    if (params.get("modo") === "cadastro") setMode("signup");
    if (params.get("google") === "1") void handleGoogleLogin();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function handleGoogleLogin() {
    setError("");
    const { error } = await supabase.auth.signInWithOAuth({
      provider: "google",
      options: { redirectTo: `${window.location.origin}/` },
    });
    if (error) setError(authErrorMessage(error));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setInfo("");
    if (emailStep) {
      setEmailConfirmed(true); // o navegador já conferiu o formato do e-mail
      return;
    }
    if (passwordStep) {
      // A lista embaixo do campo já mostra o que falta.
      if (!isValidPassword(password)) return;
      if (password !== confirmation) {
        setError("As duas senhas não são iguais.");
        return;
      }
    }
    setLoading(true);
    try {
      if (mode === "forgot") {
        const { error } = await supabase.auth.resetPasswordForEmail(email, {
          redirectTo: `${window.location.origin}/redefinir-senha`,
        });
        if (error) throw error;
        // Mesma resposta exista a conta ou não, pra ninguém descobrir quem tem cadastro.
        setInfo("Se existir uma conta com esse e-mail, o link chega em instantes. Olhe também o spam.");
      } else if (mode === "signup") {
        const { data, error } = await supabase.auth.signUp({
          email,
          password,
          options: { emailRedirectTo: `${window.location.origin}/` },
        });
        if (error) throw error;
        // Com "confirmar e-mail" ligado, o Supabase não devolve erro para e-mail já
        // cadastrado: responde como se tivesse criado, mas sem nenhuma identidade.
        if (data.user && data.user.identities?.length === 0) {
          setError(authErrorMessage({ code: "user_already_exists" }));
        } else if (data.session) {
          router.push("/");
        } else {
          setAwaitingEmail(true);
          setInfo("Conta criada. Enviamos um link para o seu e-mail: confirme para entrar. Olhe também o spam.");
        }
      } else {
        const { error } = await supabase.auth.signInWithPassword({ email, password });
        if (error) throw error;
        router.push("/");
      }
    } catch (err) {
      setError(authErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }

  async function resendConfirmation() {
    setError("");
    setLoading(true);
    const { error } = await supabase.auth.resend({
      type: "signup",
      email,
      options: { emailRedirectTo: `${window.location.origin}/` },
    });
    setLoading(false);
    if (error) setError(authErrorMessage(error));
    else setInfo("E-mail reenviado. Olhe também o spam.");
  }

  function editEmail() {
    setAwaitingEmail(false);
    setEmailConfirmed(false);
    setPassword("");
    setConfirmation("");
    setError("");
    setInfo("");
  }

  function changeMode(next: Mode) {
    setMode(next);
    editEmail();
  }

  return (
    <div className="mx-auto flex min-h-[60vh] max-w-sm flex-col justify-center">
      <div className="divider-orange mb-5" />
      <h1 className="font-display text-2xl text-nootr-white sm:text-4xl">{COPY[mode].title}</h1>
      <p className="mt-2 text-sm text-nootr-muted">
        {passwordStep ? "Agora crie a sua senha." : COPY[mode].subtitle}
      </p>

      {mode !== "forgot" && !passwordStep && (
        <>
          <button
            type="button"
            onClick={handleGoogleLogin}
            className="btn-secondary mt-8 flex w-full items-center justify-center gap-2 py-3"
          >
            <svg width="18" height="18" viewBox="0 0 18 18" xmlns="http://www.w3.org/2000/svg">
              <path fill="#4285F4" d="M17.64 9.2c0-.64-.06-1.25-.16-1.84H9v3.48h4.84a4.14 4.14 0 0 1-1.8 2.72v2.26h2.9c1.7-1.57 2.7-3.87 2.7-6.62z" />
              <path fill="#34A853" d="M9 18c2.43 0 4.47-.8 5.96-2.18l-2.9-2.26c-.8.54-1.84.86-3.06.86-2.35 0-4.34-1.59-5.05-3.72H.96v2.33A9 9 0 0 0 9 18z" />
              <path fill="#FBBC05" d="M3.95 10.7A5.4 5.4 0 0 1 3.68 9c0-.59.1-1.17.27-1.7V4.97H.96A9 9 0 0 0 0 9c0 1.45.35 2.83.96 4.03l2.99-2.33z" />
              <path fill="#EA4335" d="M9 3.58c1.32 0 2.51.46 3.44 1.35l2.58-2.58C13.46.89 11.43 0 9 0A9 9 0 0 0 .96 4.97l2.99 2.33C4.66 5.17 6.65 3.58 9 3.58z" />
            </svg>
            Entrar com Google
          </button>

          <div className="my-6 flex items-center gap-3 text-xs text-nootr-faint">
            <div className="h-px flex-1 bg-nootr-line" />
            ou
            <div className="h-px flex-1 bg-nootr-line" />
          </div>
        </>
      )}

      <form onSubmit={handleSubmit} className={`space-y-5 ${mode === "forgot" || passwordStep ? "mt-8" : ""}`}>
        {passwordStep ? (
          <div className="flex items-center justify-between gap-3 rounded-md border border-nootr-line px-4 py-2.5">
            <p className="min-w-0 truncate text-sm text-nootr-white">{email}</p>
            <button
              type="button"
              onClick={editEmail}
              className="tap shrink-0 text-xs text-nootr-orange transition-colors hover:text-nootr-orangeSoft"
            >
              Alterar
            </button>
            {/* Escondido: é por ele que o gerenciador de senhas sabe de quem é a senha. */}
            <input type="email" autoComplete="username" value={email} readOnly hidden />
          </div>
        ) : (
          <div>
            <label htmlFor="email" className="label-caps">E-mail</label>
            <input
              id="email"
              type="email"
              required
              autoComplete="email"
              className="input-field"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="voce@email.com"
            />
          </div>
        )}
        {mode === "signin" && (
          <PasswordInput
            key="entrar"
            label="Senha"
            required
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="sua senha"
          />
        )}
        {passwordStep && (
          <>
            <PasswordInput
              key="nova"
              label="Senha"
              checklist
              required
              autoFocus
              autoComplete="new-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Crie uma senha"
            />
            <PasswordInput
              label="Confirmar senha"
              required
              autoComplete="new-password"
              value={confirmation}
              onChange={(e) => {
                setConfirmation(e.target.value);
                setError("");
              }}
              placeholder="Repita a senha"
            />
          </>
        )}
        {mode === "signin" && (
          <div className="-mt-2 text-right">
            <button
              type="button"
              onClick={() => changeMode("forgot")}
              className="tap text-xs text-nootr-muted transition-colors hover:text-nootr-orangeSoft"
            >
              Esqueci minha senha
            </button>
          </div>
        )}

        {error && <p role="alert" className="text-sm text-nootr-orangeSoft">{error}</p>}
        {info && <p role="status" className="text-sm text-nootr-gold">{info}</p>}

        {awaitingEmail ? (
          <button type="button" onClick={resendConfirmation} disabled={loading} className="btn-secondary w-full py-3">
            {loading ? "Processando…" : "Reenviar e-mail"}
          </button>
        ) : (
          <button type="submit" disabled={loading} className="btn-primary w-full py-3">
            {loading ? "Processando…" : emailStep ? "Continuar" : COPY[mode].submit}
          </button>
        )}
      </form>

      <button
        type="button"
        onClick={() => changeMode(mode === "signin" ? "signup" : "signin")}
        className="mt-6 text-sm text-nootr-muted transition-colors hover:text-nootr-orangeSoft"
      >
        {mode === "signin"
          ? "Não tem conta? Criar uma"
          : mode === "signup"
          ? "Já tem conta? Entrar"
          : "Voltar para o login"}
      </button>

      <p className="mt-10 text-center text-[11px] leading-relaxed text-nootr-faint">
        Ao continuar, você concorda com os{" "}
        <Link href="/termos" className="underline decoration-nootr-orange/50 hover:text-nootr-muted">
          Termos de uso
        </Link>{" "}
        e a{" "}
        <Link href="/privacidade" className="underline decoration-nootr-orange/50 hover:text-nootr-muted">
          Política de privacidade
        </Link>
        .
      </p>
    </div>
  );
}
