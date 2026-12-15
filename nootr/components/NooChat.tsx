"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { nootrApi } from "@/lib/api";
import { Icon } from "@/components/Icon";
import type { Meal, NooConversation, NooDayView, NooMessage, NooReply } from "@/lib/types";
import { formatQuantityWithGrams } from "@/lib/units";
import { buildSuggestions } from "@/lib/nooSuggestions";
import { takeNooDraft, type NooDraft } from "@/lib/nooDraft";
import { useVoiceRecorder } from "@/components/useVoiceRecorder";
import { RecordingBar } from "@/components/RecordingBar";

// Dourado = ganhou (mais quantidade ou alimento novo), mesmo tom de
// confirmação usado no resto do app (ver .num/nootr-gold). Removido/diminuído
// usa o tom apagado (não vermelho: vermelho é o acento da marca, usá-lo pra
// "erro"/perda criaria ambiguidade, e sair de algo na troca não é uma falha).
// Nome colorido quando o alimento entrou/saiu, com risco no que saiu; só a
// seta colorida quando foi a quantidade que mudou.
const FOOD_STYLE: Record<string, { arrow: string; name: string; label: string }> = {
  added: { arrow: "+", name: "text-nootr-gold", label: "adicionado" },
  removed: { arrow: "−", name: "text-nootr-faint line-through decoration-nootr-faint/50", label: "removido" },
  increased: { arrow: "↑", name: "", label: "aumentou" },
  decreased: { arrow: "↓", name: "", label: "diminuiu" },
};
const ARROW_COLOR: Record<string, string> = {
  added: "text-nootr-gold",
  increased: "text-nootr-gold",
  removed: "text-nootr-faint",
  decreased: "text-nootr-faint",
};

/** "512 kcal · P 30g · C 60g · G 12g" */
function macroLine(t: { calories: number; protein_g: number; carbs_g: number; fat_g: number }) {
  return `${Math.round(t.calories)} kcal · P ${Math.round(t.protein_g)}g · C ${Math.round(t.carbs_g)}g · G ${Math.round(t.fat_g)}g`;
}

/**
 * Guarda contra formato antigo/inesperado em `changes` (ex: mensagens
 * salvas antes da reescrita pra `build_day_view`), pra não quebrar a tela
 * inteira ao carregar uma conversa com histórico.
 */
function isDayView(value: unknown): value is NooDayView {
  const v = value as NooDayView | null | undefined;
  return !!v && Array.isArray(v.meals) && !!v.macros_before && !!v.macros_after;
}

/**
 * O dia inteiro depois do ajuste: todas as refeições, todos os alimentos, com
 * o que mudou destacado por cor. Mostra os totais antes → depois do dia e de
 * cada refeição, que é como a pessoa confere se as metas continuam batendo.
 */
