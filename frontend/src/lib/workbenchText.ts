/* Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE. */
import { apiFetch } from './api';

export type TextEvent = {
  type: 'start' | 'status' | 'delta' | 'done' | 'error';
  result?: Record<string, any>;
  field?: 'text' | 'analysis';
  text?: string;
  message?: string;
};

/** Decode incremental UTF-8/NDJSON; a partial response never counts as done. */
export async function streamWorkbenchText(
  body: Record<string, unknown>,
  onEvent: (event: TextEvent, result: Record<string, any>) => void,
  signal?: AbortSignal,
): Promise<Record<string, any>> {
  const response = await apiFetch('/v1/workbench/text/stream', {
    method: 'POST', signal,
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(data.detail || `Erro ${response.status}`);
  }
  if (!response.body) throw new Error('O navegador não recebeu o fluxo da resposta.');
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '', done = false;
  let result: Record<string, any> = {};
  const consume = (line: string) => {
    if (signal?.aborted) throw new DOMException('Operação interrompida', 'AbortError');
    if (!line.trim() || done) return;
    const event = JSON.parse(line) as TextEvent;
    if (event.type === 'error') throw new Error(event.message || 'Não foi possível concluir a resposta.');
    if (event.type === 'start') result = { ...event.result };
    if (event.type === 'delta') {
      if (event.field !== 'text' && event.field !== 'analysis') throw new Error('Resposta inválida do serviço de texto.');
      result = { ...result, [event.field]: (result[event.field] || '') + (event.text || '') };
    }
    if (event.type === 'done') done = true;
    onEvent(event, result);
  };
  try {
    while (!done) {
      const chunk = await reader.read();
      buffer += decoder.decode(chunk.value, { stream: !chunk.done });
      const lines = buffer.split('\n'); buffer = lines.pop() || '';
      for (const line of lines) consume(line);
      if (chunk.done) { if (buffer.trim()) consume(buffer); break; }
    }
    if (!done) throw new Error('A conexão terminou antes da resposta completa. O texto exibido é parcial.');
    return result;
  } finally {
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}
