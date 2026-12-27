/* Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE. */
/** Expensive particle rendering is demand-driven at rest; CSS keeps calm motion. */
export class OrbRenderBudget {
  private lastDraw = -Infinity;
  private signature = '';
  private dirty = true;
  private wasActive = false;
  private settleUntil = 0;
  invalidate() { this.dirty = true; }
  accept(now: number, active: boolean, visible: boolean, signature = '', settle = true): boolean {
    if (!visible) { this.dirty = true; this.lastDraw = -Infinity; return false; }
    if (signature !== this.signature || active !== this.wasActive) this.dirty = true;
    this.signature = signature; this.wasActive = active;
    if (this.dirty) this.settleUntil = now + (settle ? 360 : 0);
    const animating = active || now < this.settleUntil;
    if (!this.dirty && (!animating || now - this.lastDraw < 1000 / 30 - .01)) return false;
    this.dirty = false; this.lastDraw = now; return true;
  }
}
/** Canvas only; text retains native resolution. */
export function orbPixelRatio(devicePixelRatio: number): number {
  return Math.min(devicePixelRatio || 1, 1.25);
}
