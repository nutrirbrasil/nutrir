"use client";

import { useEffect, useRef, useState } from "react";

/**
 * Decodifica o áudio gravado e mede o pico de amplitude, pra pegar dois
 * jeitos de gravação ruim ANTES de mandar pro Gemini: (1) corrompida (o
 * decode falha) e (2) sem som de verdade (pico bem abaixo de qualquer fala
 * audível, mesmo baixinho). -50dB de pico é a régua: fala captada de
 * qualquer jeito minimamente razoável passa disso, silêncio/ruído de fundo
 * puro não passa.
 */
async function analyzeRecording(blob: Blob): Promise<{ ok: true } | { ok: false; reason: "corrupted" | "silent" }> {
  try {
    const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    const ctx = new AudioCtx();
    const buffer = await ctx.decodeAudioData(await blob.arrayBuffer());
    ctx.close();
    let peak = 0;
    for (let ch = 0; ch < buffer.numberOfChannels; ch++) {
      const data = buffer.getChannelData(ch);
      for (let i = 0; i < data.length; i++) {
        const abs = Math.abs(data[i]);
        if (abs > peak) peak = abs;
      }
    }
    return peak > 0.003 ? { ok: true } : { ok: false, reason: "silent" };
  } catch {
    return { ok: false, reason: "corrupted" };
  }
}

/**
 * Gravação de voz pelo MediaRecorder, usada no chat do Noo e na Homepage.
 * `onAudio` só é chamado com uma gravação válida (ver analyzeRecording).
 */
export function useVoiceRecorder({
  onAudio,
  onError,
}: {
  onAudio: (blob: Blob) => void;
  onError: (message: string) => void;
}) {
  const [recording, setRecording] = useState(false);
  // Segundos gravados, só pra mostrar o cronômetro na barra de gravação.
  const [seconds, setSeconds] = useState(0);
  // Detectado só depois de montar: no SSR não existe navigator, e navegador
  // sem MediaRecorder (ou página sem HTTPS) não deve mostrar o botão.
  const [canRecord, setCanRecord] = useState(false);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  // true entre clicar em "cancelar" e o MediaRecorder de fato parar: o
  // onstop precisa saber que é pra descartar o áudio em vez de mandar.
  const cancelledRef = useRef(false);
  // O onstop roda bem depois do start: guarda sempre os callbacks mais novos.
  const callbacksRef = useRef({ onAudio, onError });
  callbacksRef.current = { onAudio, onError };

  useEffect(() => {
    if (!recording) return;
    setSeconds(0);
    const interval = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(interval);
  }, [recording]);

  useEffect(() => {
    setCanRecord(
      typeof window !== "undefined" &&
        typeof window.MediaRecorder !== "undefined" &&
        !!navigator.mediaDevices?.getUserMedia
    );
  }, []);

  // Se o componente sair da tela no meio de uma gravação, o microfone
  // continuaria aberto: solta as tracks e para o recorder. O `onstop` é
  // desligado antes pra uma tela desmontada não disparar um envio (e o gasto
  // de uma mensagem) por um áudio que ninguém vai ver.
  useEffect(() => {
    return () => {
      const recorder = recorderRef.current;
      if (!recorder) return;
      recorder.onstop = null;
      if (recorder.state !== "inactive") recorder.stop();
      recorder.stream.getTracks().forEach((t) => t.stop());
      recorderRef.current = null;
    };
  }, []);

  async function start() {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      // Bitrate reduzido de propósito: é voz falada, não música, e o áudio
      // fica guardado junto da mensagem pra reouvir (ver noo_messages.audio).
      // 32kbps é o mínimo recomendado pro Opus manter voz clara (abaixo
      // disso arrisca prejudicar a própria transcrição), um recado de 1
      // minuto ainda fica em ~240KB, bem abaixo do ~1MB do padrão do Chrome.
      const recorder = new MediaRecorder(stream, { audioBitsPerSecond: 32000 });
      chunksRef.current = [];
      recorder.ondataavailable = (e) => e.data.size > 0 && chunksRef.current.push(e.data);
      recorder.onstop = async () => {
        // Solta o microfone assim que para, senão o indicador de gravação do
        // navegador fica aceso mesmo com a tela já parada.
        stream.getTracks().forEach((t) => t.stop());
        if (cancelledRef.current) {
          cancelledRef.current = false;
          chunksRef.current = [];
          return;
        }
        const blob = new Blob(chunksRef.current, { type: recorder.mimeType });
        chunksRef.current = [];
        if (blob.size === 0) return;
        // Confere se deu pra gravar som de verdade ANTES de gastar uma
        // mensagem: às vezes a captura do microfone sai corrompida ou
        // silenciosa (falha de hardware/driver, não é bug do app), e nesses
        // casos o Gemini pode "alucinar" uma frase que ninguém falou em vez
        // de admitir que não ouviu nada. Barra isso aqui, com uma mensagem
        // que a pessoa consegue agir (ela sabe se o mic dela está ok).
        const check = await analyzeRecording(blob);
        if (!check.ok) {
          callbacksRef.current.onError(
            check.reason === "corrupted"
              ? "Não consegui processar esse áudio, tenta gravar de novo."
              : "Não captei nenhum som nesse áudio. Verifique se o microfone está funcionando e tente de novo, falando mais perto dele."
          );
          return;
        }
        callbacksRef.current.onAudio(blob);
      };
      recorderRef.current = recorder;
      recorder.start();
      setRecording(true);
    } catch {
      callbacksRef.current.onError("Não consegui acessar o microfone. Confira a permissão do navegador.");
    }
  }

  function stop() {
    recorderRef.current?.stop();
    recorderRef.current = null;
    setRecording(false);
  }

  // Descarta a gravação em andamento, sem transcrever nem gastar mensagem do
  // limite diário, pro caso da pessoa mudar de ideia no meio da fala.
  function cancel() {
    cancelledRef.current = true;
    stop();
  }

  return { canRecord, recording, seconds, start, stop, cancel };
}
