/* Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE. */
import { memo, useId } from 'react';

/** Vector HUD, deliberately static at rest: no textures, particle buffers or WebGL. */
export const JarvisReactor = memo(function JarvisReactor({ phase }: { phase: string }) {
  const uid = useId().replace(/:/g, '');
  return <span className="jh-reactor" data-phase={phase} aria-hidden="true"><span className="jh-reactor-energy"/><svg className="jh-reactor-static" viewBox="0 0 480 480" fill="none" aria-hidden="true" focusable="false">
    <defs>
      <radialGradient id={`${uid}-field`}><stop offset="0" stopColor="currentColor" stopOpacity=".14"/><stop offset=".55" stopColor="currentColor" stopOpacity=".04"/><stop offset="1" stopColor="currentColor" stopOpacity="0"/></radialGradient>
      <radialGradient id={`${uid}-light`}><stop stopColor="#efffff"/><stop offset=".2" stopColor="#b9f8ff"/><stop offset=".48" stopColor="currentColor" stopOpacity=".9"/><stop offset="1" stopColor="currentColor" stopOpacity="0"/></radialGradient>
      <linearGradient id={`${uid}-arc`} x1="0" y1="0" x2="1" y2="1"><stop stopColor="currentColor" stopOpacity=".05"/><stop offset=".5" stopColor="currentColor"/><stop offset="1" stopColor="#d5fcff"/></linearGradient>
    </defs>
    <circle cx="240" cy="240" r="230" fill={`url(#${uid}-field)`}/>
    <g stroke="currentColor" className="jh-core-guides">
      <path d="M240 4v16M240 460v16M4 240h16M460 240h16" opacity=".5"/>
      <path d="M56 122v-14h14M410 108h14v14M56 358v14h14M410 372h14v-14" opacity=".28"/>
      <circle cx="240" cy="240" r="216" strokeWidth=".65" opacity=".22"/>
      {Array.from({length:72},(_,i)=><path key={i} transform={`rotate(${i*5} 240 240)`} d={`M240 22v${i%6===0?12:4}`} strokeWidth={i%6===0?1.6:.8} opacity={i%6===0?.85:.25}/>) }
    </g>


    <g stroke="currentColor" opacity=".34">
      <path d="m240 114 109 63v126l-109 63-109-63V177Z" strokeWidth=".65"/>
      <path d="m240 127 98 56v114l-98 56-98-56V183Z" strokeWidth=".65"/>
      <path d="M240 114v32m109 31-28 16m28 110-28-16m-81 79v-32m-109-31 28-16m-28-110 28 16"/>
    </g>
    <g className="jh-reactor-heart">
      <circle cx="240" cy="240" r="116" fill="#06151d" fillOpacity=".8" stroke="currentColor" strokeOpacity=".2"/>
      <circle cx="240" cy="240" r="103" stroke={`url(#${uid}-arc)`} strokeWidth="2"/>
      <circle cx="240" cy="240" r="92" stroke="currentColor" strokeWidth="14" strokeDasharray="32 16" opacity=".13"/>
      <circle cx="240" cy="240" r="92" stroke="currentColor" strokeWidth="2" strokeDasharray="32 16" opacity=".9"/>
      <circle cx="240" cy="240" r="77" stroke="currentColor" strokeWidth=".6" opacity=".6"/>
      {Array.from({length:8},(_,i)=><path key={i} transform={`rotate(${i*45} 240 240)`} d="m234 168 6-9 6 9" stroke="currentColor" strokeWidth="1.6"/>) }
      <circle cx="240" cy="240" r="65" fill={`url(#${uid}-light)`} opacity=".45"/>
      <path d="m240 193 41 24v46l-41 24-41-24v-46Z" stroke="currentColor" strokeWidth="1.5"/>
      <path d="m240 203 32 19v36l-32 19-32-19v-36Z" fill="currentColor" fillOpacity=".07" stroke="currentColor" strokeOpacity=".3"/>
      <path d="M226 222h29v23c0 12-6 18-16 18-8 0-14-4-15-11" stroke="#d1faff" strokeWidth="3.5" strokeLinecap="square"/>
    </g>
    <g fill="currentColor" className="jh-reactor-labels" textAnchor="middle">
      <text x="240" y="65">J.A.R.V.I.S.</text>
      <text x="240" y="427">INTERFACE DE VOZ</text>
      <text x="44" y="244" transform="rotate(-90 44 244)">ASSISTENTE</text>
      <text x="436" y="240" transform="rotate(90 436 240)">PESSOAL</text>
    </g>
  </svg><span className="jh-orbit-layer jh-orbit-0"><svg viewBox="0 0 480 480" fill="none" focusable="false">    <g  stroke="currentColor">
      <circle cx="240" cy="240" r="197" strokeWidth="1" strokeDasharray="175 34 28 18" opacity=".55"/>
      <circle cx="240" cy="240" r="188" strokeWidth="7" strokeDasharray="3 16" opacity=".2"/>
      <circle cx="240" cy="240" r="188" strokeWidth="7" strokeDasharray="115 476" opacity=".72"/>
    </g></svg></span><span className="jh-orbit-layer jh-orbit-1"><svg viewBox="0 0 480 480" fill="none" focusable="false">    <g  stroke="currentColor">
      <circle cx="240" cy="240" r="168" strokeWidth="1.6" strokeDasharray="115 60 7 60" opacity=".74"/>
      <circle cx="240" cy="240" r="157" strokeWidth=".7" strokeDasharray="1 7" opacity=".45"/>
      <circle cx="240" cy="240" r="149" strokeWidth="6" strokeDasharray="44 112" opacity=".12"/>
    </g></svg></span></span>;
});
