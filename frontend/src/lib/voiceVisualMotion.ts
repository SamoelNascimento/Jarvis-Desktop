/* Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE. */
/** Visual-only envelope. Never participates in recognition or owner verification. */
export class VoiceEnvelope {
 value=0;
 update(rms:number,dt:number,noiseFloor=.0006) {
  const clean=Number.isFinite(rms)?Math.max(0,rms):0;
  const gate=Math.max(.0004,Math.min(.003,Number.isFinite(noiseFloor)?noiseFloor:.0006))*1.2;
  const target=Math.min(1,Math.sqrt(Math.max(0,clean-gate)*22));
  const tau=target>this.value?.045:.18;
  this.value+=(target-this.value)*(1-Math.exp(-Math.max(0,Math.min(.1,dt))/tau));
  if(this.value<.002)this.value=0;
  return this.value;
 }
}
