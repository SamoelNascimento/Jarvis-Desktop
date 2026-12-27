/* Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE. */
import {describe,it,expect} from 'vitest';
import {VoiceEnvelope} from './voiceVisualMotion';
import {VoiceHologram,fieldRadius} from './voiceHologram';
describe('bounded voice visual effects',()=>{
 it('responds more strongly to normal speech than to quiet input and rejects invalid levels',()=>{
  const quiet=new VoiceEnvelope(),speech=new VoiceEnvelope();
  for(let i=0;i<60;i++){quiet.update(.002,1/60);speech.update(.035,1/60);}
  expect(speech.value).toBeGreaterThan(quiet.value+.4);expect(speech.value).toBeLessThanOrEqual(1);
  for(let i=0;i<180;i++)speech.update(Number.NaN,1/60);
  expect(speech.value).toBe(0);
 });
 it('has fast attack and smooth release without retaining noise forever',()=>{
  const e=new VoiceEnvelope();for(let i=0;i<6;i++)e.update(.03,1/60);
  const peak=e.value;expect(peak).toBeGreaterThan(.5);e.update(0,1/60);expect(e.value).toBeGreaterThan(peak*.8);
  for(let i=0;i<120;i++)e.update(0,1/60);expect(e.value).toBe(0);
 });
 it('keeps every strand inside the instrument ring',()=>{
  for(let i=0;i<240;i++)expect(Math.abs(fieldRadius(i*.1,i*.01-1.2,2))).toBeLessThan(166);
 });
 it('reuses a single raster, leaves hidden frames alone and honors reduced motion',()=>{
  let paints=0;
  const canvas={style:{scale:'',opacity:''}} as HTMLCanvasElement;
  const ctx=new Proxy({clearRect:()=>paints++},{get:(obj,key)=>Reflect.get(obj,key)??(()=>undefined)});
  const orb=new VoiceHologram(canvas,ctx as unknown as CanvasRenderingContext2D);
  const options={level:0,motion:true,visible:true,dpr:1,size:440,accent:'#44ffff'};
  orb.draw(options);
  for(let i=0;i<120;i++)orb.draw({...options,level:i/120});
  expect(paints).toBe(1);
  expect(Number(canvas.style.scale)).toBeGreaterThan(1.12);
  orb.draw({...options,visible:false,size:444});
  expect(paints).toBe(1);
  orb.draw({...options,level:1,motion:false});
  expect(canvas.style.scale).toBe('1');
  orb.draw({...options,accent:'#ffffff'});
  expect(paints).toBe(2);
 });
});
