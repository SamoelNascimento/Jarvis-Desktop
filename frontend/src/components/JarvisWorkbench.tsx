/* Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE. */
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { apiFetch } from '../lib/api';
import { streamWorkbenchText } from '../lib/workbenchText';
import { hudWindow, isNativeHud } from '../lib/hudWindow';
import { JarvisPopover } from './JarvisPopover';
import { JarvisActivityControls } from './JarvisActivityControls';
import type { JarvisAppearance } from './JarvisSurface';
import './JarvisWorkbench.css';

type Item = Record<string, any>;
type Props = { phase: string; status: string; onAsk: (text: string) => void; conversation: { role: string; text: string }[]; onMic: () => void; onAppearance: (appearance: JarvisAppearance) => void; onDockChange?: (shortcuts: Shortcut[]) => void; onCancelActivity?: () => Promise<void>; onStopMusic?: () => Promise<void>; activity?: { active: boolean; music: boolean; cancelling: boolean } };
export type Shortcut = { id: string; label: string; command?: string; tab?: string };
type Theme = { accent: string; background: string; panel: string; radius: number; size: number; motion: boolean };
const DEFAULT_THEME: Theme = { accent: '#42dcff', background: '#040d14', panel: '#0a1b27', radius: 4, size: 100, motion: true };
export const DEFAULT_DOCK: Shortcut[] = [{ id: 'projects', label: 'Projetos', tab: 'projects' }, { id: 'jobs', label: 'Tarefas', tab: 'jobs' }, { id: 'files', label: 'Arquivos', tab: 'files' }, { id: 'snippets', label: 'Biblioteca', tab: 'snippets' }, { id: 'theme', label: 'Personalizar', tab: 'design' }];
const TABS = [['projects', 'Projetos'], ['jobs', 'Tarefas e erros'], ['macros', 'Meus comandos'], ['files', 'Arquivos e busca'], ['compare', 'Comparar documentos'], ['captions', 'Legendas e tradução'], ['watchers', 'Alertas'], ['snippets', 'Biblioteca'], ['history', 'Histórico e relatórios'], ['permissions', 'Permissões'], ['design', 'Design e atalhos']];
const EMPTY = { projects: [], jobs: [], macros: [], snippets: [], watchers: [], events: [], plans: [], permissions: {} } as Item;
function readLocal<T,>(key: string, fallback: T): T { try { return JSON.parse(localStorage.getItem(key) || 'null') ?? fallback; } catch { return fallback; } }
function useSaved<T,>(key: string, fallback: T): [T, (v: T) => void] {
  const [value, set] = useState<T>(() => readLocal(key, fallback));
  return [value, (next: T) => { set(next); localStorage.setItem(key, JSON.stringify(next)); }];
}
async function request(body?: Item) {
  const res = await apiFetch(`/v1/workbench/${body ? 'action' : 'state'}`, body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {});
  const data = await res.json();
  if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : `Erro ${res.status}`);
  return data;
}
function download(name: string, text: string, type = 'text/plain') { const url = URL.createObjectURL(new Blob([text], { type })); const a = document.createElement('a'); a.href = url; a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000); }
const pretty = (x: unknown) => JSON.stringify(x, null, 2);
async function transcribeAudio(blob: Blob, filename: string) {
  const form = new FormData(); form.append('file', blob, filename);
  const res = await apiFetch('/v1/workbench/transcribe', { method: 'POST', body: form });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || `Erro de transcrição: ${res.status}`);
  return data as { text: string; language: string | null; duration_seconds: number };
}
const when = (n?: number) => n ? new Date(n * 1000).toLocaleString('pt-BR') : '';
const STATE: Record<string, { icon: string; label: string; hint: string }> = { idle: { icon: '◌', label: 'Em espera', hint: 'Diga Jarvis ou toque no microfone' }, listening: { icon: '◉', label: 'Ouvindo', hint: 'Pode falar, senhor' }, thinking: { icon: '◈', label: 'Processando', hint: 'Preparando sua resposta ou ação' }, speaking: { icon: '≋', label: 'Falando', hint: 'Toque no botão de parar para interromper' } };

export function JarvisOrbStatus({ phase, status }: { phase: string; status: string }) {
  const state = STATE[phase] || STATE.idle;
  return <div className={`jw-orb-status jw-state-${phase}`} role="status" aria-live="polite"><span aria-hidden>{state.icon}</span><div><strong>{state.label}</strong><small>{status || state.hint}</small></div></div>;
}



