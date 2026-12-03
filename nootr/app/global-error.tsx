"use client";

/** Último recurso: o erro quebrou o próprio layout, então esta tela não conta
 * com o CSS nem com as fontes do app, por isso os estilos vão no elemento. */
export default function GlobalError({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <html lang="pt-BR">
      <body
        style={{
          margin: 0,
          minHeight: "100vh",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          gap: 16,
          padding: 24,
          textAlign: "center",
          background: "#000",
          color: "#fff",
          fontFamily: "system-ui, sans-serif",
        }}
      >
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src="/logo.png" alt="" width={64} height={64} style={{ borderRadius: 16 }} />
        <h1 style={{ margin: 0, fontSize: 22 }}>O Nootr não carregou</h1>
        <p style={{ margin: 0, color: "#a3a3a3", fontSize: 14 }}>Atualize a página para tentar de novo.</p>
        <button
          type="button"
          onClick={reset}
          style={{
            border: 0,
            borderRadius: 8,
            background: "#F76215",
            color: "#fff",
            fontWeight: 600,
            padding: "12px 24px",
            cursor: "pointer",
          }}
        >
          Tentar de novo
        </button>
      </body>
    </html>
  );
}
