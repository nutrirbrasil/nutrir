/** Marca que a pessoa chegou pelo link de "Esqueci minha senha", o único caso em
 * que a senha pode ser trocada sem digitar a atual. Vale por 15 minutos e só
 * nesta aba. É a trava da tela: a do servidor é a opção "exigir senha atual"
 * do Supabase. */
const KEY = "nootr_recuperacao";
const VALID_MS = 15 * 60 * 1000;

export function markRecovery() {
  try {
    sessionStorage.setItem(KEY, String(Date.now()));
  } catch {
    // Sem armazenamento: a tela de nova senha pede para refazer o link.
  }
}

export function isRecovery(): boolean {
  try {
    const at = Number(sessionStorage.getItem(KEY));
    return at > 0 && Date.now() - at < VALID_MS;
  } catch {
    return false;
  }
}

export function clearRecovery() {
  try {
    sessionStorage.removeItem(KEY);
  } catch {
    // nada a limpar
  }
}
