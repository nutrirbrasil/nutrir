import Link from "next/link";
import { pageMetadata } from "@/lib/seo";
import { SELLER } from "@/lib/company";
import { SUPPORT_EMAIL } from "@/lib/support";
import { ANNUAL_TOTAL, PAYMENT_GRACE_DAYS, PLAN_PRICES, formatCurrency } from "@/lib/plan";

export const metadata = pageMetadata("/termos");

export default function TermosPage() {
  return (
    <article className="mx-auto max-w-2xl">
      <div className="divider-orange mb-4" />
      <h1 className="font-display text-4xl text-nootr-white">Termos de uso</h1>
      <p className="mt-2 text-xs uppercase tracking-caps text-nootr-faint">
        Última atualização: dezembro de 2026
      </p>

      <div className="prose-legal mt-10">
        <h2>1. O que é o Nootr</h2>
        <p>
          O Nootr é um aplicativo de organização alimentar: você monta sua dieta, registra o que
          comeu fora do plano e recebe sugestões de ajuste para o restante do dia, com base em uma
          ampla base de dados nutricionais.
        </p>

        <h2>2. O Nootr não substitui um profissional de saúde</h2>
        <p>
          As informações e cálculos exibidos pelo Nootr (incluindo estimativas de calorias por
          Harris-Benedict e Mifflin-St Jeor e valores nutricionais da nossa base de dados) têm caráter
          exclusivamente informativo e educacional. Eles <strong>não constituem orientação
          nutricional, prescrição dietética nem aconselhamento médico</strong>. Consulte sempre
          um(a) nutricionista ou médico(a) antes de iniciar, alterar ou interromper qualquer plano
          alimentar, especialmente em caso de gestação, condições clínicas, transtornos
          alimentares ou uso de medicamentos.
        </p>

        <h2>3. Conta e responsabilidades</h2>
        <p>
          O Nootr é destinado exclusivamente a <strong>maiores de 18 anos</strong>. Ao criar uma
          conta, você declara que tem essa idade.
        </p>
        <p>
          Para usar o Nootr você precisa criar uma conta, com e-mail e senha ou entrando com a
          sua conta Google. Você é responsável por manter a confidencialidade das suas credenciais e pela veracidade dos dados que
          informa (peso, altura, idade e alimentos registrados). Reservamo-nos o direito de
          suspender contas que violem estes termos ou façam uso abusivo do serviço.
        </p>

        <h2>4. Assinatura e preços</h2>
        <p>
          O Nootr é oferecido por assinatura, com os mesmos recursos nos dois planos:
        </p>
        <ul>
          <li>
            <strong>Mensal:</strong> {formatCurrency(PLAN_PRICES.mensal)} por mês.
          </li>
          <li>
            <strong>Anual:</strong> {formatCurrency(ANNUAL_TOTAL)} por ano, cobrados de uma só vez.
          </li>
        </ul>
        <p>
          O pagamento é feito com cartão, em ambiente do Stripe. <strong>A assinatura se renova
          automaticamente</strong> ao fim de cada mês ou ano, pelo preço vigente, até você
          cancelar. Se o preço mudar, avisaremos por e-mail antes da renovação em que ele passa a
          valer, e você poderá cancelar. Funções que usam inteligência artificial têm limite de uso
          diário.
        </p>
        <p>
          Na troca do mensal para o anual, o valor que sobrou do mês pago é abatido e a diferença é
          cobrada na hora. Na troca do anual para o mensal, o novo plano vale ao fim do período já
          pago.
        </p>

        <h2>5. Cancelamento e reembolso</h2>
        <p>
          Você cancela quando quiser, no app, em <strong>Assinatura</strong>. O acesso continua até
          o fim do período já pago e não há nova cobrança.
        </p>
        <p>
          <strong>Arrependimento em 7 dias:</strong> como a compra é feita pela internet, você pode
          desistir em até 7 dias corridos da contratação e receber de volta o valor integral
          (art. 49 do Código de Defesa do Consumidor). Basta escrever para{" "}
          <a href={`mailto:${SUPPORT_EMAIL}`} className="text-nootr-orangeSoft hover:underline">
            {SUPPORT_EMAIL}
          </a>{" "}
          usando o e-mail da sua conta. O estorno é feito no mesmo cartão, no prazo da operadora.
          Passados os 7 dias, não há devolução proporcional, inclusive no plano anual, salvo nos
          casos previstos em lei.
        </p>
        <p>
          Excluir a conta cancela a assinatura na hora e encerra o acesso.
        </p>

        <h2>6. Pagamento que não passa</h2>
        <p>
          Se a renovação falhar, as funções pagas ficam bloqueadas até o pagamento. Você tem{" "}
          {PAYMENT_GRACE_DAYS} dias para pagar ou trocar o cartão; depois disso, a assinatura é
          cancelada.
        </p>

        <h2>7. Precisão dos dados nutricionais</h2>
        <p>
          Os valores nutricionais vêm de uma base de dados nutricionais e de estimativas de porções
          caseiras (aproximações). Valores reais variam conforme marca, preparo e porção. O Nootr
          não garante exatidão absoluta dos números exibidos.
        </p>

        <h2>8. Propriedade intelectual</h2>
        <p>
          O software, a marca e o design do Nootr são de propriedade dos seus desenvolvedores. Os
          dados nutricionais utilizados vêm de fontes públicas, utilizadas conforme sua
          disponibilização.
        </p>

        <h2>9. Limitação de responsabilidade</h2>
        <p>
          O Nootr é fornecido &quot;como está&quot;. Na máxima extensão permitida pela lei, não nos
          responsabilizamos por danos decorrentes de decisões alimentares ou de saúde tomadas com
          base nas informações do aplicativo, nem por indisponibilidades temporárias do serviço.
        </p>

        <h2>10. Alterações</h2>
        <p>
          Estes termos podem ser atualizados. Mudanças relevantes serão comunicadas no próprio
          aplicativo. O uso continuado após a atualização significa concordância com a nova versão.
        </p>

        <h2>11. Contato</h2>
        {SELLER.name ? (
          <p>
            <strong>Responsável pelo Nootr:</strong> {SELLER.name}, {SELLER.document},{" "}
            {SELLER.address}.
          </p>
        ) : null}
        <p>
          Dúvidas sobre estes termos:{" "}
          <a href={`mailto:${SUPPORT_EMAIL}`} className="text-nootr-orangeSoft hover:underline">
            {SUPPORT_EMAIL}
          </a>
          . Veja também a nossa{" "}
          <Link href="/privacidade" className="text-nootr-orangeSoft hover:underline">
            Política de privacidade
          </Link>
          .
        </p>
      </div>
    </article>
  );
}
