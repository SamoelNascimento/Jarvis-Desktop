/* Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE. */
import { CircuitryIcon as Cpu } from '@phosphor-icons/react/dist/csr/Circuitry';
import { MicrophoneIcon as Mic } from '@phosphor-icons/react/dist/csr/Microphone';
import { RadioButtonIcon as Radio } from '@phosphor-icons/react/dist/csr/RadioButton';
import { FolderOpenIcon as Folder } from '@phosphor-icons/react/dist/csr/FolderOpen';
import { ListChecksIcon as ListChecks } from '@phosphor-icons/react/dist/csr/ListChecks';
import { FileMagnifyingGlassIcon as FileSearch } from '@phosphor-icons/react/dist/csr/FileMagnifyingGlass';
import { CodeBlockIcon as Code2 } from '@phosphor-icons/react/dist/csr/CodeBlock';
import { PaletteIcon as SlidersHorizontal } from '@phosphor-icons/react/dist/csr/Palette';
import { BellIcon as Bell } from '@phosphor-icons/react/dist/csr/Bell';
import { ShieldCheckIcon as ShieldCheck } from '@phosphor-icons/react/dist/csr/ShieldCheck';
import { LightningIcon as Command } from '@phosphor-icons/react/dist/csr/Lightning';
import { MicrophoneSlashIcon as Muted } from '@phosphor-icons/react/dist/csr/MicrophoneSlash';
import { memo } from 'react';

export type ObservatoryStats={cpu:number;ram_used:number;ram_total:number;model:string;uptime_s:number;reply_ms:number};
export type ObservatoryShortcut={id:string;label:string;tab?:string;command?:string};

export const JarvisTelemetry=memo(function JarvisTelemetry({stats,history,model,micActive,ears,language,onDiagnostic}:{stats:ObservatoryStats|null;history:number[];model:string;micActive:boolean;ears:string;language:string;onDiagnostic:()=>void}) {
 const cpu=stats?Math.min(100,Math.max(0,stats.cpu)):0;
 const ram=stats&&stats.ram_total>0?Math.min(100,stats.ram_used/stats.ram_total*100):0;
 const series=history.filter(Number.isFinite).map((value,i)=>`${(i/Math.max(1,history.length-1))*172},${42-Math.min(100,Math.max(0,value))*.38}`).join(' ');
 return <>
  <aside className="jo-telemetry jo-telemetry-left" aria-label="Telemetria do computador">
   <div className="jo-module-heading"><Cpu weight="duotone" size={16}/><span>SISTEMA</span><span className="jo-module-rule"/></div>
   <button className="jo-gauge-control" onClick={onDiagnostic} aria-label="Abrir diagnóstico do sistema" title="Abrir diagnóstico do sistema">
    <svg className="jo-machine-gauge" viewBox="0 0 136 136" aria-hidden="true"><circle cx="68" cy="68" r="57" stroke="currentColor" strokeOpacity=".1" fill="none"/><circle cx="68" cy="68" r="49" stroke="currentColor" strokeOpacity=".2" strokeDasharray="1 5" fill="none"/><circle cx="68" cy="68" r="57" stroke="currentColor" pathLength="100" strokeDasharray={`${cpu} 100`} strokeWidth="1.2" fill="none" transform="rotate(-90 68 68)"/><path d="M68 1v8m0 118v8M1 68h8m118 0h8" stroke="currentColor" strokeOpacity=".4"/><text x="68" y="66" textAnchor="middle">{stats?`${Math.round(cpu)}%`:'—'}</text><text x="68" y="80" textAnchor="middle" className="jo-gauge-label">CPU</text></svg>
   </button>
   <span className="jo-panel-footnote">HISTÓRICO DA CPU</span>
   <svg className="jo-cpu-history" viewBox="0 0 172 44" preserveAspectRatio="none" aria-hidden="true"><path d="M0 43H172M0 22H172" stroke="currentColor" strokeOpacity=".09"/><polyline points={series} fill="none" stroke="currentColor" strokeWidth=".8" opacity=".65"/></svg>
   <div className="jo-small-row"><span>MEMÓRIA</span><strong>{stats?`${stats.ram_used.toFixed(1)} / ${stats.ram_total.toFixed(1)} GB`:'—'}</strong></div>
   <div className="jo-memory-track" aria-label={stats?`Memória: ${Math.round(ram)}%`:'Memória indisponível'}><i style={{width:`${ram}%`}}/></div>
   
  </aside>
  <aside className="jo-telemetry jo-telemetry-right" aria-label="Estado da conexão e da voz">
   <div className="jo-module-heading"><Radio weight="duotone" size={16}/><span>VOZ E CONEXÃO</span><span className="jo-module-rule"/></div>
   <div className="jo-voice-indicator"><span className={micActive?'is-active':''}/>{micActive?<Mic weight="duotone" size={22}/>:<Muted weight="duotone" size={22}/>}<div><strong>{micActive?'ESCUTA ATIVA':'ESCUTA PAUSADA'}</strong><small>Microfone do painel</small></div></div>
   <dl><div><dt>RECONHECIMENTO</dt><dd>{ears==='browser'?'Navegador':'Whisper'} · {language}</dd></div><div><dt>MODELO</dt><dd title={stats?.model||model}>{stats?.model||model}</dd></div><div><dt>TEMPO ATIVO</dt><dd>{stats?`${Math.floor(stats.uptime_s/3600).toString().padStart(2,'0')}:${Math.floor(stats.uptime_s/60%60).toString().padStart(2,'0')}:${Math.floor(stats.uptime_s%60).toString().padStart(2,'0')}`:'—'}</dd></div></dl>
  </aside>
 </>;
});
const icons:Record<string,typeof Folder>={projects:Folder,jobs:ListChecks,files:FileSearch,snippets:Code2,design:SlidersHorizontal,watchers:Bell,permissions:ShieldCheck};
export function JarvisObservatoryDock({shortcuts,onTab,onAsk}:{shortcuts:ObservatoryShortcut[];onTab:(tab:string)=>void;onAsk:(command:string)=>void}) {
 if(!shortcuts.length)return null;
 return <nav className="jo-observatory-dock" aria-label="Atalhos personalizados do Jarvis">{shortcuts.map(item=>{const Icon=icons[item.tab||'']||Command;return <button type="button" key={item.id} onClick={()=>item.tab?onTab(item.tab):onAsk(item.command||'')} title={item.command||item.label}><Icon size={20} weight="duotone"/><span>{item.label}</span></button>;})}</nav>;
}
