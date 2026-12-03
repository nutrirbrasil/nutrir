"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import type { Session } from "@supabase/supabase-js";
import { RequireAuth } from "@/components/RequireAuth";
import { useAuth } from "@/components/AuthProvider";
import { PageHeader } from "@/components/PageHeader";
import { LOADING, NootrLoader } from "@/components/Loaders";
import { nootrApi } from "@/lib/api";
import { supabase } from "@/lib/supabase";
import { authErrorMessage } from "@/lib/authErrors";
import { isValidPassword } from "@/lib/password";
import { PasswordInput } from "@/components/PasswordInput";
import { siteUrl } from "@/lib/site";

/** Uma linha das configurações: o que é à esquerda, o controle à direita. */
function Row({ title, hint, children }: { title: string; hint?: string; children: React.ReactNode }) {
  return (
    <div className="grid gap-3 py-5 first:pt-0 last:pb-0 sm:grid-cols-[200px_1fr] sm:gap-6">
      <div>
        <p className="text-sm font-semibold text-nootr-white">{title}</p>
        {hint && <p className="mt-0.5 text-xs leading-relaxed text-nootr-faint">{hint}</p>}
      </div>
      <div className="min-w-0">{children}</div>
    </div>
  );
}

function NameRow({ token, session }: { token: string; session: Session }) {
  const metadataName = (session.user.user_metadata?.full_name as string | undefined) ?? "";
  const [saved, setSaved] = useState<string | null>(null);
  const [name, setName] = useState("");
  // Sem linha de perfil ainda (onboarding não terminado), gravar o perfil aqui
  // faria a conta pular o onboarding, então o nome vai só para o login.
  const [hasProfile, setHasProfile] = useState(false);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const ready = saved !== null;

  useEffect(() => {
    if (ready) return;
    let active = true;
    nootrApi
      .getProfile(token)
      .then((p) => {
        if (!active) return;
        const current = p.full_name || metadataName;
        setHasProfile(!!p.has_profile);
        setSaved(current);
        setName(current);
      })
      .catch(() => active && setError("Não foi possível carregar seu nome."));
    return () => {
      active = false;
    };
  }, [token, ready, metadataName]);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    const next = name.trim();
    if (!next) return;
    setSaving(true);
    setError("");
    setMessage("");
    try {
      if (hasProfile) await nootrApi.updateProfile(token, { full_name: next });
      const { error } = await supabase.auth.updateUser({ data: { full_name: next } });
      if (error) throw error;
      setSaved(next);
      setName(next);
      setMessage("Nome salvo.");
    } catch {
      setError("Não deu para salvar o nome. Tente de novo.");
    } finally {
      setSaving(false);
    }
  }

  const changed = ready && name.trim() !== "" && name.trim() !== saved;

  return (
    <Row title="Nome" hint="Como o Nootr chama você.">
      <form onSubmit={save} className="flex flex-col gap-2 sm:flex-row">
        <input
          aria-label="Nome"
          className="input-field"
          autoComplete="name"
          maxLength={120}
          disabled={!ready}
          value={name}
          onChange={(e) => {
            setName(e.target.value);
            setMessage("");
          }}
          placeholder={ready ? "Seu nome" : "Carregando…"}
        />
        <button type="submit" disabled={!changed || saving} className="btn-primary shrink-0">
          {saving ? "Salvando…" : "Salvar"}
        </button>
      </form>
      {message && <p role="status" className="mt-2 text-xs text-nootr-gold">{message}</p>}
      {error && <p role="alert" className="mt-2 text-xs text-nootr-orangeSoft">{error}</p>}
    </Row>
  );
}

