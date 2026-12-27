/* Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE. */
import { useEffect, useRef, type ReactNode } from 'react';
export function JarvisPopover({ label, children, className = '', icon }: { label: string; children: ReactNode; className?: string; icon?: ReactNode }) {
  const ref = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    const outside = (event: PointerEvent) => { if (ref.current && !ref.current.contains(event.target as Node)) ref.current.open = false; };
    document.addEventListener('pointerdown', outside);
    return () => document.removeEventListener('pointerdown', outside);
  }, []);
  return <details ref={ref} className={`jc-popover ${className}`} onKeyDown={event => {
    if (event.key === 'Escape' && ref.current?.open) { event.stopPropagation(); ref.current.open = false; ref.current.querySelector('summary')?.focus(); }
  }} onBlur={event => { if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget as Node)) event.currentTarget.open = false; }}>
    <summary title={className === 'jf-launcher' ? 'Central, atalhos e modos · Alt+J' : label}>{icon && <span className="jc-menu-icon" aria-hidden="true">{icon}</span>}<span>{label}</span></summary>
    <div className="jc-popover-body" role="group" aria-label={label} onClick={event => {
      if ((event.target as HTMLElement).closest('button,a') && ref.current) ref.current.open = false;
    }}>{children}</div>
  </details>;
}
