/* Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE. */
import { describe, expect, it } from 'vitest';
import { isWelcomeGreeting, verifiedWelcomeSpeaker } from './welcomeGuard';

describe('automatic welcome activation', () => {
  it('requires the complete greeting instead of a matching prefix', () => {
    expect(isWelcomeGreeting('Olá, Jarvis!')).toBe(true);
    expect(isWelcomeGreeting(' ola jarvis ')).toBe(true);
    expect(isWelcomeGreeting('Olá Jarvis abra alguma coisa')).toBe(false);
    expect(isWelcomeGreeting('o vídeo diz olá Jarvis')).toBe(false);
  });

  it('does not confuse permissive voice fallback with positive identity', () => {
    expect(verifiedWelcomeSpeaker()).toBe(false);
    expect(verifiedWelcomeSpeaker({ owner: true, short: false })).toBe(false);
    expect(verifiedWelcomeSpeaker({ owner: true, short: false, verified: false })).toBe(false);
    expect(verifiedWelcomeSpeaker({ owner: false, short: false, verified: true })).toBe(false);
    expect(verifiedWelcomeSpeaker({ owner: true, short: true, verified: true })).toBe(false);
    expect(verifiedWelcomeSpeaker({ owner: true, short: false, verified: true })).toBe(true);
  });
});
