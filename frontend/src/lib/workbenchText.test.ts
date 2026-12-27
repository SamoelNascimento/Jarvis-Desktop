/* Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE. */
import { describe, it, expect, vi } from 'vitest';
import { streamWorkbenchText } from './workbenchText';
import { apiFetch } from './api';
vi.mock('./api', () => ({ apiFetch: vi.fn() }));
const fetchMock = vi.mocked(apiFetch);
const bytes = new TextEncoder();
const lines = (...events: unknown[]) => events.map(x => JSON.stringify(x)).join('\n') + '\n';
function response(text: string, fragment = 7) {
  const data = bytes.encode(text);
  return new Response(new ReadableStream({ start(controller) {
    for (let i = 0; i < data.length; i += fragment) controller.enqueue(data.slice(i,i+fragment));
    controller.close();
  } }));
}
describe('workbench incremental text', () => {
  it('assembles split UTF-8 and NDJSON without losing accents or line breaks', async () => {
    fetchMock.mockResolvedValueOnce(response(lines({ type: 'start', result: { text: '' } }, { type: 'delta', field: 'text', text: 'Tradução: ação\n' }, { type: 'delta', field: 'text', text: 'concluída.' }, { type: 'done' }), 1));
    const events: string[] = [];
    const result = await streamWorkbenchText({ op: 'translate' }, e => events.push(e.type));
    expect(result.text).toBe('Tradução: ação\nconcluída.');
    expect(events).toContain('delta');
    expect(events[events.length-1]).toBe('done');
  });
  it('retains initial findings while adding model analysis', async () => {
    fetchMock.mockResolvedValueOnce(response(lines({ type: 'start', result: { findings: ['local'] } }, { type: 'delta', field: 'analysis', text: 'fix' }, { type: 'done' })));
    expect(await streamWorkbenchText({}, () => {})).toEqual({ findings: ['local'], analysis: 'fix' });
  });
  it('does not treat an interrupted response as complete', async () => {
    fetchMock.mockResolvedValueOnce(response(lines({ type: 'delta', field: 'text', text: 'partial' })));
    await expect(streamWorkbenchText({}, () => {})).rejects.toThrow('parcial');
  });
  it('surfaces model error without claiming completion', async () => {
    fetchMock.mockResolvedValueOnce(response(lines({ type: 'error', message: 'Modelo indisponível' })));
    await expect(streamWorkbenchText({}, () => {})).rejects.toThrow('Modelo indisponível');
  });
  it('shows request validation errors', async () => {
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ detail: 'Texto muito longo' }), { status: 400 }));
    await expect(streamWorkbenchText({}, () => {})).rejects.toThrow('Texto muito longo');
  });
  it('honors cancellation before delivering more content', async () => {
    const controller = new AbortController();
    fetchMock.mockResolvedValueOnce(response(lines({ type: 'delta', field: 'text', text: 'a' }, { type: 'done' })));
    controller.abort();
    const update = vi.fn();
    await expect(streamWorkbenchText({}, update, controller.signal)).rejects.toMatchObject({ name: 'AbortError' });
    expect(update).not.toHaveBeenCalled();
  });
});