export function JarvisWorkbench({ phase, status, onAsk, conversation, onMic, onAppearance, onCancelActivity, onStopMusic, activity, onDockChange }: Props) {
  const [tab, setTab] = useState('projects'); const [open, setOpen] = useState(false);
  useEffect(() => { window.dispatchEvent(new CustomEvent('jarvis:workbench-open', { detail: open })); return () => { window.dispatchEvent(new CustomEvent('jarvis:workbench-open', { detail: false })); }; }, [open]);
  const [state, setState] = useState<Item>(EMPTY); const [busy, setBusy] = useState(false);
  const [error, setError] = useState(''); const [notice, setNotice] = useState('');
  const [textProgress, setTextProgress] = useState('');
  const textRequest = useRef<AbortController | null>(null);
  const busyRef = useRef(busy); busyRef.current = busy;
  const [plan, setPlan] = useState<Item | null>(null); const [result, setResult] = useState<Item | null>(null);
  const [form, setForm] = useState<Item>({});
  const [theme, saveTheme] = useSaved<Theme>('jarvis.design.theme.v1', DEFAULT_THEME);
  const [customTheme, setCustomTheme] = useSaved<boolean>('jarvis.design.custom.v1', false);
  const [dock, saveDock] = useSaved<Shortcut[]>('jarvis.design.dock.v1', DEFAULT_DOCK);
  useEffect(() => { onDockChange?.(dock); }, [dock, onDockChange]);
  const [compact, saveCompact] = useSaved<boolean>('jarvis.design.compact.v1', false);
  const [positions, savePositions] = useSaved<Record<string, { x: number; y: number }>>('jarvis.design.panels.v1', {});
  const [layoutEdit, setLayoutEdit] = useState(false); useEffect(() => { window.dispatchEvent(new CustomEvent('jarvis:layout-edit', { detail: layoutEdit })); }, [layoutEdit]);
  useEffect(() => { const finish = () => setLayoutEdit(false); window.addEventListener('jarvis:finish-layout', finish); return () => window.removeEventListener('jarvis:finish-layout', finish); }, []); const [hosts, setHosts] = useState<HTMLElement[]>([]);
  const [captions, setCaptions] = useState<{ start: number; end: number; text: string }[]>([]);
  const [recording, setRecording] = useState(false); const recordingRef = useRef(false);
  const capture = useRef<MediaStream | null>(null); const captureTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null); const startTime = useRef(0);
  const formRef = useRef(form); formRef.current = form;
  const dialogRef = useRef<HTMLDivElement>(null); const previousFocus = useRef<HTMLElement | null>(null);
  const load = useCallback(async () => { const data = await request(); setState(data); return data; }, []);
  const act = async (body: Item, message = '') => {
    setBusy(true); setError(''); setNotice('');
    const isText = body.op === 'translate' || body.op === 'diagnose_ai';
    const controller = isText ? new AbortController() : null;
    if (controller) { textRequest.current?.abort(); textRequest.current = controller; setResult(null); setTextProgress('Preparando o modelo local…'); window.dispatchEvent(new CustomEvent('jarvis:text-busy', { detail: true })); }
    try {
      const data = isText
        ? await streamWorkbenchText(body, (event, partial) => {
            if (event.type === 'status') setTextProgress(event.message || 'Gerando resposta…');
            if (event.type === 'start' || event.type === 'delta') setResult(partial);
          }, controller!.signal)
        : await request(body);
      await load(); if (controller?.signal.aborted) throw new DOMException('Operação interrompida', 'AbortError'); if (message) setNotice(message); return data;
    } catch (e) {
      if (controller?.signal.aborted) setNotice('Operação interrompida. O texto já exibido é parcial.');
      else setError(String(e instanceof Error ? e.message : e));
      return null;
    } finally {
      if (controller && textRequest.current === controller) { setBusy(false); setTextProgress(''); textRequest.current = null; window.dispatchEvent(new CustomEvent('jarvis:text-busy', { detail: false })); }
      else if (!controller && !textRequest.current) setBusy(false);
    }
  };
  const runText = async (body: Item) => { const data = await act(body); if (data) setResult(data); };
  const field = (key: string, label: string, placeholder = '', area = false) => <label className="jw-field">{label}{area ? <textarea value={form[key] ?? ''} placeholder={placeholder} onChange={e => setForm({ ...form, [key]: e.target.value })} /> : <input value={form[key] ?? ''} placeholder={placeholder} onChange={e => setForm({ ...form, [key]: e.target.value })} />}</label>;
  const setCompact = (next: boolean) => { saveCompact(next); };
  const goTab = (next: string) => { textRequest.current?.abort(); setTab(next); setForm({}); setResult(null); setError(''); setNotice(''); };
  const show = (next: string) => { goTab(next); setOpen(true); };
  const save = async (kind: string, data: Item) => { const done = await act({ op: 'save', kind, data }, 'Salvo.'); if (done) setForm({}); };
  const preview = async (kind: string, data: Item) => { const p = await act({ op: 'preview', kind, data }); if (p) setPlan(p); };
  const remove = async (kind: string, item: Item) => { if (window.confirm(`Remover “${item.name || item.trigger || item.id}”?`)) await act({ op: 'delete', kind, data: { id: item.id } }, 'Removido.'); };

  useEffect(() => {
    if (!isNativeHud(navigator.userAgent, location.href)) return;
    void hudWindow.set(compact && !open && !plan).catch(() => setNotice('Não foi possível ajustar a janela. Use Expandir para restaurar a tela.'));
  }, [compact, open, !!plan]);
  useEffect(() => {
    const central = (event: Event) => show((event as CustomEvent<string>).detail || 'projects');
    const widget = () => setCompact(!compact);
    window.addEventListener('jarvis:open-central', central);
    window.addEventListener('jarvis:toggle-widget', widget);
    return () => { window.removeEventListener('jarvis:open-central', central); window.removeEventListener('jarvis:toggle-widget', widget); };
  }, [compact]);
  useEffect(() => { if (!open) textRequest.current?.abort(); }, [open]);
  useEffect(() => () => textRequest.current?.abort(), []);
  useEffect(() => {
    const cancel = () => textRequest.current?.abort();
    window.addEventListener('jarvis:cancel-text', cancel);
    return () => window.removeEventListener('jarvis:cancel-text', cancel);
  }, []);
  useEffect(() => { if (!open) return; void load().catch(e => setError(e.message)); const id = setInterval(() => { if (!document.hidden) void load().catch(() => {}); }, 5000); return () => clearInterval(id); }, [open, load]);
  useEffect(() => {
    if (!open && !plan) return;
    previousFocus.current = document.activeElement as HTMLElement;
    const target = dialogRef.current;
    target?.focus();
    const key = (e: KeyboardEvent) => {
      const menu = (e.target as HTMLElement)?.closest<HTMLDetailsElement>('details[open]');
      if (e.key === 'Escape' && menu) { e.stopImmediatePropagation(); menu.open = false; menu.querySelector('summary')?.focus(); return; }
      if (e.key === 'Escape') { e.stopImmediatePropagation(); if (plan) { if (!busyRef.current) { void act({ op: 'cancel', data: { id: plan.id } }); setPlan(null); } } else setOpen(false); }
      if (e.key === 'Tab') { const nodes = target?.querySelectorAll<HTMLElement>('button:not(:disabled),input,select,textarea,a[href],[tabindex="0"]'); if (!nodes?.length) return; const first = nodes[0], last = nodes[nodes.length - 1]; if (e.shiftKey && (document.activeElement === first || document.activeElement === target)) { e.preventDefault(); last.focus(); } else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); } }
    };
    document.addEventListener('keydown', key, true);
    return () => { document.removeEventListener('keydown', key, true); previousFocus.current?.focus(); };
  }, [open, !!plan]);
  useLayoutEffect(() => {
    onAppearance({ compact, custom: customTheme, motion: theme.motion, variables: {
      '--jw-accent': theme.accent, '--jw-background': theme.background, '--jw-panel': theme.panel,
      '--jw-radius': `${theme.radius}px`, '--jw-size': `${theme.size}%`, '--jw-font-scale': `${theme.size / 100}`,
    } });
  }, [theme, customTheme, compact, onAppearance]);
  useEffect(() => { const elements = Array.from(document.querySelectorAll<HTMLElement>('.jv-log,.jv-right')); setHosts(elements); }, []);
  useEffect(() => { for (const el of hosts) {
    const p = positions[el.classList.contains('jv-log') ? 'conversation' : 'system'];
    const target = (el.closest('.jc-drawer') || el) as HTMLElement;
    target.style.removeProperty('transform');
    if (p && innerWidth > 760) {
      const box = target.getBoundingClientRect();
      const x = Math.max(8-box.left, Math.min(innerWidth-box.right-8, p.x*innerWidth/100));
      const y = Math.max(-box.top, Math.min(innerHeight-box.bottom, p.y*innerHeight/100));
      target.style.transform = `translate(${x}px,${y}px)`;
    }
  } }, [positions, hosts, compact, layoutEdit]);
  useEffect(() => () => { recordingRef.current = false; if (captureTimer.current) clearTimeout(captureTimer.current); if (recorderRef.current?.state === 'recording') recorderRef.current.stop(); capture.current?.getTracks().forEach(t => t.stop()); }, []);

  const movePanel = (e: React.PointerEvent<HTMLButtonElement>, el: HTMLElement, key: string) => {
    e.preventDefault(); const sx = e.clientX, sy = e.clientY; const target = (el.closest('.jc-drawer') || el) as HTMLElement; const matrix = new DOMMatrixReadOnly(getComputedStyle(target).transform); const old = { x: matrix.m41 / innerWidth * 100, y: matrix.m42 / innerHeight * 100 }; const rect = target.getBoundingClientRect();
    const next = (ev: PointerEvent) => { const dx = Math.max(-rect.left + 8, Math.min(innerWidth - rect.right - 8, ev.clientX - sx)); const dy = Math.max(-rect.top + 8, Math.min(innerHeight - rect.bottom - 8, ev.clientY - sy)); return { x: old.x + dx / innerWidth * 100, y: old.y + dy / innerHeight * 100 }; };
    const moving = (ev: PointerEvent) => { const p = next(ev); target.style.transform = `translate(${p.x}vw,${p.y}vh)`; };
    const end = (ev: PointerEvent) => { savePositions({ ...positions, [key]: next(ev) }); window.removeEventListener('pointermove', moving); window.removeEventListener('pointerup', end); window.removeEventListener('pointercancel', end); };
    window.addEventListener('pointermove', moving); window.addEventListener('pointerup', end, { once: true }); window.addEventListener('pointercancel', end, { once: true });
  };
  const stopCapture = () => { recordingRef.current = false; setRecording(false); if (captureTimer.current) clearTimeout(captureTimer.current); if (recorderRef.current?.state === 'recording') recorderRef.current.stop(); capture.current?.getTracks().forEach(t => t.stop()); capture.current = null; };
  const liveCaptions = async () => {
    setError('');
    try {
      const stream = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: true });
      if (!stream.getAudioTracks().length) { stream.getTracks().forEach(t => t.stop()); throw new Error('A fonte escolhida não compartilhou áudio. Selecione uma aba e marque compartilhar áudio.'); }
      capture.current = stream; recordingRef.current = true; setRecording(true); startTime.current = Date.now();
      stream.getVideoTracks()[0]?.addEventListener('ended', stopCapture, { once: true });
      const audio = new MediaStream(stream.getAudioTracks());
      const chunk = () => {
        if (!recordingRef.current) return;
        const started = (Date.now() - startTime.current) / 1000;
        const parts: BlobPart[] = []; const recorder = new MediaRecorder(audio); recorderRef.current = recorder;
        recorder.ondataavailable = e => { if (e.data.size) parts.push(e.data); };
        recorder.onstop = async () => {
          const ended = (Date.now() - startTime.current) / 1000;
          try {
            if (parts.length) {
              const res = await transcribeAudio(new Blob(parts, { type: recorder.mimeType }), 'legenda.webm');
              let text = res.text;
              if (text && formRef.current.liveTranslate) { const translated = await request({ op: 'translate', data: { text, target: formRef.current.target || 'Português' } }); text = translated.text; }
              if (text) setCaptions(old => [...old.slice(-499), { start: started, end: ended, text }]);
            }
          } catch (err) { setError(`Legendas: ${err instanceof Error ? err.message : err}`); stopCapture(); }
          if (recordingRef.current) chunk();
        };
        recorder.start(); captureTimer.current = setTimeout(() => { if (recorder.state === 'recording') recorder.stop(); }, 8000);
      };
      chunk();
    } catch (e) { setError(e instanceof Error ? e.message : String(e)); stopCapture(); }
  };
  const stateInfo = STATE[phase] || STATE.idle;
  const clock = (s: number) => { const ms = Math.round(s * 1000); return `${String(Math.floor(ms / 3600000)).padStart(2, '0')}:${String(Math.floor(ms / 60000) % 60).padStart(2, '0')}:${String(Math.floor(ms / 1000) % 60).padStart(2, '0')}.${String(ms % 1000).padStart(3, '0')}`; };
  const list = (kind: string, render: (item: Item) => React.ReactNode) => state[kind]?.length ? state[kind].map((item: Item) => <article className="jw-card" key={item.id}>{render(item)}</article>) : <p className="jw-empty">Nada cadastrado ainda.</p>;

  return <>
    {hosts.map(el => layoutEdit && !compact && createPortal(<button className="jw-drag" aria-label={`Mover painel ${el.classList.contains('jv-log') ? 'Conversa' : 'Sistema'}. Use as setas ou arraste.`} onPointerDown={e => movePanel(e, el, el.classList.contains('jv-log') ? 'conversation' : 'system')} onKeyDown={e => { if (!['ArrowUp','ArrowDown','ArrowLeft','ArrowRight'].includes(e.key)) return; e.preventDefault(); const key = el.classList.contains('jv-log') ? 'conversation' : 'system'; const p = positions[key] || { x: 0, y: 0 }; savePositions({ ...positions, [key]: { x: Math.max(-70, Math.min(70, p.x + (e.key === 'ArrowLeft' ? -1 : e.key === 'ArrowRight' ? 1 : 0))), y: Math.max(-50, Math.min(50, p.y + (e.key === 'ArrowUp' ? -1 : e.key === 'ArrowDown' ? 1 : 0))) } }); }}>⠿ Arrastar painel</button>, el))}
    {compact && <nav className="jw-dock" aria-label="Controles do widget"><button onClick={() => show('projects')}>Central</button><button onClick={() => setCompact(false)}>Expandir</button></nav>}
    {compact && <section className="jw-widget" aria-label="Widget do Jarvis"><button className={`jw-mini-orb jw-state-${phase}`} onClick={() => setCompact(false)} aria-label="Expandir Jarvis">◉</button><div><b>JARVIS · {stateInfo.label}</b><p>{conversation.filter(l => l.role !== 'system').slice(-1)[0]?.text.slice(-180) || stateInfo.hint}</p><button onClick={() => show('projects')}>Abrir central</button> <button onClick={onMic}>{phase === 'speaking' || phase === 'thinking' ? 'Interromper' : 'Microfone'}</button>{onCancelActivity && onStopMusic && <JarvisActivityControls onCancel={onCancelActivity} onStopMusic={onStopMusic} {...activity} />}</div></section>}
    {recording && <div className="jw-subtitles" aria-live="polite"><small>LEGENDAS · CAPTURA ATIVA <button onClick={stopCapture}>Parar captura</button></small><p>{captions.slice(-1)[0]?.text || 'Aguardando o primeiro trecho de áudio…'}</p></div>}
    {(open || plan) && <div className="jw-backdrop" onMouseDown={e => { if (e.target === e.currentTarget && !plan) setOpen(false); }}>
      <div ref={dialogRef} className={`jw-dialog ${plan ? 'jw-preview' : ''}`} role="dialog" aria-modal="true" aria-label={plan ? 'Simulação antes de executar' : 'Central do Jarvis'} tabIndex={-1}>
        <header><div><small>JARVIS / CENTRAL DE TRABALHO</small><h1>{plan ? 'Revise antes de executar' : TABS.find(t => t[0] === tab)?.[1]}</h1></div>{dock.length > 0 && <JarvisPopover label="Meus atalhos">{dock.map(shortcut => <button key={shortcut.id} onClick={() => shortcut.tab ? goTab(shortcut.tab) : (setOpen(false), onAsk(shortcut.command || ''))}>{shortcut.label}</button>)}</JarvisPopover>}<button disabled={busy} aria-label="Fechar central" onClick={() => { if (plan) { void act({ op: 'cancel', data: { id: plan.id } }); setPlan(null); } else setOpen(false); }}>✕</button></header>
        {error && <div className="jw-error" role="alert">{error}<button onClick={() => setError('')}>Dispensar</button></div>}
        {notice && <div className="jw-notice" role="status">{notice}</div>}
        {busy && <div className="jw-progress" role="status">{textProgress || 'Processando solicitação…'}{textProgress && <button onClick={() => textRequest.current?.abort()} style={{ marginLeft: 12 }}>Interromper resposta</button>}</div>}
        {plan ? <section className="jw-content"><p>Nenhuma ação desta prévia foi executada. A aprovação vale uma vez e expira em 15 minutos.</p>{plan.warning && <p className="jw-warning">{plan.warning}</p>}<ol className="jw-effects">{plan.effects.map((line: string, i: number) => <li key={i}>{line}</li>)}</ol>{!plan.effects.length && <p>Nenhuma alteração necessária.</p>}<p>{plan.undoable ? 'Movimentações poderão ser desfeitas enquanto os arquivos permanecerem intactos.' : 'Esta ação não possui desfazer automático.'}</p><div className="jw-actions"><button disabled={busy} onClick={async () => { await act({ op: 'cancel', data: { id: plan.id } }); setPlan(null); }}>Cancelar</button><button className="jw-primary" disabled={busy || !plan.effects.length} onClick={async () => { const done = await act({ op: 'execute', data: { id: plan.id } }, 'Ação aprovada. Confira o resultado no histórico ou em Tarefas.'); if (done) setPlan(null); }}>Aprovar e executar</button></div></section> : <div className="jw-layout">
          <nav className="jw-tabs" aria-label="Seções da central"><button onClick={() => { setOpen(false); setCompact(true); }}>Recolher para widget</button>{TABS.map(([id, title]) => <button key={id} aria-current={tab === id ? 'page' : undefined} onClick={() => goTab(id)}>{title}</button>)}</nav>
          <section className="jw-content" aria-label={TABS.find(t => t[0] === tab)?.[1]}>
            {tab === 'projects' && <><p>Retome pasta, IDE, abas e notas de cada projeto. As abas usam o perfil do Chrome já configurado, quando disponível.</p><div className="jw-form">{field('name', 'Nome do projeto')}{field('folder', 'Pasta', 'C:\\Users\\…\\meu-projeto')}<label className="jw-field">Abrir com<select value={form.ide || ''} onChange={e => setForm({ ...form, ide: e.target.value })}><option value="">Explorador de Arquivos</option><option value="antigravity">Antigravity</option><option value="code">VS Code</option></select></label>{field('urls', 'Abas, uma URL por linha', 'https://github.com', true)}{field('context', 'Contexto / onde você parou', '', true)}<button className="jw-primary" disabled={busy || !form.name || !form.folder} onClick={() => save('projects', { ...form, urls: (form.urls || '').split('\n').map((s: string) => s.trim()).filter(Boolean) })}>{form.id ? 'Salvar alterações' : 'Salvar projeto'}</button></div>{list('projects', p => <><h2>{p.name}</h2><p>{p.folder}</p><p>{p.context}</p><div className="jw-actions"><button disabled={busy} onClick={() => preview('project', { id: p.id })}>Prévia de abertura</button><button onClick={() => setForm({ ...p, urls: (p.urls || []).join('\n') })}>Editar</button><button onClick={() => remove('projects', p)}>Remover</button></div></>)}</>}
            {tab === 'jobs' && <><p>Execute uma tarefa com prévia e acompanhe saída, conclusão e falhas. Para acompanhar um processo já aberto, use Alertas.</p><div className="jw-form">{field('folder', 'Pasta de trabalho')}{field('argv', 'Comando como lista de argumentos JSON', '["npm", "run", "build"]', true)}<button disabled={busy || !form.argv || !form.folder} onClick={() => { try { void preview('job', { folder: form.folder, argv: JSON.parse(form.argv) }); } catch { setError('Use uma lista JSON, por exemplo ["npm", "run", "build"].'); } }}>Simular execução</button></div>{list('jobs', j => <><h2>{j.argv?.join(' ')}</h2><span className={`jw-badge jw-${j.state}`}>{({ queued: 'Na fila', running: 'Executando', done: 'Concluída', failed: 'Falhou', interrupted: 'Interrompida', cancelled: 'Cancelada' } as Item)[j.state] || j.state}</span><small>{when(j.started)} {j.exit_code !== undefined && `· saída ${j.exit_code}`}</small>{j.state === 'running' && <button disabled={busy} onClick={() => { if (window.confirm('Interromper esta tarefa e os processos que ela iniciou?')) void act({ op: 'stop_job', data: { id: j.id } }, 'Interrupção solicitada.'); }}>Interromper tarefa</button>}<details><summary>Saída da tarefa</summary><pre>{j.log || j.error || 'Aguardando saída…'}</pre></details><button onClick={() => { setForm({ ...form, text: j.log || j.error || '' }); setResult(null); }}>Usar saída no diagnóstico</button></>)}<h2>Diagnóstico de erros</h2>{field('text', 'Cole o erro ou selecione a saída de uma tarefa', 'Traceback, erro de build ou terminal…', true)}<button disabled={busy || !form.text} onClick={async () => setResult(await act({ op: 'diagnose', data: { text: form.text } }))}>Analisar erro</button> <button disabled={busy || !form.text} onClick={() => { void runText({ op: 'diagnose_ai', data: { text: form.text } }); }}>Aprofundar com IA local</button>{result && <><p>{result.note}</p>{result.analysis && <pre>{result.analysis}</pre>}{result.findings?.map((f: Item, i: number) => <article className="jw-card" key={i}><h3>{f.title}</h3><code>{f.evidence}</code><p>{f.suggestion}</p></article>)}{result.locations?.length > 0 && <pre>{result.locations.join('\n')}</pre>}</>}</>}
            {tab === 'macros' && <><p>Ensine pela conversa: <strong>“Quando eu disser modo trabalho, abra o projeto Meu Projeto”.</strong> Depois confirme. A frase salva precisa ser dita por inteiro; abrirá uma prévia, sem ativação por aproximação.</p><div className="jw-form">{field('trigger', 'Frase de ativação', 'modo trabalho')}<label className="jw-field">Ação<select value={form.action || 'project'} onChange={e => setForm({ ...form, action: e.target.value })}><option value="project">Abrir projeto</option><option value="job">Executar tarefa</option><option value="organize">Organizar pasta</option></select></label>{(!form.action || form.action === 'project') ? <label className="jw-field">Projeto<select value={form.project || ''} onChange={e => setForm({ ...form, project: e.target.value })}><option value="">Selecione</option>{state.projects.map((p: Item) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></label> : <>{field('macroFolder', 'Pasta de trabalho')}{form.action === 'job' && field('macroArgv', 'Argumentos JSON', '["npm","test"]', true)}</>}<button disabled={busy || !form.trigger || ((!form.action || form.action === 'project') ? !form.project : !form.macroFolder)} onClick={() => { try { const action = form.action || 'project'; const payload = action === 'project' ? { id: form.project } : action === 'job' ? { folder: form.macroFolder, argv: JSON.parse(form.macroArgv || '[]') } : { folder: form.macroFolder }; void save('macros', { id: form.id, name: form.trigger, trigger: form.trigger, action, payload }); } catch { setError('Confira a lista JSON de argumentos.'); } }}>Salvar comando</button></div>{list('macros', m => <><h2>“{m.trigger}”</h2><p>{m.action} · confirmação obrigatória</p><button disabled={busy} onClick={() => preview(m.action, m.payload)}>Testar com prévia</button><button onClick={() => remove('macros', m)}>Remover</button></>)}</>}
            {tab === 'files' && <><p>Busca textual local, sem depender do índice nativo. A organização separa arquivos por tipo, sem apagar nem substituir arquivos. Pastas de credenciais e dependências são excluídas.</p><div className="jw-form">{field('folder', 'Pasta permitida')}{field('query', 'Conteúdo a procurar')}<div className="jw-actions"><button disabled={busy || !form.folder || !form.query} onClick={async () => setResult(await act({ op: 'search', data: form }))}>Buscar dentro dos documentos</button><button disabled={busy || !form.folder} onClick={() => preview('organize', form)}>Prévia de organização</button></div></div>{result && <><p>{result.note} {result.checked !== undefined && `${result.checked} documentos examinados.`}</p>{result.results?.map((r: Item) => <article className="jw-card" key={r.path}><strong>{r.path} · linha {r.line}</strong><pre>{r.excerpt}</pre><button onClick={() => { void navigator.clipboard.writeText(r.path).then(() => setNotice('Caminho copiado.')).catch(() => setError('Não foi possível copiar.')); }}>Copiar caminho</button></article>)}{result.results?.length === 0 && <p>Nenhuma ocorrência encontrada.</p>}</>}</>}
            {tab === 'compare' && <><p>Compare o texto de TXT, Markdown, código, DOCX ou PDF com texto selecionável. Imagens e formatação não entram na comparação.</p>{field('left', 'Primeiro documento — caminho completo')}{field('right', 'Segundo documento — caminho completo')}<button disabled={busy || !form.left || !form.right} onClick={async () => setResult(await act({ op: 'compare', data: form }))}>Comparar conteúdo</button>{result && <><h2>{result.identical ? 'Textos idênticos' : `Similaridade textual: ${result.similarity}%`}</h2><p>{result.note}</p><pre className="jw-diff">{result.diff || 'Nenhuma diferença textual.'}</pre><button onClick={() => download('comparacao.diff', result.diff)}>Exportar diferenças</button></>}</>}
            {tab === 'captions' && <><p>Legende um arquivo de áudio ou compartilhe o áudio de uma aba. A captura só começa após sua seleção e pode ser parada a qualquer momento. O modo ao vivo processa trechos de 8 segundos, com intervalo durante a transcrição.</p><label className="jw-field">Transcrever arquivo<input type="file" accept="audio/*,video/webm" disabled={busy || recording} onChange={async e => { const file = e.target.files?.[0]; if (!file) return; setBusy(true); setError(''); try { const r = await transcribeAudio(file, file.name); setCaptions([{ start: 0, end: r.duration_seconds || 1, text: r.text }]); } catch (err) { setError(err instanceof Error ? err.message : String(err)); } finally { setBusy(false); } }} /></label><div className="jw-actions"><button disabled={busy} onClick={() => recording ? stopCapture() : void liveCaptions()}>{recording ? 'Parar captura' : 'Legendar áudio de aba/tela'}</button><button disabled={!captions.length} onClick={() => download('legendas.vtt', `WEBVTT\n\n${captions.map(c => `${clock(c.start)} --> ${clock(c.end)}\n${c.text}`).join('\n\n')}`, 'text/vtt')}>Exportar VTT</button><button disabled={recording} onClick={() => setCaptions([])}>Limpar legendas</button></div><label className="jw-check"><input type="checkbox" checked={!!form.liveTranslate} onChange={e => setForm({ ...form, liveTranslate: e.target.checked })} />Traduzir os próximos trechos ao vivo</label><label className="jw-field">Idioma de destino<select value={form.target || 'Português'} onChange={e => setForm({ ...form, target: e.target.value })}>{['Português','Inglês','Espanhol','Francês','Alemão'].map(l => <option key={l}>{l}</option>)}</select></label><div className="jw-caption-log">{captions.map((c, i) => <p key={i}><small>{clock(c.start)}</small> {c.text}</p>)}</div>{field('text', 'Texto para tradução', '', true)}<button disabled={busy || (!form.text && !captions.length)} onClick={() => { void runText({ op: 'translate', data: { text: form.text || captions.map(c => c.text).join('\n'), target: form.target || 'Português' } }); }}>Traduzir com modelo local</button>{result?.text && <pre>{result.text}</pre>}</>}
            {tab === 'watchers' && <><p>Receba aviso na central e na fila de avisos falados do Jarvis quando um arquivo/pasta mudar ou um processo terminar. Verificação a cada 8 segundos, sem usar IA.</p><div className="jw-form">{field('name', 'Nome do alerta')}<label className="jw-field">Acontecimento<select value={form.type || 'file'} onChange={e => setForm({ ...form, type: e.target.value })}><option value="file">Arquivo ou pasta alterados</option><option value="process">Processo finalizado</option></select></label>{form.type === 'process' ? field('pid', 'Número do processo (PID)') : field('path', 'Caminho completo')}<button disabled={busy || !form.name || !(form.type === 'process' ? form.pid : form.path)} onClick={() => save('watchers', { ...form, type: form.type || 'file' })}>Ativar alerta</button></div>{list('watchers', w => <><h2>{w.name}</h2><p>{w.type === 'process' ? `PID ${w.pid}` : w.path}</p><span className="jw-badge">{w.enabled ? 'Ativo' : 'Concluído / pausado'}</span><button onClick={() => remove('watchers', w)}>Remover alerta</button></>)}</>}
            {tab === 'snippets' && <><p>Guarde trechos e comandos para consultar ou copiar. O conteúdo nunca é executado ao salvar ou copiar. Não salve senhas aqui.</p><div className="jw-form">{field('name', 'Título')}{field('tags', 'Tags / linguagem', 'python, utilitário')}{field('content', 'Comando ou código', '', true)}<button disabled={busy || !form.name || !form.content} onClick={() => save('snippets', form)}>{form.id ? 'Salvar alterações' : 'Adicionar à biblioteca'}</button></div>{field('filter', 'Buscar na biblioteca')}{list('snippets', s => (!form.filter || `${s.name} ${s.tags} ${s.content}`.toLocaleLowerCase().includes(form.filter.toLocaleLowerCase())) && <><h2>{s.name}</h2><small>{s.tags}</small><pre>{s.content}</pre><div className="jw-actions"><button onClick={() => { void navigator.clipboard.writeText(s.content).then(() => setNotice('Trecho copiado.')).catch(() => setError('Não foi possível copiar.')); }}>Copiar</button><button onClick={() => setForm(s)}>Editar</button><button onClick={() => remove('snippets', s)}>Remover</button></div></>)}</>}
            {tab === 'history' && <><p>Histórico da central. O histórico original continua disponível no botão do relógio do Jarvis. Desfazer está disponível para movimentações cujos arquivos continuam intactos.</p><div className="jw-actions"><button disabled={busy} onClick={async () => setResult(await act({ op: 'report', data: { since: Date.now()/1000-86400 } }))}>Relatório das últimas 24 horas</button><button disabled={busy} onClick={async () => setResult(await act({ op: 'report', data: {} }))}>Relatório disponível</button></div>{result?.text && <><pre>{result.text}</pre><button onClick={() => download('relatorio-jarvis.md', result.text, 'text/markdown')}>Exportar relatório</button></>}{state.plans.filter((p: Item) => p.kind === 'organize' && p.completed_moves?.length && ['done','failed'].includes(p.state)).map((p: Item) => <article className="jw-card" key={p.id}><h2>Organização · {when(p.created)}</h2><p>{p.completed_moves.length} movimentações · {p.state}</p><button disabled={busy} onClick={() => preview('undo', { id: p.id })}>Prévia para desfazer</button></article>)}{list('events', e => <><strong>{e.title}</strong><small>{when(e.ts)}</small>{e.data.error && <p>{e.data.error}</p>}</>)}</>}
            {tab === 'permissions' && <><p>Estas permissões controlam as ações da nova central e dos seus comandos personalizados. As ferramentas antigas mantêm os controles e confirmações originais.</p><p>Pastas da instalação, credenciais e dependências ficam excluídas mesmo quando estão dentro de uma pasta permitida.</p><div className="jw-form"><label className="jw-field">Pastas permitidas, uma por linha<textarea value={form.roots ?? (state.permissions.roots || []).join('\n')} onChange={e => setForm({ ...form, roots: e.target.value })} /></label>{[['read','Ler arquivos e documentos'],['move','Mover e restaurar arquivos'],['launch','Abrir projetos, IDEs e abas'],['jobs','Executar tarefas de desenvolvimento'],['watch','Monitorar arquivos e processos']].map(([key,label]) => <label className="jw-check" key={key}><input type="checkbox" checked={form[key] ?? state.permissions[key] ?? false} onChange={e => setForm({ ...form, [key]: e.target.checked })} />{label}</label>)}<button disabled={busy} onClick={async () => { const data = { ...state.permissions, ...form, id: 'permissions', roots: String(form.roots ?? (state.permissions.roots || []).join('\n')).split('\n').map(s => s.trim()).filter(Boolean) }; await save('preferences', data); }}>Salvar permissões da central</button></div></>}
            {tab === 'design' && <><h2>Tema</h2><label className="jw-check"><input type="checkbox" checked={customTheme} onChange={e => setCustomTheme(e.target.checked)} />Usar meu tema personalizado</label><div className="jw-theme-grid">{[['accent','Cor de destaque'],['background','Fundo'],['panel','Painéis']].map(([key,label]) => <label className="jw-field" key={key}>{label}<input type="color" value={theme[key as keyof Theme] as string} onChange={e => { setCustomTheme(true); saveTheme({ ...theme, [key]: e.target.value }); }} /></label>)}</div><label className="jw-field">Cantos: {theme.radius}px<input type="range" min="0" max="28" value={theme.radius} onChange={e => saveTheme({ ...theme, radius: +e.target.value })} /></label><label className="jw-field">Texto: {theme.size}%<input type="range" min="90" max="125" value={theme.size} onChange={e => saveTheme({ ...theme, size: +e.target.value })} /></label><label className="jw-check"><input type="checkbox" checked={theme.motion} onChange={e => saveTheme({ ...theme, motion: e.target.checked })} />Animações</label><button onClick={() => { saveTheme(DEFAULT_THEME); setCustomTheme(false); }}>Restaurar tema original</button><h2>Layout</h2><p>Ative a edição e use as alças dos painéis na tela principal. Também aceitam as setas do teclado. Em telas pequenas, o layout se adapta automaticamente.</p><div className="jw-actions"><button onClick={() => { setLayoutEdit(!layoutEdit); setOpen(false); }}>{layoutEdit ? 'Concluir edição do layout' : 'Arrastar painéis'}</button><button onClick={() => savePositions({})}>Restaurar posições</button><button onClick={() => { setCompact(!compact); setOpen(false); }}>{compact ? 'Expandir interface' : 'Usar widget compacto'}</button></div><h2>Meus atalhos</h2><p>Disponíveis na barra inferior e no menu Meus atalhos da Central. Reordene ou adicione frases para enviar ao Jarvis.</p>{dock.map((d, i) => <div className="jw-dock-row" key={d.id}><span>{d.label}</span><button aria-label={`Mover ${d.label} para esquerda`} disabled={!i} onClick={() => { const n = [...dock]; [n[i-1],n[i]] = [n[i],n[i-1]]; saveDock(n); }}>←</button><button aria-label={`Mover ${d.label} para direita`} disabled={i === dock.length-1} onClick={() => { const n = [...dock]; [n[i+1],n[i]] = [n[i],n[i+1]]; saveDock(n); }}>→</button><button aria-label={`Remover atalho ${d.label}`} onClick={() => saveDock(dock.filter(x => x.id !== d.id))}>✕</button></div>)}{field('label','Nome do novo atalho')}{field('command','Frase enviada ao Jarvis')}<button disabled={!form.label || !form.command || dock.length >= 10} onClick={() => { saveDock([...dock, { id: crypto.randomUUID(), label: form.label.slice(0,28), command: form.command }]); setForm({}); }}>Adicionar atalho</button><button onClick={() => saveDock(DEFAULT_DOCK)}>Restaurar atalhos</button></>}
          </section>
        </div>}
        <footer><span>Dados locais · {recording ? 'Captura de áudio ativa' : 'Sem captura de áudio pela central'}</span><button onClick={() => { download('conversa-jarvis.txt', conversation.filter(l => l.role !== 'system').map(l => `${l.role === 'user' ? 'Você' : 'Jarvis'}: ${l.text}`).join('\n\n')); }}>Exportar conversa</button></footer>
      </div>
    </div>}
    {layoutEdit && !open && <button className="jw-finish-layout" onClick={() => setLayoutEdit(false)}>✓ Concluir edição dos painéis</button>}
  </>;
}
