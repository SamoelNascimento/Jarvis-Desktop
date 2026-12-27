/* Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE. */
import { memo,useId } from 'react';
import { hologramMesh } from '../lib/hologramGeometry';
const mesh=hologramMesh();

export const JarvisHologram=memo(function JarvisHologram({phase}:{phase:string}) {
 const id=useId().replace(/:/g,'');
 return <span className="jo-hologram" data-phase={phase} aria-hidden="true">
  <svg viewBox="0 0 480 480" fill="none" focusable="false">
   <defs><radialGradient id={`${id}-halo`}><stop stopColor="currentColor" stopOpacity=".28"/><stop offset=".68" stopColor="currentColor" stopOpacity=".09"/><stop offset="1" stopColor="currentColor" stopOpacity="0"/></radialGradient>
   <radialGradient id={`${id}-skin`}><stop stopColor="#246bed" stopOpacity=".23"/><stop offset=".8" stopColor="currentColor" stopOpacity=".085"/><stop offset="1" stopColor="currentColor" stopOpacity=".12"/></radialGradient></defs>
   <circle cx="240" cy="240" r="231" fill={`url(#${id}-halo)`}/>
   <g stroke="currentColor" strokeWidth=".65">
    <circle cx="240" cy="240" r="214" opacity=".14"/>
    <circle cx="240" cy="240" r="200" opacity=".12"/>
    {Array.from({length:96},(_,i)=><path key={i} d={`M240 20v${i%8===0?8:2.4}`} transform={`rotate(${i*3.75} 240 240)`} opacity={i%8===0?.6:.18}/>) }
    <path d="M240 5v12m0 446v12M5 240h12m446 0h12" opacity=".55"/>
    <ellipse cx="240" cy="240" rx="221" ry="63" transform="rotate(-34 240 240)" opacity=".34"/>
    <ellipse cx="240" cy="240" rx="178" ry="214" transform="rotate(21 240 240)" opacity=".1"/>
   </g>
   <g stroke="currentColor" opacity=".38">
    <circle cx="240" cy="240" r="187" strokeWidth="3" strokeDasharray=".65 4.25"/>
    <circle cx="240" cy="240" r="219" strokeWidth="1" strokeDasharray="2 36.22"/>
   </g>
   <g className="jo-phase-arcs" stroke="currentColor">
    <circle cx="240" cy="240" r="206" strokeDasharray="164 240 60 420" strokeWidth="1.3" opacity=".52"/>
    <circle cx="240" cy="240" r="194" strokeDasharray="85 520" strokeWidth="2.2" opacity=".65"/>
   </g>
   <circle cx="240" cy="240" r="153" fill={`url(#${id}-skin)`} stroke="currentColor" strokeWidth=".65" strokeOpacity=".34"/>
   <g className="jo-static-mesh" stroke="currentColor" strokeWidth=".58">{mesh.edges.map((edge,i)=><path key={i} d={`M${edge.from.x.toFixed(2)} ${edge.from.y.toFixed(2)}L${edge.to.x.toFixed(2)} ${edge.to.y.toFixed(2)}`} opacity={edge.opacity}/>)}</g>
   <g className="jo-static-mesh" fill="currentColor">{mesh.points.map((p,i)=><circle key={i} cx={p.x} cy={p.y} r={p.depth>40?1.3:.7} opacity={p.depth>0?.7:.18}/>)}</g>
   <g stroke="currentColor" strokeWidth=".9" opacity=".5"><path d="M70 174h20l12 12M380 294l13 13h20M121 382l20-20h23"/><circle cx="70" cy="174" r="2.6" fill="currentColor"/><circle cx="413" cy="307" r="2.4" fill="currentColor"/></g>
   <circle cx="240" cy="240" r="53" stroke="currentColor" strokeDasharray="1 4" opacity=".54"/>
   <circle cx="240" cy="240" r="39" stroke="currentColor" strokeWidth=".7" opacity=".28"/>
   <circle cx="240" cy="240" r="27" fill="currentColor" opacity=".06"/>
   <circle cx="240" cy="240" r="17" fill="currentColor" opacity=".15"/>
   <circle cx="240" cy="240" r="9" fill="currentColor" opacity=".6"/>
   <circle cx="240" cy="240" r="5" fill="#edffff"/>
  </svg>
  <canvas className="jo-undercurrent"/>
 </span>;
});
