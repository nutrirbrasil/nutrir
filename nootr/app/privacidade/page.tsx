import Link from "next/link";
import { pageMetadata } from "@/lib/seo";
import { GA_ID } from "@/lib/consent";
import { SUPPORT_EMAIL } from "@/lib/support";

export const metadata = pageMetadata("/privacidade");

export default function PrivacidadePage() {
  return (
    <article className="mx-auto max-w-2xl">
      <div className="divider-orange mb-4" />
      <h1 className="font-display text-4xl text-nootr-white">Política de privacidade</h1>
      <p className="mt-2 text-xs uppercase tracking-caps text-nootr-faint">
        Última atualização: dezembro de 2026
      </p>

      <div className="prose-legal mt-10">
        <h2>1. Quais dados coletamos</h2>
        <p>
          <strong>Conta:</strong> e-mail e senha (armazenada de forma criptografada pelo nosso
          provedor de autenticação). Se você entrar com o Google, recebemos dele seu nome, e-mail e
          foto de perfil. <strong>Perfil:</strong> nome, país e, se você optar pelo cálculo
          calórico, sexo, idade, peso, altura, nível de atividade física, objetivo e metas.{" "}
          <strong>Preferências e saúde:</strong> alergias, intolerâncias, aversões, alimentos que
          você costuma ter e as observações que escrever, inclusive condições de saúde.{" "}
          <strong>Uso:</strong> dietas, alimentos e receitas que você cria, substituições e os dias
          em que usou o app. <strong>Feedback:</strong> o que você escrever em &ldquo;Fale com a
          gente&rdquo;. <strong>Conversas com o Noo:</strong> suas mensagens de texto e de voz
          e as respostas. <strong>Arquivos:</strong> o conteúdo dos documentos que você importar
          para montar a dieta. <strong>Pagamento:</strong> a situação da sua assinatura (plano,
          validade e o identificador no Stripe). Os dados do cartão são digitados direto no Stripe
          e <strong>o Nootr não os recebe nem guarda</strong>.
        </p>

        <h2>2. Para que usamos</h2>
        <p>
          Para operar o aplicativo: autenticar você, calcular calorias e macros, guardar suas
          dietas, ajustar o seu dia e responder você. <strong>Não vendemos seus dados nem os
          compartilhamos com terceiros para fins de marketing.</strong>
        </p>

        <h2>3. Inteligência artificial</h2>
        <p>
          O Noo (texto e voz), a importação e a geração de dietas, as sugestões de substituição e a
          estimativa de alimentos desconhecidos usam um provedor externo de inteligência
          artificial. Para isso enviamos a ele o necessário para a resposta: suas mensagens e
          áudios, as refeições e metas do dia, alergias, aversões, alimentos disponíveis,
          observações e o texto dos arquivos importados. Não enviamos seu e-mail nem sua senha. As
          respostas geradas podem conter erros. A transcrição dos áudios é feita pelo Google
          (Gemini). O Google pode usar o áudio e o texto transcrito para melhorar os produtos dele,
          e pessoas da equipe dele podem revisar esse conteúdo.
        </p>

        <h2>4. Com quem os dados são compartilhados</h2>
        <p>
          Com os serviços que fazem o app funcionar: o provedor de banco de dados e autenticação
          (Supabase), o processador de pagamentos (Stripe), o serviço de envio de e-mails (Brevo), a
          rede de proteção e entrega do site (Cloudflare), o provedor de hospedagem do servidor, o
          provedor de inteligência artificial, o Google (se você usar o login com
          Google) e o Open Food Facts, que recebe o número do código de barras consultado. Dietas
          geradas pelo Nootr são revisadas por nutricionista parceiro, que vê a dieta, seu e-mail,
          perfil e preferências. Alimentos e receitas que você cria passam por revisão e, se
          aprovados, podem aparecer para outras pessoas, sem seu nome ou e-mail.
        </p>

        <h2>5. Dados sensíveis de saúde</h2>
        <p>
          Peso, altura, hábitos alimentares, alergias e condições de saúde são dados sensíveis.
          Você os fornece voluntariamente e eles são usados para os cálculos e as sugestões do
          aplicativo. O acesso é controlado por conta no banco de dados: outros usuários não veem os
          seus dados, exceto os alimentos e receitas aprovados, como descrito acima.
        </p>

        <h2>6. Onde os dados ficam</h2>
        <p>
          Os dados são armazenados no Supabase, em servidores nos Estados Unidos, com criptografia
          em trânsito (TLS) e em repouso. O provedor de inteligência artificial também pode
          processar dados fora do Brasil.
        </p>

        <h2>7. Por quanto tempo guardamos</h2>
        <p>
          <strong>Conversas e áudios do Noo são apagados automaticamente em até 48 horas.</strong>{" "}
          <strong>O histórico do dia a dia</strong> (a cópia da dieta de cada dia, o registro das
          substituições e as buscas de opções) <strong>é apagado depois de 90 dias.</strong> Os demais
          dados são mantidos enquanto sua conta existir. Contas excluídas têm os dados removidos do
          banco de produção, e cópias de backup expiram conforme a rotina do provedor. O Stripe
          mantém os registros de pagamento pelo prazo exigido por lei.
        </p>

        <h2>8. Seus direitos (LGPD)</h2>
        <p>
          Pela Lei Geral de Proteção de Dados (Lei nº 13.709/2018), você pode pedir acesso,
          correção, portabilidade ou exclusão dos seus dados. Você pode excluir a conta no próprio
          app, em Configurações, ou escrever para{" "}
          <a href={`mailto:${SUPPORT_EMAIL}`} className="text-nootr-orangeSoft hover:underline">
            {SUPPORT_EMAIL}
          </a>
          . A exclusão remove perfil, preferências, dietas, planos do dia, substituições, conversas,
          receitas, alimentos, feedback e o login.
        </p>

        <h2>9. Cookies e rastreamento</h2>
        <p>
          O Nootr não usa cookies de publicidade. Usamos o armazenamento local do navegador para
          manter a sua sessão autenticada, o que é necessário para o app funcionar.
        </p>
        {GA_ID ? (
          <p>
            Se você aceitar o aviso de cookies, usamos o Google Analytics para medir quais páginas
            são visitadas, de que tipo de aparelho e de qual região aproximada. O Google grava
            cookies no seu navegador para isso e pode processar esses dados fora do Brasil. Não
            enviamos a ele seu e-mail, sua dieta, suas conversas nem outros dados do seu perfil.
            Você pode recusar, ou mudar de ideia quando quiser em &ldquo;Cookies&rdquo;, no rodapé.
            Guardamos a sua escolha em um cookie por até 6 meses.
          </p>
        ) : (
          <p>Não usamos rastreadores de terceiros.</p>
        )}

        <h2>10. Alterações e contato</h2>
        <p>
          Se esta política mudar de forma relevante, avisaremos no aplicativo. Dúvidas:{" "}
          <a href={`mailto:${SUPPORT_EMAIL}`} className="text-nootr-orangeSoft hover:underline">
            {SUPPORT_EMAIL}
          </a>
          . Veja também os{" "}
          <Link href="/termos" className="text-nootr-orangeSoft hover:underline">
            Termos de uso
          </Link>
          .
        </p>
      </div>
    </article>
  );
}