function PasswordRow({ session }: { session: Session }) {
  const providers = (session.user.app_metadata?.providers as string[] | undefined) ?? [];
  const googleOnly = providers.includes("google") && !providers.includes("email");
  const [open, setOpen] = useState(false);
  const [current, setCurrent] = useState("");
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [saving, setSaving] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");

  function close() {
    setOpen(false);
    setCurrent("");
    setPassword("");
    setConfirmation("");
    setError("");
  }

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    // A lista embaixo do campo já mostra o que falta.
    if (!isValidPassword(password)) return;
    if (password !== confirmation) return setError("As duas senhas novas não são iguais.");
    setSaving(true);
    try {
      // Confere a senha atual antes: um aparelho esquecido aberto não basta para trocar.
      const check = await supabase.auth.signInWithPassword({
        email: session.user.email ?? "",
        password: current,
      });
      if (check.error) {
        setError(
          check.error.code === "invalid_credentials"
            ? "A senha atual não confere."
            : authErrorMessage(check.error)
        );
        return;
      }
      // A senha atual vai junto para o Supabase conferir também (opção do painel).
      const { error } = await supabase.auth.updateUser({ password, current_password: current });
      if (error) {
        setError(authErrorMessage(error));
        return;
      }
      // Derruba o acesso nos outros aparelhos: quem estava com a senha antiga sai.
      await supabase.auth.signOut({ scope: "others" });
      close();
      setDone(true);
    } catch (err) {
      setError(authErrorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  if (googleOnly) {
    return (
      <Row title="Senha">
        <p className="text-sm text-nootr-muted">
          Você entra com o Google, então não há senha do Nootr para trocar.
        </p>
      </Row>
    );
  }

  return (
    <Row title="Senha">
      {open ? (
        <form onSubmit={save} className="space-y-4">
          <PasswordInput
            label="Senha atual"
            required
            autoComplete="current-password"
            value={current}
            onChange={(e) => setCurrent(e.target.value)}
          />
          <PasswordInput
            label="Nova senha"
            checklist
            required
            autoComplete="new-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
          <PasswordInput
            label="Repita a nova senha"
            required
            autoComplete="new-password"
            value={confirmation}
            onChange={(e) => setConfirmation(e.target.value)}
          />
          <p className="text-xs text-nootr-faint">
            Esqueceu a atual? Saia da conta e toque em &ldquo;Esqueci minha senha&rdquo;.
          </p>
          {error && <p role="alert" className="text-xs text-nootr-orangeSoft">{error}</p>}
          <div className="flex flex-wrap gap-2">
            <button type="submit" disabled={saving} className="btn-primary">
              {saving ? "Salvando…" : "Salvar nova senha"}
            </button>
            <button type="button" onClick={close} className="btn-secondary">
              Cancelar
            </button>
          </div>
        </form>
      ) : (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p aria-hidden className="text-sm tracking-widest text-nootr-muted">••••••••</p>
          <button
            type="button"
            onClick={() => {
              setDone(false);
              setOpen(true);
            }}
            className="btn-secondary"
          >
            Alterar senha
          </button>
          {done && (
            <p role="status" className="w-full text-xs text-nootr-gold">
              Senha alterada. Os outros aparelhos precisam entrar de novo.
            </p>
          )}
        </div>
      )}
    </Row>
  );
}

function ConfiguracoesContent({ token }: { token: string }) {
  const router = useRouter();
  const { session, signOut } = useAuth();
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");

  if (!session) return <NootrLoader message={LOADING.configuracoes} />;

  async function handleSignOut() {
    await signOut();
    router.push("/login");
  }

  async function handleDeleteAccount() {
    setConfirmingDelete(false);
    setDeleting(true);
    setDeleteError("");
    try {
      await nootrApi.deleteAccount(token);
      await signOut();
      window.location.href = siteUrl("/"); // conta excluída: volta pro site de vendas
    } catch (err) {
      setDeleteError(err instanceof Error ? err.message : "Não consegui excluir a conta agora.");
      setDeleting(false);
    }
  }

  return (
    <div className="mx-auto max-w-3xl pb-4">
      <PageHeader icon="gear" title="Configurações" subtitle="Seus dados de acesso e a sua conta." />

      <section className="card rise-in mt-8 divide-y divide-nootr-line">
        <NameRow token={token} session={session} />
        <Row title="E-mail" hint="É com ele que você entra.">
          <p className="break-all text-sm text-nootr-white">{session.user.email}</p>
        </Row>
        <PasswordRow session={session} />
        <Row title="Sair" hint="Encerra o acesso em todos os seus aparelhos.">
          <button type="button" onClick={handleSignOut} className="btn-secondary">
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden>
              <path
                d="M6 14H3.5A1.5 1.5 0 0 1 2 12.5v-9A1.5 1.5 0 0 1 3.5 2H6M10.5 11.5 14 8l-3.5-3.5M14 8H6"
                stroke="currentColor"
                strokeWidth="1.5"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
            Sair da conta
          </button>
        </Row>
        {/* Confirmação na própria tela, nunca window.confirm() nativo. */}
        <Row
          title="Excluir conta"
          hint="Apaga sua dieta, preferências, conversas com o Noo, alimentos e receitas próprias, e o login. Se houver assinatura, ela é cancelada. Não tem como desfazer."
        >
          {deleteError && <p role="alert" className="mb-2 text-xs text-nootr-orangeSoft">{deleteError}</p>}
          {confirmingDelete ? (
            <div className="rounded-lg bg-red-500/10 px-3.5 py-3">
              <p className="text-sm text-nootr-white">Tem certeza? Isso não pode ser desfeito.</p>
              <div className="mt-2.5 flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={handleDeleteAccount}
                  className="rounded-md bg-red-600 px-4 py-2 text-sm font-semibold text-nootr-white transition-colors hover:bg-red-700"
                >
                  Sim, excluir minha conta
                </button>
                <button type="button" onClick={() => setConfirmingDelete(false)} className="btn-secondary">
                  Cancelar
                </button>
              </div>
            </div>
          ) : (
            <button
              type="button"
              onClick={() => setConfirmingDelete(true)}
              disabled={deleting}
              className="rounded-md border border-red-500/50 px-5 py-2.5 text-sm font-semibold text-red-500 transition-colors hover:bg-red-500/10 disabled:opacity-40"
            >
              {deleting ? "Excluindo…" : "Excluir conta"}
            </button>
          )}
        </Row>
      </section>
    </div>
  );
}

export default function ConfiguracoesPage() {
  return (
    <RequireAuth fallback={<NootrLoader message={LOADING.configuracoes} />}>
      {(token) => <ConfiguracoesContent token={token} />}
    </RequireAuth>
  );
}
