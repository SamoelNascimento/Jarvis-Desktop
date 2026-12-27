/* Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE. */
import { apiFetch } from './api';

export function isNativeHud(userAgent: string, address: string): boolean {
  try {
    const url = new URL(address);
    return /Windows NT/.test(userAgent) && /Edg\//.test(userAgent)
      && ['localhost', '127.0.0.1'].includes(url.hostname)
      && url.pathname === '/ultron' && url.searchParams.get('app') === '1';
  } catch { return false; }
}

/** Serialize native changes; superseded queued requests never reach Windows. */
export class HudWindowRequests {
  private revision = 0;
  private wanted: boolean | undefined;
  private pending: Promise<any> = Promise.resolve({ native: false });
  constructor(
    private send: (body: Record<string, unknown>) => Promise<any>,
    private epoch: number,
  ) {}
  set(compact: boolean): Promise<any> {
    if (this.wanted === compact) return this.pending;
    this.wanted = compact;
    const revision = ++this.revision;
    this.pending = this.pending.catch(() => {}).then(async () => {
      if (revision !== this.revision) return { native: false, stale: true };
      try { return await this.send({ op: 'window', data: { compact, epoch: this.epoch, revision } }); }
      catch (error) { if (revision === this.revision) this.wanted = undefined; throw error; }
    });
    return this.pending;
  }
}

export const hudWindow = new HudWindowRequests(async body => {
  const response = await apiFetch('/v1/workbench/action', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.detail || 'Não foi possível ajustar a janela.');
  return result;
}, typeof performance !== 'undefined' ? performance.timeOrigin : Date.now());
