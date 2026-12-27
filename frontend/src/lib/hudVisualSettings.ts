/* Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE. */
/** Apply the requested redesign once; later explicit choices always survive. */
export function migrateHudVisualSettings(saved: Record<string, unknown>): boolean {
  if (saved.jarvisHudProfile === 2) return false;
  saved.jarvisHudProfile = 2;
  saved.orb = 'hologram';
  return true;
}
