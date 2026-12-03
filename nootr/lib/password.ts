/** Regras para criar ou trocar senha. As mesmas precisam estar no painel do
 * Supabase (Authentication > Providers > Email: mínimo 8, letras e números), que
 * é quem barra de verdade quem chamar a API direto. Quem já tem senha fora da
 * regra continua entrando. */
export const PASSWORD_MIN = 8;

export const PASSWORD_RULES: { label: string; test: (password: string) => boolean }[] = [
  { label: `Pelo menos ${PASSWORD_MIN} caracteres`, test: (p) => p.length >= PASSWORD_MIN },
  // O Supabase só conta letras sem acento, a tela segue a mesma conta.
  { label: "Pelo menos 1 letra", test: (p) => /[a-z]/i.test(p) },
  { label: "Pelo menos 1 número", test: (p) => /[0-9]/.test(p) },
];

export function isValidPassword(password: string): boolean {
  return PASSWORD_RULES.every((rule) => rule.test(password));
}