function DayView({ day }: { day: NooDayView }) {
  const deltaKcal = day.macros_after.calories - day.macros_before.calories;

  return (
    <div className="mt-3 space-y-3 border-t border-nootr-orange/20 pt-3">
      {/* Totais do dia */}
      <div className="rounded-lg bg-nootr-black/40 px-3 py-2.5">
        <p className="text-[10px] uppercase tracking-caps text-nootr-faint">Dia</p>
        <p className="mt-0.5 flex flex-wrap items-baseline gap-x-2 text-sm">
          <span className="tabular-nums text-nootr-muted">{Math.round(day.macros_before.calories)}</span>
          <span className="text-nootr-faint">→</span>
          <span className="font-semibold tabular-nums text-nootr-white">
            {Math.round(day.macros_after.calories)} kcal
          </span>
          {Math.abs(deltaKcal) >= 1 && (
            <span className={`num text-xs ${deltaKcal > 0 ? "text-nootr-gold" : "text-nootr-faint"}`}>
              ({deltaKcal > 0 ? "+" : ""}{Math.round(deltaKcal)})
            </span>
          )}
        </p>
        <p className="mt-1 text-xs tabular-nums text-nootr-muted">
          P {Math.round(day.macros_after.protein_g)}g · C {Math.round(day.macros_after.carbs_g)}g
          {" · "}G {Math.round(day.macros_after.fat_g)}g
        </p>
      </div>

      {/* Refeições */}
      {day.meals.map((meal) => (
        <div key={meal.id}>
          <div className="flex flex-wrap items-baseline justify-between gap-x-2">
            <p className="text-[10px] uppercase tracking-caps text-nootr-faint">
              {meal.name}
              {meal.time && <span className="ml-1.5 normal-case tracking-normal">{meal.time}</span>}
            </p>
            <p className="text-[10px] tabular-nums text-nootr-faint">
              {Math.round(meal.before.calories) !== Math.round(meal.after.calories) && (
                <>
                  <span>{Math.round(meal.before.calories)}</span>
                  <span className="mx-1">→</span>
                </>
              )}
              {macroLine(meal.after)}
            </p>
          </div>
          <ul className="mt-1 space-y-0.5">
            {meal.foods.map((food) => {
              const style = food.kind ? FOOD_STYLE[food.kind] : null;
              return (
                <li key={`${food.name}-${food.kind ?? ""}`} className="flex items-baseline gap-1.5 text-xs">
                  <span
                    className={`w-3 shrink-0 text-center font-semibold ${food.kind ? ARROW_COLOR[food.kind] : "text-transparent"}`}
                    aria-label={style?.label}
                  >
                    {style?.arrow ?? "·"}
                  </span>
                  <span className={style?.name || "text-nootr-white"}>{food.name}</span>
                  <span className="shrink-0 tabular-nums text-nootr-faint">{Math.round(food.calories)} kcal</span>
                  <span className="ml-auto shrink-0 tabular-nums text-nootr-faint">
                    {food.previous_quantity && (
                      <>
                        <span>{formatQuantityWithGrams(food.previous_quantity, food.previous_grams)}</span>
                        <span className="mx-1">→</span>
                      </>
                    )}
                    {formatQuantityWithGrams(food.quantity, food.grams)}
                  </span>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </div>
  );
}

/**
 * Noo, a IA do Nootr: a quarta porta das substituições.
 *
 * As três funções manuais continuam sendo o caminho de precisão; aqui a
 * pessoa conta em uma frase o que mudou (em quantas refeições quiser) e o Noo
 * aplica tudo junto, explicando o que fez. Cada mensagem é uma chamada de IA,
 * por isso o limite diário (ver backend/app/services/limits.py).
 */

/** "Noo está digitando…", os mesmos 3 pontinhos pulsantes usados enquanto uma
 * mensagem de verdade está a caminho (ver `sending` mais abaixo), reusado
 * pra fingir a chegada dos 2 primeiros balões em estágios (ver introStep). */
function TypingDots() {
  return (
    <div className="flex items-center gap-2" aria-label="Noo está digitando">
      <Image src="/noo-icon.png" alt="" width={24} height={24} className="shrink-0" />
      <div className="flex items-center gap-1.5 text-nootr-faint">
        {[0, 150, 300].map((delay) => (
          <span
            key={delay}
            className="h-1.5 w-1.5 animate-pulse rounded-full bg-current"
            style={{ animationDelay: `${delay}ms` }}
          />
        ))}
      </div>
    </div>
  );
}

// Tem que ser igual ao fim de _CEIA_QUESTION em backend/app/routes/nootr/noo.py.
const CEIA_QUESTION = "nova refeição (Ceia)?";

export function NooChat({
  token, preloaded, onApplied, meals = [], currentMeals = [], usageVersion = 0, noDiet = false,
}: {
  token: string;
  // Conversa que a página já buscou. Só vale pro token com que foi buscada.
  preloaded?: { token: string; conversation: NooConversation };
  onApplied?: () => void;
  // Dieta ORIGINAL (template, sem ajustes de hoje), só usada pros exemplos
  // da tela vazia, ver buildSuggestions.
  meals?: Meal[];
  // Refeições de HOJE (com ajustes já aplicados), usada só pro checklist
  // inicial ("quais refeições você já fez hoje"): precisa dos IDs reais do
  // day_plan pra poder travar a refeição certa (ver nootrApi.noo.setAlreadyEaten).
  currentMeals?: Meal[];
  // Muda quando o ajuste manual gasta um uso de IA, o limite é o mesmo.
  usageVersion?: number;
  // Sem dieta salva pra hoje: o Noo avisa e leva pra montagem, sem checklist
  // nem campo de mensagem.
  noDiet?: boolean;
}) {
  const SUGGESTIONS = useMemo(() => buildSuggestions(meals), [meals]);
  const [messages, setMessages] = useState<NooMessage[]>([]);
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [loading, setLoading] = useState(true);
  const [remaining, setRemaining] = useState(0);
  const [limit, setLimit] = useState(0);
  const [error, setError] = useState("");
  const [resetting, setResetting] = useState(false);
  // Checklist inicial: null = ainda não perguntamos (mostra o checklist),
  // array = já perguntamos hoje nesta conversa (mesmo vazio).
  const [alreadyEatenIds, setAlreadyEatenIds] = useState<string[] | null>(null);
  const [checklistSelection, setChecklistSelection] = useState<string[]>([]);
  const [checklistSubmitting, setChecklistSubmitting] = useState(false);
  // Revelação em estágios dos 2 primeiros balões do Noo (saudação + checklist),
  // como se ele estivesse digitando e mandando de verdade: 0 = nada ainda,
  // 1 = só a saudação, 2 = os dois. Só anima numa conversa GENUINAMENTE nova
  // (ver useEffect abaixo); numa conversa já em andamento (reabriu a página,
  // ou já respondeu o checklist antes) os balões aparecem prontos, sem
  // replay da animação a cada carregamento.
  const [introStep, setIntroStep] = useState<0 | 1 | 2>(0);
  // Ação destrutiva (desfaz o dia inteiro), então pede confirmação inline
  // antes de executar, em vez de agir no primeiro clique.
  const [confirmingReset, setConfirmingReset] = useState(false);
  // true depois que já decidiu (uma vez) se anima ou não a chegada dos 2
  // primeiros balões, ver o useEffect de introStep. "Reiniciar Noo" zera de
  // novo, pra animar mais uma vez numa conversa genuinamente nova.
  const introDecidedRef = useRef(false);
  const listRef = useRef<HTMLDivElement>(null);
  // Áudio: grava no navegador e manda pro backend transcrever.
  const recorder = useVoiceRecorder({ onAudio: sendAudio, onError: setError });
  // Mensagem escrita ou falada na Homepage, esperando pra ser enviada aqui
  // (só sai depois do checklist inicial, ver o useEffect abaixo).
  const [queued, setQueued] = useState<NooDraft | null>(null);

  useEffect(() => {
    let active = true;
    const request =
      preloaded?.token === token
        ? Promise.resolve(preloaded.conversation)
        : nootrApi.noo.getConversation(token);
    request
      .then((c) => {
        if (!active) return;
        setMessages(c.messages);
        setRemaining(c.remaining);
        setLimit(c.limit);
        setAlreadyEatenIds(c.already_eaten_ids);
      })
      .catch(() => active && setError("Não consegui abrir a conversa com o Noo."))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
    // `preloaded` é só o ponto de partida, não deve recarregar a conversa.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  // Só o contador: a conversa na tela fica como está.
  useEffect(() => {
    if (usageVersion === 0) return;
    let active = true;
    nootrApi.noo
      .getConversation(token)
      .then((c) => {
        if (!active) return;
        setRemaining(c.remaining);
        setLimit(c.limit);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [usageVersion, token]);

  useEffect(() => {
    if (loading || introDecidedRef.current) return;
    introDecidedRef.current = true;
    // Conversa já em andamento (checklist já respondido, ou já tem
    // histórico): os 2 balões são HISTÓRICO, aparecem prontos, sem fingir
    // que estão chegando agora.
    if (alreadyEatenIds !== null || messages.length > 0) {
      setIntroStep(2);
      return;
    }
    // Conversa genuinamente nova: revela em estágios, como se o Noo
    // estivesse digitando e mandando cada balão de verdade.
    const t1 = setTimeout(() => setIntroStep(1), 700);
    const t2 = setTimeout(() => setIntroStep(2), 1900);
    return () => {
      clearTimeout(t1);
      clearTimeout(t2);
    };
  }, [loading, alreadyEatenIds, messages.length]);

  useEffect(() => {
    // Rola só a conversa. scrollIntoView arrastava a página inteira junto e
    // escondia o campo de texto atrás da barra de baixo no celular.
    const list = listRef.current;
    list?.scrollTo({ top: list.scrollHeight, behavior: "smooth" });
  }, [messages, sending, alreadyEatenIds, introStep]);

  function toggleChecklistMeal(id: string) {
    setChecklistSelection((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  }

  async function submitChecklist() {
    if (checklistSubmitting) return;
    setChecklistSubmitting(true);
    setError("");
    try {
      const r = await nootrApi.noo.setAlreadyEaten(token, checklistSelection);
      setAlreadyEatenIds(r.already_eaten_ids);
    } catch {
      setError("Não consegui salvar isso agora, tenta de novo.");
    } finally {
      setChecklistSubmitting(false);
    }
  }

  async function send(content: string) {
    const trimmed = content.trim();
    if (!trimmed || sending || remaining <= 0) return;
    setText("");
    // Otimista: a mensagem da pessoa aparece na hora, a resposta vem depois.
    const optimisticId = `local-${Date.now()}`;
    setMessages((prev) => [...prev, {
      id: optimisticId, role: "user", text: trimmed, changes: null,
      created_at: new Date().toISOString(),
    }]);
    await runTurn(
      () => nootrApi.noo.send(token, trimmed),
      optimisticId,
      () => setText(trimmed),
    );
  }

  /**
   * A parte comum de mandar uma mensagem (digitada ou falada): dispara a
   * chamada, cola a resposta do Noo na conversa e, se der erro, remove a
   * mensagem otimista da pessoa e devolve o que ela tinha (`onFailure`).
   */
  async function runTurn(
    call: () => Promise<NooReply>,
    optimisticId: string,
    onFailure: () => void,
  ) {
    setError("");
    setSending(true);
    try {
      const r = await call();
      setMessages((prev) => [
        // Áudio: troca o placeholder pela transcrição real (o texto que o
        // backend de fato usou como mensagem) e anexa o áudio, pra pessoa
        // poder reouvir e conferir se foi entendido direito.
        ...prev.map((m) =>
          m.id === optimisticId && r.transcript
            ? { ...m, text: r.transcript, audio: r.audio ?? null }
            : m
        ),
        {
          id: `${optimisticId}-a`, role: "assistant" as const, text: r.reply,
          changes: r.day, created_at: new Date().toISOString(),
        },
      ]);
      setRemaining(r.remaining);
      // O dia mudou: quem embute o chat recarrega a dieta.
      if (r.day && onApplied) onApplied();
    } catch (err) {
      setMessages((prev) => prev.filter((m) => m.id !== optimisticId));
      onFailure();
      setError(err instanceof Error ? err.message : "Não consegui falar com o Noo agora.");
    } finally {
      setSending(false);
    }
  }

  async function sendAudio(blob: Blob) {
    const optimisticId = `local-${Date.now()}`;
    setMessages((prev) => [...prev, {
      id: optimisticId, role: "user", text: "🎙️ …", changes: null,
      created_at: new Date().toISOString(),
    }]);
    await runTurn(() => nootrApi.noo.sendAudio(token, blob), optimisticId, () => {});
  }

  function startRecording() {
    if (sending || recorder.recording || remaining <= 0) return;
    setError("");
    void recorder.start();
  }

  useEffect(() => {
    const draft = takeNooDraft();
    if (draft) setQueued(draft);
  }, []);

  useEffect(() => {
    if (!queued || loading || noDiet || alreadyEatenIds === null) return;
    setQueued(null);
    if (remaining <= 0) {
      if (queued.kind === "text") setText(queued.text);
      return;
    }
    if (queued.kind === "text") void send(queued.text);
    else void sendAudio(queued.blob);
    // send/sendAudio mudam a cada render, o gatilho é só a fila liberar.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [queued, loading, alreadyEatenIds]);

  async function handleReset() {
    if (resetting) return;
    setConfirmingReset(false);
    setResetting(true);
    setError("");
    try {
      const r = await nootrApi.noo.reset(token);
      setMessages([]);
      setRemaining(r.remaining);
      setLimit(r.limit);
      // A conversa recomeça do zero: pergunta de novo quais refeições já
      // rolaram hoje (o backend também zera isso, ver reset_day_plan).
      setAlreadyEatenIds(null);
      setChecklistSelection([]);
      // Reanima a chegada dos 2 primeiros balões, é uma conversa nova de
      // verdade (ver useEffect de introStep).
      introDecidedRef.current = false;
      setIntroStep(0);
      // A dieta voltou pro original: quem embute o chat recarrega.
      onApplied?.();
    } catch {
      setError("Não consegui reiniciar o Noo agora.");
    } finally {
      setResetting(false);
    }
  }

  const isEmpty = messages.length === 0;
  const outOfMessages = remaining <= 0 && !loading;
  // Antes de liberar a conversa de verdade, a pessoa precisa responder o
  // checklist inicial (quais refeições já fez hoje), ver alreadyEatenIds.
  const needsChecklist = !loading && !noDiet && alreadyEatenIds === null;

  return (
    <div className="card flex h-[calc(100dvh-17rem)] min-h-[360px] flex-col p-0 sm:h-[min(640px,calc(100dvh-23rem))]">
      <header className="flex items-center gap-3 border-b border-nootr-line px-5 py-3.5">
        <Image src="/noo-icon.png" alt="Noo" width={36} height={36} className="shrink-0" />
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold text-nootr-white">
            Noo
          </p>
          <p className="truncate text-xs text-nootr-faint">Seu companheiro de dieta</p>
        </div>
        {/* No celular o contador e o botão ficam empilhados, senão passam por cima do título. */}
        <div className="flex shrink-0 flex-col items-end gap-1 sm:flex-row sm:items-center sm:gap-3">
          <span className="text-xs tabular-nums text-nootr-faint" title="Usos de IA restantes hoje (Noo e ajustes manuais)">
            {loading ? "…" : `${remaining}/${limit} usos`}
            {!loading && <span className="hidden sm:inline"> restantes</span>}
          </span>
          {!isEmpty && (
            <button
              type="button"
              onClick={() => setConfirmingReset(true)}
              disabled={resetting}
              title="Reiniciar Noo"
              className="tap text-xs text-nootr-faint transition-colors hover:text-nootr-orangeSoft disabled:opacity-50"
            >
              {resetting ? "…" : "Reiniciar Noo"}
            </button>
          )}
        </div>
      </header>

      {confirmingReset && (
        <div className="border-b border-nootr-orange/30 bg-nootr-ember/25 px-5 py-3">
          <p className="text-sm text-nootr-white">Tem certeza?</p>
          <p className="mt-1 text-xs text-nootr-muted">
            Isso limpa esta conversa e desfaz TODAS as alterações de hoje, a dieta volta pro estado
            original (como você montou, sem os ajustes do Noo nem das funções manuais).
          </p>
          <div className="mt-2.5 flex gap-2">
            <button type="button" onClick={handleReset} className="btn-primary px-3 py-1.5 text-xs">
              Sim, reiniciar
            </button>
            <button
              type="button"
              onClick={() => setConfirmingReset(false)}
              className="btn-ghost px-3 py-1.5 text-xs"
            >
              Cancelar
            </button>
          </div>
        </div>
      )}

      <div ref={listRef} className="flex-1 space-y-3 overflow-y-auto overscroll-contain px-4 py-4 sm:px-5">
        {loading && <div className="h-16 animate-pulse rounded-lg bg-nootr-line/40" />}

        {/* As duas primeiras mensagens do Noo (saudação + checklist inicial)
            ficam permanentes no topo da conversa, como se ele tivesse
            mandado de verdade, nunca somem depois que a pessoa manda uma
            mensagem real (ver alreadyEatenIds). O checklist em si só é
            interativo enquanto não foi respondido, depois vira um resumo
            fixo do que foi marcado. Numa conversa GENUINAMENTE nova, os dois
            balões chegam em estágios (ver introStep), com um "digitando"
            entre eles, como se o Noo estivesse mandando de verdade; numa
            conversa já em andamento eles só aparecem prontos. */}
        {!loading && introStep === 0 && <TypingDots />}
        {!loading && introStep >= 1 && (
          <>
            <div className="rise-in flex items-end gap-2">
              <Image src="/noo-icon.png" alt="" width={24} height={24} className="mb-1 shrink-0" />
              <div className="max-w-[85%] rounded-2xl rounded-bl-sm bg-nootr-black px-3.5 py-2.5">
                <p className="text-sm leading-relaxed text-nootr-white">
                  Oi, eu sou Noo, estou aqui para ajudar você com os problemas na dieta.
                </p>
              </div>
            </div>
            {introStep === 1 && <TypingDots />}
          </>
        )}
        {!loading && introStep >= 2 && (
          <>
            <div className="rise-in flex items-end gap-2">
              <Image src="/noo-icon.png" alt="" width={24} height={24} className="mb-1 shrink-0" />
              <div className="max-w-[85%] rounded-2xl rounded-bl-sm bg-nootr-black px-3.5 py-2.5">
                <p className="text-sm leading-relaxed text-nootr-white">
                  {noDiet
                    ? "Você ainda não tem uma dieta salva para que eu possa ajudar."
                    : "Antes de mais nada, me conte quais refeições você já fez hoje."}
                </p>
                {noDiet ? (
                  <Link href="/dieta" className="btn-primary mt-3 block w-full py-2 text-center text-xs">
                    Montar dieta
                  </Link>
                ) : alreadyEatenIds === null ? (
                  <>
                    {currentMeals.length > 0 && (
                      <div className="mt-3 space-y-1.5">
                        {currentMeals.map((m) => {
                          const checked = checklistSelection.includes(m.id);
                          return (
                            <label
                              key={m.id}
                              className="flex cursor-pointer items-center gap-2.5 rounded-lg bg-nootr-ember/20 px-3 py-2 text-sm"
                            >
                              <input
                                type="checkbox"
                                checked={checked}
                                onChange={() => toggleChecklistMeal(m.id)}
                                className="h-4 w-4 accent-nootr-orange"
                              />
                              <span className="text-nootr-white">{m.name}</span>
                              <span className="ml-auto shrink-0 text-xs text-nootr-faint">{m.time}</span>
                            </label>
                          );
                        })}
                      </div>
                    )}
                    <button
                      type="button"
                      onClick={submitChecklist}
                      disabled={checklistSubmitting}
                      className="btn-primary mt-3 w-full py-2 text-xs disabled:opacity-60"
                    >
                      {checklistSubmitting
                        ? "…"
                        : checklistSelection.length
                        ? "Continuar"
                        : "Não comi nada ainda, continuar"}
                    </button>
                  </>
                ) : (
                  <p className="mt-1.5 text-xs text-nootr-faint">
                    {alreadyEatenIds.length > 0
                      ? `Você marcou: ${currentMeals
                          .filter((m) => alreadyEatenIds!.includes(m.id))
                          .map((m) => m.name)
                          .join(", ")}.`
                      : "Você disse que ainda não tinha comido nada."}
                  </p>
                )}
              </div>
            </div>
            {!noDiet && alreadyEatenIds !== null && (
              <div className="flex items-end gap-2">
                <Image src="/noo-icon.png" alt="" width={24} height={24} className="mb-1 shrink-0" />
                <div className="max-w-[85%] rounded-2xl rounded-bl-sm bg-nootr-black px-3.5 py-2.5">
                  <p className="text-sm leading-relaxed text-nootr-white">
                    Perfeito, agora me conta o que aconteceu. Comeu algo fora do plano? Vai comer algo
                    diferente na janta? Acabou algum ingrediente?
                  </p>
                </div>
              </div>
            )}
          </>
        )}

        {!loading && !noDiet && isEmpty && alreadyEatenIds !== null && (
          <div className="flex flex-wrap gap-2 pl-8">
            {SUGGESTIONS.map((s) => (
              <button key={s} type="button" onClick={() => send(s)} className="chip" disabled={outOfMessages}>
                {s}
              </button>
            ))}
          </div>
        )}

        {messages.map((m, index) =>
          m.role === "user" ? (
            <div key={m.id} className="flex items-end justify-end gap-2">
              <div className="max-w-[85%] rounded-2xl rounded-br-sm bg-nootr-orange/90 px-3.5 py-2">
                {m.audio && (
                  // Áudio que a pessoa mandou: dá pra reouvir o que ela falou
                  // e conferir contra a transcrição logo abaixo.
                  <audio
                    controls
                    preload="metadata"
                    src={m.audio}
                    aria-label="Seu áudio"
                    className="mb-1.5 h-9 w-56 max-w-full"
                  />
                )}
                <p className="text-sm text-nootr-white">{m.text}</p>
              </div>
              <span className="icon-plain mb-1">
                <Icon name="user" size={24} />
              </span>
            </div>
          ) : (
            <div key={m.id} className="flex items-end gap-2">
              <Image src="/noo-icon.png" alt="" width={24} height={24} className="mb-1 shrink-0" />
              <div className="max-w-[85%] rounded-2xl rounded-bl-sm bg-nootr-black px-3.5 py-2.5">
                <p className="text-sm leading-relaxed text-nootr-white">{m.text}</p>
                {isDayView(m.changes) && <DayView day={m.changes} />}
                {/* Convite da Ceia (ver _CEIA_QUESTION no backend): só na última
                    mensagem, enquanto a pessoa ainda não respondeu. */}
                {index === messages.length - 1 && m.text.includes(CEIA_QUESTION) && !sending && (
                  <div className="mt-3 flex gap-2">
                    <button type="button" onClick={() => send("Sim")} className="btn-primary px-4 py-1.5 text-sm">
                      Sim
                    </button>
                    <button type="button" onClick={() => send("Não")} className="btn-secondary px-4 py-1.5 text-sm">
                      Não
                    </button>
                  </div>
                )}
              </div>
            </div>
          )
        )}

        {sending && (
          <div className="flex items-center gap-2" aria-label="Noo está pensando">
            <Image src="/noo-icon.png" alt="" width={24} height={24} className="shrink-0" />
            <div className="flex items-center gap-1.5 text-nootr-faint">
              {[0, 150, 300].map((delay) => (
                <span
                  key={delay}
                  className="h-1.5 w-1.5 animate-pulse rounded-full bg-current"
                  style={{ animationDelay: `${delay}ms` }}
                />
              ))}
            </div>
          </div>
        )}
      </div>

      {!noDiet && (
        <footer className="border-t border-nootr-line px-3 py-3 sm:px-5 sm:py-3.5">
          {error && <p className="mb-2 text-xs text-nootr-orangeSoft">{error}</p>}

          {needsChecklist ? (
            <p className="py-1 text-center text-xs text-nootr-faint">
              {queued
                ? "Responda o checklist acima e sua mensagem vai em seguida."
                : "Responda o checklist acima pra começar a conversa."}
            </p>
          ) : outOfMessages ? (
            <div className="rounded-lg bg-nootr-ember/25 px-3.5 py-3 text-center">
              <p className="text-sm text-nootr-white">Você usou todos os seus usos de IA de hoje.</p>
              <p className="mt-1 text-xs text-nootr-muted">
                O limite renova amanhã, ou reinicie o Noo pra ganhar mais uma (só rende bônus algumas
                vezes por dia).
              </p>
            </div>
          ) : recorder.recording ? (
            <RecordingBar seconds={recorder.seconds} onCancel={recorder.cancel} onSend={recorder.stop} />
          ) : (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                send(text);
              }}
              className="flex items-end gap-2"
            >
              <textarea
                className="input-field max-h-32 min-h-[42px] resize-none py-2.5"
                rows={1}
                value={text}
                disabled={sending}
                aria-label="Mensagem para o Noo"
                placeholder="Escreva aqui"
                onChange={(e) => setText(e.target.value)}
                onKeyDown={(e) => {
                  // Enter envia, Shift+Enter quebra linha (padrão de chat).
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    send(text);
                  }
                }}
              />
              {recorder.canRecord && (
                <button
                  type="button"
                  onClick={startRecording}
                  disabled={sending}
                  aria-label="Gravar áudio para o Noo"
                  title="Falar em vez de digitar"
                  className="shrink-0 rounded-lg border border-nootr-line px-3 py-2.5 text-nootr-muted transition-colors hover:border-nootr-orange/50 hover:text-nootr-orangeSoft disabled:opacity-50"
                >
                  <Icon name="mic" size={18} />
                </button>
              )}
              <button type="submit" disabled={sending || !text.trim()} className="btn-primary shrink-0 px-4 py-2.5">
                {sending ? "…" : "Enviar"}
              </button>
            </form>
          )}
        </footer>
      )}
    </div>
  );
}
