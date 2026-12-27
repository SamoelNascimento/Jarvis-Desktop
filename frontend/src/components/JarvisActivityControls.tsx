/* Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE. */
import { useEffect, useState } from 'react';
import { Square, XCircle } from 'lucide-react';

type Props = { active?: boolean; music?: boolean; cancelling?: boolean; onCancel: () => Promise<void>; onStopMusic: () => Promise<void> };
export function JarvisActivityControls({ onCancel, onStopMusic, active = false, music = false, cancelling = false }: Props) {
  const [pending, setPending] = useState<string | null>(null);
  const [notice, setNotice] = useState('');
  useEffect(() => { if (!['Cancelamento solicitado.', 'Música interrompida.'].includes(notice)) return; const timer = window.setTimeout(() => setNotice(''), 4000); return () => window.clearTimeout(timer); }, [notice]);
  const run = async (kind: string, action: () => Promise<void>) => {
    setPending(kind); setNotice('');
    try { await action(); setNotice(kind === 'cancel' ? 'Cancelamento solicitado.' : 'Música interrompida.'); }
    catch (error) { setNotice(error instanceof Error ? error.message : 'Não foi possível concluir.'); }
    finally { setPending(null); }
  };
  return <>
    {active && <button className="jv-vis-pill jc-cancel" disabled={pending !== null || cancelling} title="Interromper fala, resposta de IA e rotina atual" onClick={() => void run('cancel', onCancel)}>
      <XCircle size={16} aria-hidden />{pending === 'cancel' || cancelling ? 'Cancelando…' : 'Cancelar atividade'}
    </button>}
    {music && <button className="jv-vis-pill" disabled={pending !== null} onClick={() => void run('music', onStopMusic)}>
      <Square size={16} aria-hidden />{pending === 'music' ? 'Parando…' : 'Parar música'}
    </button>}
    {notice && <span role="status" style={{ flexBasis: '100%', textAlign: 'center', fontSize: 12 }}>{notice}</span>}
  </>;
}
