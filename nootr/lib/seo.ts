import type { Metadata } from "next";
import { SITE_URL } from "@/lib/site";

// Título e descrição de cada página, num lugar só. O título ganha " | Nootr" no
// fim (ver app/layout.tsx). Só as páginas do site de vendas (`public`) aparecem
// no Google, o resto é o app, atrás de login.

export const SITE_NAME = "Nootr";

export const HOME_TITLE = "Nootr | Ajuste sua dieta aos imprevistos com IA";

/** Imagem que aparece ao compartilhar um link (WhatsApp, Instagram etc). */
export const OG_IMAGE = {
  url: "/og.png",
  width: 1200,
  height: 630,
  alt: "Nootr: comeu fora do plano? O Nootr ajusta o resto do dia.",
};

interface PageSeo {
  title: string;
  description: string;
  public?: boolean;
}

export const PAGES = {
  "/": {
    title: HOME_TITLE,
    description:
      "Comeu fora do plano? Conte ao Nootr e ele recalcula o resto do dia, com calorias e macros no alvo, usando tabelas oficiais de alimentos.",
    public: true,
  },
  "/termos": {
    title: "Termos de uso",
    description:
      "As regras de uso do Nootr: conta, assinatura, precisão dos dados nutricionais e o que o app não substitui.",
    public: true,
  },
  "/privacidade": {
    title: "Política de privacidade",
    description:
      "Quais dados o Nootr coleta, para que usa, com quem compartilha, por quanto tempo guarda e como pedir a exclusão.",
    public: true,
  },
  "/inicio": {
    title: "Início",
    description: "Veja o seu dia no Nootr e conte o que mudou para recalcular as próximas refeições.",
  },
  "/dieta": {
    title: "Minha dieta",
    description: "O plano do dia com refeições e macros. Edite sua dieta ou baixe para imprimir.",
  },
  "/substituir": {
    title: "Noo",
    description: "Conte ao Noo o que você comeu ou o que está faltando e receba o resto do dia ajustado.",
  },
  "/perfil": {
    title: "Perfil",
    description: "Seus dados, meta calórica, macros, alergias e preferências alimentares.",
  },
  "/plano": {
    title: "Assinatura",
    description: "Troque entre o plano mensal e o anual do Nootr.",
  },
  "/configuracoes": {
    title: "Configurações",
    description: "Seu nome, e-mail e senha, sair da conta ou excluir a conta do Nootr.",
  },
  "/receitas": {
    title: "Minhas receitas",
    description: "Os pratos que você salvou para usar nas suas refeições.",
  },
  "/alimentos": {
    title: "Meus alimentos",
    description: "Os alimentos que você criou, para usar e editar quando quiser.",
  },
  "/nootricionista": {
    title: "Nootricionista",
    description: "Acompanhamento com a nutricionista cofundadora do Nootr, com desconto para assinantes.",
  },
  "/suporte": {
    title: "Fale com a gente",
    description: "Envie uma dúvida, um problema ou uma sugestão sobre o Nootr.",
  },
  "/login": {
    title: "Entrar ou criar conta",
    description: "Acesse o Nootr ou crie sua conta para registrar a sua dieta.",
  },
  "/onboarding": {
    title: "Primeiros passos",
    description: "Escolha a assinatura e conte suas preferências para começar a usar o Nootr.",
  },
  "/redefinir-senha": {
    title: "Nova senha",
    description: "Crie uma nova senha para a sua conta do Nootr.",
  },
  "/admin": { title: "Admin", description: "Área restrita do Nootr." },
  "/aprovar": { title: "Fila de revisão", description: "Área restrita de revisão do Nootr." },
} satisfies Record<string, PageSeo>;

export function pageMetadata(path: keyof typeof PAGES): Metadata {
  const page: PageSeo = PAGES[path];
  const shareTitle = path === "/" ? page.title : `${page.title} | ${SITE_NAME}`;
  return {
    title: path === "/" ? { absolute: page.title } : page.title,
    description: page.description,
    robots: { index: !!page.public, follow: !!page.public },
    // O endereço "oficial" das páginas públicas é o do site, mesmo quando abertas no app.
    alternates: page.public ? { canonical: `${SITE_URL}${path}` } : undefined,
    openGraph: {
      type: "website",
      locale: "pt_BR",
      siteName: SITE_NAME,
      title: shareTitle,
      description: page.description,
      url: page.public ? `${SITE_URL}${path}` : undefined,
      images: [OG_IMAGE],
    },
    twitter: {
      card: "summary_large_image",
      title: shareTitle,
      description: page.description,
      images: [OG_IMAGE.url],
    },
  };
}
