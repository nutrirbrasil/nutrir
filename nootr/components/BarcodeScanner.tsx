"use client";

import { useEffect, useRef, useState } from "react";

// A API BarcodeDetector ainda não está nos tipos padrão do TS/DOM.
interface DetectedBarcode {
  rawValue: string;
}
interface BarcodeDetectorLike {
  detect(source: CanvasImageSource): Promise<DetectedBarcode[]>;
}
declare global {
  interface Window {
    BarcodeDetector?: new (options?: { formats?: string[] }) => BarcodeDetectorLike;
  }
}

/**
 * Escaneia um código de barras pela câmera (traseira, quando disponível).
 * Só deve ser montado em contexto mobile com suporte a BarcodeDetector,
 * o chamador é responsável por essa checagem (ver lib/device.ts).
 */
export function BarcodeScanner({
  onDetected,
  onClose,
}: {
  onDetected: (code: string) => void;
  onClose: () => void;
}) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let stopped = false;
    let rafId: number;

    async function start() {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: { ideal: "environment" } },
        });
        if (stopped) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        streamRef.current = stream;
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          await videoRef.current.play();
        }

        // Chrome/Android tem o detector nativo. Safari do iPhone não tem: usa o
        // polyfill (ZXing em WebAssembly), carregado só quando precisa.
        let Detector = window.BarcodeDetector;
        if (!Detector) {
          try {
            const mod = await import("barcode-detector/ponyfill");
            Detector = mod.BarcodeDetector as unknown as typeof Detector;
          } catch {
            setError("Não foi possível carregar o leitor de código de barras. Verifique sua conexão.");
            return;
          }
        }
        if (stopped || !Detector) return;
        const detector = new Detector({
          formats: ["ean_13", "ean_8", "upc_a", "upc_e", "code_128"],
        });

        const tick = async () => {
          if (stopped || !videoRef.current) return;
          try {
            const codes = await detector.detect(videoRef.current);
            if (codes.length > 0) {
              onDetected(codes[0].rawValue);
              return; // para o loop; o chamador fecha o scanner
            }
          } catch {
            // frame ilegível, ignora e tenta o próximo
          }
          rafId = requestAnimationFrame(tick);
        };
        rafId = requestAnimationFrame(tick);
      } catch {
        setError("Não foi possível acessar a câmera. Verifique a permissão do navegador.");
      }
    }

    void start();
    return () => {
      stopped = true;
      cancelAnimationFrame(rafId);
      streamRef.current?.getTracks().forEach((t) => t.stop());
    };
  }, [onDetected]);

  return (
    <div className="fixed inset-0 z-[100] flex flex-col bg-black">
      <video ref={videoRef} className="absolute inset-0 h-full w-full object-cover" muted playsInline />
      <div className="relative z-10 flex items-center justify-between bg-gradient-to-b from-black/80 to-transparent p-4 pt-[max(1rem,env(safe-area-inset-top))]">
        <p className="text-sm font-semibold text-white">Aponte para o código de barras</p>
        <button
          type="button"
          onClick={onClose}
          aria-label="Fechar câmera"
          className="flex h-10 w-10 items-center justify-center rounded-full bg-black/60 text-xl text-white"
        >
          ×
        </button>
      </div>
      {error ? (
        <p className="relative z-10 m-auto max-w-xs px-4 text-center text-sm text-nootr-orangeSoft">{error}</p>
      ) : (
        <div className="pointer-events-none relative z-10 m-auto h-40 w-[80%] max-w-sm rounded-2xl border-2 border-nootr-orange shadow-[0_0_0_9999px_rgba(0,0,0,0.5)]" />
      )}
    </div>
  );
}
