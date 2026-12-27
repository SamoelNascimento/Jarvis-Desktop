/* Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE. */
export type AutoStartMicInput = {
  autoListen: boolean;
  tourOpen: boolean;
  onPhone: boolean;
  alreadyAttempted: boolean;
  micActive: boolean;
};

/**
 * Decide whether the HUD should automatically open the microphone on mount or
 * when returning from the onboarding tour. Uses `alreadyAttempted` so a manual
 * mute/stop by the user is respected for the rest of the session.
 */
export function shouldAutoStartMic({
  autoListen,
  tourOpen,
  onPhone,
  alreadyAttempted,
  micActive,
}: AutoStartMicInput): boolean {
  if (!autoListen) return false;
  if (tourOpen || onPhone || alreadyAttempted || micActive) return false;
  return true;
}

/**
 * Standby hint shown in the empty transcript area so new users know how to
 * talk either by hotkey/orb or with Hands-free enabled.
 */
export function transcriptStandbyHint(autoListen: boolean, wakeWord: boolean): string {
  if (autoListen) {
    return wakeWord
      ? 'Diga “Jarvis” e faça seu pedido, senhor. Você também pode pressionar Espaço ou digitar abaixo.'
      : 'Mãos livres ativo. Fale quando quiser ou digite abaixo, senhor.';
  }
  return 'Pressione Espaço ou clique na esfera para falar, senhor. Você também pode digitar abaixo.';
}
