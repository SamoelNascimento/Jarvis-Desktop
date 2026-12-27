/* Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE. */
import type { Verdict } from './voiceCheck';

export function isWelcomeGreeting(text: string): boolean {
  return /^\W*ol[áa][\s,.!]+j[áa]rvis\W*$/i.test(text.trim());
}

/** A permissive short/failed voice check cannot automatically launch apps. */
export function verifiedWelcomeSpeaker(verdict?: Verdict): boolean {
  return verdict?.owner === true && verdict.verified === true && !verdict.short;
}
