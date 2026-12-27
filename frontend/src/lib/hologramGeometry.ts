/* Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE. */
/** Deterministic projected mesh: calculated once, drawn as static SVG. */
export type WirePoint = { x: number; y: number; depth: number };
export function hologramMesh() {
  const rows=7, columns=21, points: WirePoint[]=[];
  for(let row=0;row<rows;row++) {
    const latitude=(-72+row*24)*Math.PI/180;
    for(let col=0;col<columns;col++) {
      const angle=(col/columns*Math.PI*2)+(row%2?.11:0);
      const x=153*Math.cos(latitude)*Math.sin(angle), y=153*Math.sin(latitude), z=153*Math.cos(latitude)*Math.cos(angle);
      const rx=x*Math.cos(.48)+z*Math.sin(.48), rz=-x*Math.sin(.48)+z*Math.cos(.48);
      const ry=y*Math.cos(.18)-rz*Math.sin(.18), depth=y*Math.sin(.18)+rz*Math.cos(.18);
      points.push({x:240+(rx*Math.cos(-.12)-ry*Math.sin(-.12)),y:240+(rx*Math.sin(-.12)+ry*Math.cos(-.12)),depth});
    }
  }
  const edges: { from: WirePoint; to: WirePoint; opacity: number }[]=[];
  const edge=(a:number,b:number)=>edges.push({from:points[a],to:points[b],opacity:(points[a].depth+points[b].depth)/2>0?.28:.08});
  for(let row=0;row<rows;row++)for(let col=0;col<columns;col++){
    const i=row*columns+col;edge(i,row*columns+(col+1)%columns);
    if(row<rows-1){edge(i,i+columns);if(col%2===row%2)edge(i,(row+1)*columns+(col+1)%columns);}
  }
  return {points,edges};
}
