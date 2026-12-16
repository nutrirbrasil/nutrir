/**
 * Quem vende a assinatura. A lei do comércio eletrônico (Decreto 7.962/2013) pede
 * nome, CPF ou CNPJ e endereço visíveis no site. Preencher ANTES de cobrar: com o
 * nome vazio, o quadro não aparece nos Termos.
 *
 * Os dados vêm do ambiente porque o repositório é público: nunca escreva os
 * valores aqui. Só funciona em componente de servidor, e os Termos são gerados no
 * build, então mudar o valor pede um build novo.
 */
export const SELLER = {
  name: process.env.SELLER_NAME ?? "",
  document: process.env.SELLER_DOCUMENT ?? "", // ex.: "CNPJ 00.000.000/0001-00"
  address: process.env.SELLER_ADDRESS ?? "",
};
