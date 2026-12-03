/** Erros do login (Supabase Auth vêm em inglês) em português. */
const MESSAGES: Record<string, string> = {
  invalid_credentials: "E-mail ou senha incorretos.",
  email_not_confirmed: "Confirme seu e-mail antes de entrar. Procure a mensagem na caixa de entrada e no spam.",
  user_already_exists: "Já existe uma conta com esse e-mail. Entre ou use \"Esqueci minha senha\".",
  email_exists: "Já existe uma conta com esse e-mail. Entre ou use \"Esqueci minha senha\".",
  // A tela já barra pela lista de requisitos (lib/password.ts), isto é a rede de segurança.
  weak_password: "O servidor não aceitou essa senha. Escolha outra.",
  same_password: "A nova senha precisa ser diferente da anterior.",
  email_address_invalid: "Esse e-mail não é válido.",
  email_address_not_authorized: "Não conseguimos enviar e-mail para esse endereço agora. Fale com a gente.",
  validation_failed: "Confira o e-mail e a senha digitados.",
  over_email_send_rate_limit: "Muitos e-mails em pouco tempo. Aguarde alguns minutos e tente de novo.",
  over_request_rate_limit: "Muitas tentativas. Aguarde um momento e tente de novo.",
  signup_disabled: "Novos cadastros estão desativados no momento.",
  user_banned: "Essa conta está bloqueada. Fale com a gente.",
  otp_expired: "O link expirou. Peça um novo.",
  session_not_found: "O link expirou. Peça um novo.",
  session_expired: "O link expirou. Peça um novo.",
};

export function authErrorMessage(err: unknown): string {
  const { code, name } = (err ?? {}) as { code?: string; name?: string };
  if (name === "AuthRetryableFetchError") return "Sem conexão. Verifique sua internet e tente de novo.";
  return (code && MESSAGES[code]) || "Não foi possível concluir agora. Tente de novo em instantes.";
}
