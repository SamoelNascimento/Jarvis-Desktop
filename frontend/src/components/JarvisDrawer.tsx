/* Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE. */
import { useEffect, useRef, type ReactNode } from 'react';
export function JarvisDrawer({ open, onClose, title, children, modal = true, side = 'right' }: { open: boolean; onClose: () => void; title: string; children: ReactNode; modal?: boolean; side?: 'left' | 'right' }) {
  const ref = useRef<HTMLElement>(null);
  const closeRef = useRef(onClose); closeRef.current = onClose;
  useEffect(() => {
    if (!open || !modal) return;
    const previous = document.activeElement as HTMLElement | null;
    ref.current?.focus();
    const key = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && (event.target as HTMLElement)?.closest('[data-escape-local]')) return;
      const menu = (event.target as HTMLElement)?.closest<HTMLDetailsElement>('details[open]');
      if (event.key === 'Escape' && menu) { event.stopImmediatePropagation(); menu.open = false; menu.querySelector('summary')?.focus(); return; }
      if (event.key === 'Escape') { event.stopImmediatePropagation(); closeRef.current(); }
      if (event.key === 'Tab') {
        const nodes = [...(ref.current?.querySelectorAll<HTMLElement>('button:not(:disabled),a[href],input,select,summary,[tabindex="0"]') || [])].filter(node => node.getClientRects().length);
        const first = nodes[0], last = nodes[nodes.length - 1];
        if (!first) { event.preventDefault(); return; }
        if (event.shiftKey && (document.activeElement === first || document.activeElement === ref.current)) { event.preventDefault(); last.focus(); }
        else if (!event.shiftKey && (document.activeElement === last || document.activeElement === ref.current)) { event.preventDefault(); first.focus(); }
      }
    };
    document.addEventListener('keydown', key, true);
    return () => { document.removeEventListener('keydown', key, true); previous?.focus(); };
  }, [open, modal]);
  return <div className={`jc-drawer-backdrop ${modal ? '' : 'jc-nonmodal'} jc-drawer-${side}`} hidden={!open} onMouseDown={event => { if (event.target === event.currentTarget) onClose(); }}>
    <section className="jc-drawer" role={modal ? 'dialog' : 'region'} aria-modal={modal ? true : undefined} aria-label={title} tabIndex={-1} ref={ref}>
      <header><h2>{title}</h2><button onClick={onClose} aria-label={`Fechar ${title}`}>Fechar</button></header>{children}
    </section>
  </div>;
}
