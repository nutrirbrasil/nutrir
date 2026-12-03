"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useAuth } from "@/components/AuthProvider";
import { supabase } from "@/lib/supabase";
import { authErrorMessage } from "@/lib/authErrors";
import { isValidPassword } from "@/lib/password";
import { PasswordInput } from "@/components/PasswordInput";
import { clearRecovery, isRecovery } from "@/lib/recovery";

/** Destino do link "Esqueci minha senha": o link do e-mail já abre uma sessão,
 * aqui a pessoa só escolhe a senha nova. Quem só está logado (sem ter vindo do
 * link) troca a senha em Configurações, que pede a atual. */
export default function RedefinirSenhaPage() {
  const { session, loading } = useAuth();
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [saving, setSaving] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");
  const [fromLink, setFromLink] = useState(false);

  useEffect(() => {
    setFromLink(isRecovery());
    const { data } = supabase.auth.onAuthStateChange((event) => {
      if (event === "PASSWORD_RECOVERY") setFromLink(true);
    });
    return () => data.subscription.unsubscribe();
  }, [session]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    // A lista embaixo do campo já mostra o que falta.
    if (!isValidPassword(password)) return;
    if (password !== confirmation) return setError("As duas senhas não são iguais.");
    setSaving(true);
    const { error } = await supabase.auth.updateUser({ password });
    if (error) {
      setSaving(false);
      return setError(authErrorMessage(error));
    }
    clearRecovery();
    // Derruba o acesso nos outros aparelhos: quem estava com a senha antiga sai.
    await supabase.auth.signOut({ scope: "others" });
    setSaving(false);
    setDone(true);
  }

  return (
    <div className="mx-auto flex min-h-[60vh] max-w-sm flex-col justify-center">
      <div className="divider-orange mb-5" />
      <h1 className="font-display text-2xl text-nootr-white sm:text-4xl">Nova senha</h1>

      {loading ? (
        <p className="mt-4 text-sm text-nootr-muted">Conferindo o link…</p>
      ) : done ? (
        <>
          <p role="status" className="mt-4 text-sm text-nootr-muted">
            Senha alterada. Os outros aparelhos precisam entrar de novo.
          </p>
          <Link href="/" className="btn-primary mt-6 py-3">Ir para a Homepage</Link>
        </>
      ) : !session ? (
        <>
          <p className="mt-4 text-sm text-nootr-muted">
            Este link expirou ou já foi usado. Peça um novo em &ldquo;Esqueci minha senha&rdquo;.
          </p>
          <Link href="/login" className="btn-primary mt-6 py-3">Voltar para o login</Link>
        </>
      ) : !fromLink ? (
        <>
          <p className="mt-4 text-sm leading-relaxed text-nootr-muted">
            Para trocar a senha com a conta aberta, use Configurações, que pede a senha atual. Se você
            esqueceu a senha, saia da conta e toque em &ldquo;Esqueci minha senha&rdquo;.
          </p>
          <Link href="/configuracoes" className="btn-primary mt-6 py-3">Ir para Configurações</Link>
        </>
      ) : (
        <form onSubmit={handleSubmit} className="mt-8 space-y-5">
          <PasswordInput
            label="Nova senha"
            checklist
            required
            autoComplete="new-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Crie uma senha"
          />
          <PasswordInput
            label="Repita a senha"
            required
            autoComplete="new-password"
            value={confirmation}
            onChange={(e) => setConfirmation(e.target.value)}
            placeholder="Repita a senha"
          />
          {error && <p role="alert" className="text-sm text-nootr-orangeSoft">{error}</p>}
          <button type="submit" disabled={saving} className="btn-primary w-full py-3">
            {saving ? "Salvando…" : "Salvar nova senha"}
          </button>
        </form>
      )}
    </div>
  );
}
