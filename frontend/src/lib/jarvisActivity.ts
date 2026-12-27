/* Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE. */
export type DesktopActivity = { online: boolean; routine: boolean; speaking: boolean; music: boolean; cancelling: boolean };
export const EMPTY_ACTIVITY: DesktopActivity = { online: false, routine: false, speaking: false, music: false, cancelling: false };
export function activityView(phase: string, remote: DesktopActivity, textBusy = false) {
  const active = phase === 'thinking' || phase === 'speaking' || textBusy || remote.routine || remote.speaking;
  const label = remote.cancelling ? 'Cancelando atividade…' : remote.routine ? (remote.speaking ? 'Lendo seu resumo' : 'Resumo em andamento') : textBusy ? 'Processando texto' : remote.speaking ? 'Falando, senhor' : '';
  const displayPhase = remote.speaking ? 'speaking' : remote.routine || textBusy ? 'thinking' : phase;
  return { phase: displayPhase, active: active || remote.cancelling, music: remote.music, label, cancelling: remote.cancelling };
}
