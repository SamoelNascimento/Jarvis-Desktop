/* Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE. */
import { useLayoutEffect, useMemo, useRef, useState } from 'react';
import { Search } from 'lucide-react';
import { JarvisPopover } from './JarvisPopover';
type Line = { role: string; text: string };
function MessageText({ text, onRetry }: { text: string; onRetry?: () => void }) {
  const error = /(?:Ollama returned \d{3}|Traceback \(most recent call last\)|Sorry, an error occurred:)/i.test(text);
  return error ? <div className="jc-message-error"><p>Não consegui concluir este pedido.</p><>{onRetry && <button className="jc-retry" onClick={onRetry} title="Revisar o pedido antes de reenviar">Tentar novamente</button>}</><details><summary>Detalhes técnicos</summary><pre>{text}</pre></details></div> : <>{text || <span className="jv-dots" aria-label="Processando">···</span>}</>;
}
export function JarvisConversation({ lines, onRetry }: { lines: Line[]; onRetry?: (text: string) => void }) {
  const [shown, setShown] = useState(40);
  const tools = useRef<HTMLDivElement>(null);
  const scrollAnchor = useRef<{ top: number; height: number } | null>(null);
  useLayoutEffect(() => {
    const parent = tools.current?.parentElement; const anchor = scrollAnchor.current;
    if (parent && anchor) parent.scrollTop = anchor.top + parent.scrollHeight - anchor.height;
    scrollAnchor.current = null;
  }, [shown]);
  useLayoutEffect(() => { const parent = tools.current?.parentElement; parent?.scrollTo({ top: parent.scrollHeight }); }, []);
  const [query, setQuery] = useState(''); const [search, setSearch] = useState(false); const [system, setSystem] = useState(false); const [copied, setCopied] = useState<number | null>(null);
  const filtered = useMemo(() => lines.map((line,index) => ({line,index})).filter(({line}) => (system || line.role !== 'system') && (!query || line.text.toLocaleLowerCase().includes(query.toLocaleLowerCase()))), [lines, system, query]);
  const rendered = filtered.slice(-shown);
  return <><div ref={tools} className="jw-conversation-tools jc-conversation-tools">
    <button aria-label="Buscar na conversa" aria-expanded={search} onClick={() => setSearch(!search)}><Search size={15} /></button>
    <JarvisPopover label="Opções da conversa"><button aria-pressed={system} onClick={() => setSystem(!system)}>{system ? 'Ocultar avisos' : 'Mostrar avisos'}</button></JarvisPopover>
  </div>{search && <input data-escape-local="true" className="jc-search" autoFocus aria-label="Texto para buscar na conversa" placeholder="Buscar na conversa…" value={query} onChange={e => setQuery(e.target.value)} onKeyDown={e => { if (e.key === 'Escape') { e.stopPropagation(); setSearch(false); setQuery(''); } }} />}
  {query && <p className="jo-search-count">{filtered.length} mensagens encontradas</p>}
  {filtered.length > shown && <button className="jo-older-messages" onClick={() => { const parent = tools.current?.parentElement; if (parent) scrollAnchor.current = { top: parent.scrollTop, height: parent.scrollHeight }; setShown(value => value + 40); }}>Carregar mensagens anteriores · {filtered.length - shown}</button>}
  {rendered.map(({line,index}) => <article key={index} className={`jv-line jw-message jv-${line.role}`}>
    <header><b>{line.role === 'user' ? 'Você' : line.role === 'ultron' ? 'Jarvis' : 'Sistema'}</b><button className="jw-message-copy" aria-label={`Copiar mensagem ${index + 1}`} onClick={() => { void navigator.clipboard.writeText(line.text).then(() => setCopied(index)).catch(() => setCopied(null)); }}>{copied === index ? 'Copiado' : 'Copiar'}</button></header><MessageText text={line.text} onRetry={onRetry && [...lines.slice(0,index)].reverse().some(item => item.role === 'user') ? () => onRetry([...lines.slice(0,index)].reverse().find(item => item.role === 'user')!.text) : undefined} />
  </article>)}</>;
}
