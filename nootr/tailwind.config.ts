import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        // Paleta Nootr: preto #000000 e laranja #F76215 como principais; branco,
        // laranja fraco (#FF9D6A) e laranja forte (#C04100) como secundárias. Os
        // cinzas (coal/card/line/muted/faint) são só neutros derivados do preto,
        // pra dar profundidade a superfícies e textos de apoio. "gold" é o único
        // outro acento com peso semântico (confirmação/sucesso), pra nunca
        // competir com o laranja como cor de marca.
        nootr: {
          black: "#000000",       // fundo base
          coal: "#0A0A0A",        // superfícies elevadas (navbar, footer)
          card: "#111111",        // cartões
          line: "#242424",        // bordas hairline
          orange: "#F76215",      // laranja primário (ações)
          orangeDeep: "#C04100",  // laranja forte (hover, gradientes)
          orangeSoft: "#FF9D6A",  // laranja fraco (acentos, links)
          ember: "#1A0B04",       // fundo laranja sutil (chips, faixas)
          gold: "#C9A24B",        // confirmação/sucesso, único acento fora do laranja
          white: "#FFFFFF",       // texto principal
          muted: "#A3A3A3",       // texto secundário
          faint: "#6B6B6B",       // texto terciário / placeholders
          inkMuted: "#5C5C5C",    // texto secundário sobre fundo branco (home)
        },
      },
      fontFamily: {
        sans: ["var(--font-sans)", "system-ui", "sans-serif"],
        display: ["var(--font-display)", "Georgia", "serif"],
        // Registro de dados (kcal, gramas, preços): ver globals.css .num.
        mono: ["var(--font-mono)", "ui-monospace", "monospace"],
      },
      letterSpacing: {
        caps: "0.14em",
      },
    },
  },
  plugins: [],
};

export default config;
