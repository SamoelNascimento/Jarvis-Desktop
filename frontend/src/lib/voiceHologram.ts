/* Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE. */
/**
 * Render the folded spherical field once. Composited rotations move it between
 * audio samples. Level changes only adjust scale and opacity on the cached layers.
 */
const TAU = Math.PI * 2;
export function fieldRadius(a: number, latitude: number, offset: number) {
  const wave = Math.sin(3*a + latitude*3 + offset)*.085 + Math.cos(5*a - latitude*4)*.046;
  return 145 * Math.cos(latitude) * (1 + wave);
}

function paintField(g: CanvasRenderingContext2D, accent: string, pixels: number, inner=false) {
  const unit=pixels/360;
  g.setTransform(unit,0,0,unit,-60*unit,-60*unit);
  g.clearRect(0,0,480,480);
  g.save();
  g.translate(240,240);
  g.globalCompositeOperation='lighter';
  let seed=173;
  const random=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)/4294967296);
  g.fillStyle=accent;
  for(let i=0;i<(inner?460:890);i++){
    const a=random()*TAU, r=65+random()*105, size=random()*1.45;
    g.globalAlpha=.09+random()*.5;
    g.fillRect(Math.cos(a)*r, Math.sin(a)*r, size,size);
  }
  // Each latitude is projected from a warped sphere, tilted around two axes.
  for(let band=0;band<3;band++){
    const tilt=.48+band*.33, ct=Math.cos(tilt), st=Math.sin(tilt);
    g.rotate(band===0?-.48:2.13);
    if(inner !== (band===1))continue;
    for(let row=0;row<46;row++){
      const u=row/45, lat=(u-.5)*2.5;
      g.beginPath();
      for(let j=0;j<=192;j++){
        const a=TAU*j/192, r=fieldRadius(a,lat,band*2);
        const z=145*Math.sin(lat)+19*Math.sin(2*a+3*lat+band)*Math.cos(lat);
        const x=r*Math.cos(a), y=r*Math.sin(a)*ct+z*st;
        if(!j)g.moveTo(x,y);else g.lineTo(x,y);
        if(random()<.075){
          const size=random()*1.45+.45;
          g.globalAlpha=.24+random()*.64;
          g.fillRect(x-size/2,y-size/2,size,size);
        }
      }
      g.closePath();
      g.strokeStyle=band===1?'#479dff':accent;
      g.globalAlpha=(.12+.46*Math.pow(Math.cos(u*6.28),8))*(band===2?.7:1);
      g.lineWidth=row%12===0?1.25:.68;
      g.stroke();
    }
  }
  g.restore();
}

export class VoiceHologram {
  private pixels=0;
  private accent='';
  private level=-1;
  private inner:HTMLCanvasElement|null;
  constructor(private canvas:HTMLCanvasElement,private ctx:CanvasRenderingContext2D){
    this.inner=canvas.parentElement?.querySelector<HTMLCanvasElement>('.jo-undercurrent')??null;
  }
  draw(options:{level:number;visible:boolean;motion:boolean;accent:string;size:number;dpr:number}){
    if(!options.visible || options.size<=0) return;
    const pixels=Math.max(1,Math.round(options.size*Math.min(options.dpr,1.5)));
    if(pixels!==this.pixels || this.accent!==options.accent){
      this.canvas.width=this.canvas.height=pixels;
      paintField(this.ctx,options.accent,pixels);
      const innerCtx=this.inner?.getContext('2d');
      if(this.inner && innerCtx){
        this.inner.width=this.inner.height=pixels;
        paintField(innerCtx,options.accent,pixels,true);
      }
      this.pixels=pixels;
      this.accent=options.accent;
    }
    const level=options.motion?Math.round(Math.min(1,Math.max(0,options.level))*256):0;
    if(level===this.level)return;
    this.level=level;
    this.canvas.style.scale=String(1+level/256*.135);
    this.canvas.style.opacity=String(.82+level/256*.18);
    if(this.inner)this.inner.style.scale=String(1-level/256*.10);
  }
  dispose(){
    this.inner?.style.removeProperty('scale');
    this.canvas.style.removeProperty('scale');
    this.canvas.style.removeProperty('opacity');
  }
}
