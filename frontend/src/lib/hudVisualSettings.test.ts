/* Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE. */
import { describe, expect, it } from 'vitest';
import { migrateHudVisualSettings } from './hudVisualSettings';

describe('requested technical HUD profile', () => {
  it('introduces the reactor once and preserves voice, model and custom preferences', () => {
    const saved={orb:'neural',model:'qwen3.5:2b',lang:'pt-BR',autoListen:false,creator:'Teste',accent:'violet',rate:.9};
    expect(migrateHudVisualSettings(saved)).toBe(true);
    expect(saved).toEqual({orb:'hologram',jarvisHudProfile:2,model:'qwen3.5:2b',lang:'pt-BR',autoListen:false,creator:'Teste',accent:'violet',rate:.9});
  });
  it('preserves a later explicit choice of either previous visual style', () => {
    for(const orb of ['neural','classic','reactor','hologram']) {
      const saved={orb,jarvisHudProfile:2};
      expect(migrateHudVisualSettings(saved)).toBe(false);
      expect(saved.orb).toBe(orb);
    }
  });
});
