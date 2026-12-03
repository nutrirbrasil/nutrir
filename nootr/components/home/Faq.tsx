import { Reveal } from "./Reveal";

const FAQ = [
  {
    q: "Pra quem é o Nootr?",
    a: "Para qualquer pessoa que está buscando melhorar sua vida através da alimentação, desde quem está tentando seguir um plano alimentar e tem problemas com as dificuldades do mundo real, até quem já tem a alimentação como parte da rotina e, mesmo sem dificuldades, sabe que imprevistos acontecem.",
  },
  {
    q: "O Nootr substitui a minha nutricionista?",
    a: "Não, e nem tenta. O Nootr trabalha em cima da dieta que você já tem, montada por profissional ou por você. Ele resolve a matemática das trocas do dia a dia, e a estratégia da dieta continua sendo da sua nutricionista. Você pode inclusive importar o PDF do plano alimentar direto no app.",
  },
  {
    q: "Os valores de calorias e macros são confiáveis?",
    a: "Sim. O Nootr reconhece alimentos caseiros, pratos compostos e produtos industrializados, inclusive por código de barras, e calcula calorias, proteínas, carboidratos e gorduras com base em tabelas de composição de alimentos oficiais, como a TACO. Nada de estimativa genérica de IA.",
  },
  {
    q: "Qual a diferença do Nootr pro ChatGPT ou Claude?",
    a: "Uma IA de chat começa do zero a cada conversa e estima as calorias com dados aproximados, então o número pode mudar de uma resposta para outra. O Nootr parte da sua dieta e da sua meta, usa tabelas oficiais de composição de alimentos e deixa a conta para um motor de cálculo elaborado: a IA é apenas uma parte pequena da engrenagem que está por trás do Nootr.",
  },
  {
    q: "Como o ajuste do dia funciona na prática?",
    a: "Você conta o que mudou ou vai mudar numa refeição. O Nootr recalcula as quantidades das outras refeições para o dia fechar na sua meta e mostra o antes e o depois, item por item. Quando só mudar a quantidade não basta, ele pode adicionar um alimento ou até uma refeição extra.",
  },
  {
    q: "Preciso pesar e registrar tudo o que como?",
    a: "Não. O Nootr não é um diário alimentar de uso contínuo. Você monta sua dieta uma vez e só interage quando algo sai do plano. Nos dias em que tudo correu como previsto, não há nada para registrar.",
  },
  {
    q: "E se eu não gostar da alteração?",
    a: "Nada é definitivo. O ajuste vale só para o dia de hoje e a sua dieta base não muda, então amanhã você volta ao plano normal. Se não gostou do resultado, você pode enviar uma nova mensagem pedindo para ajustar da sua maneira ou ainda reiniciar o Noo: ele desfaz todos os ajustes e devolve a dieta original, e aí você pode contar de novo do jeito que preferir.",
  },
  {
    q: "Posso cancelar a qualquer momento?",
    a: "Sim. Não há fidelidade e nem taxa de cancelamento: você cancela quando quiser, interrompendo a renovação automática, e o acesso continua até o fim do período que já foi pago.",
  },
];

export function Faq() {
  return (
    <div className="mx-auto max-w-3xl">
      <Reveal>
        <p className="num text-[10px] uppercase tracking-caps text-nootr-orangeSoft">Nootr | Perguntas Frequentes | FAQ</p>
        <h2 className="mt-3 font-display text-3xl leading-tight text-nootr-white sm:text-4xl">
          O que você provavelmente quer saber
        </h2>
      </Reveal>
      <div className="mt-8 divide-y divide-nootr-line border-y border-nootr-line">
        {FAQ.map((item, i) => (
          <Reveal key={item.q} delay={i * 60}>
            <details className="group">
              <summary className="flex cursor-pointer list-none items-center justify-between gap-4 py-5 text-[15px] font-semibold text-nootr-white [&::-webkit-details-marker]:hidden">
                {item.q}
                <span className="shrink-0 font-display text-2xl text-nootr-orangeSoft transition-transform duration-300 group-open:rotate-45">
                  +
                </span>
              </summary>
              <p className="rise-in pb-6 pr-10 text-sm leading-relaxed text-nootr-muted">{item.a}</p>
            </details>
          </Reveal>
        ))}
      </div>
    </div>
  );
}
