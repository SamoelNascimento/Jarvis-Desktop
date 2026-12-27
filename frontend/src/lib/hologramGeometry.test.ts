/* Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE. */
import {describe,it,expect} from 'vitest';
import {hologramMesh} from './hologramGeometry';
describe('lightweight projected hologram',()=>{
 it('keeps the entire mesh within its circular frame',()=>{
  const mesh=hologramMesh();expect(mesh.points.length).toBe(147);expect(mesh.edges.length).toBeGreaterThan(200);
  for(const p of mesh.points){expect(Number.isFinite(p.x+p.y+p.depth)).toBe(true);expect(Math.hypot(p.x-240,p.y-240)).toBeLessThanOrEqual(153.001);}
 });
 it('is deterministic and differentiates front/back wires without random frames',()=>{
  expect(hologramMesh()).toEqual(hologramMesh());expect(new Set(hologramMesh().edges.map(e=>e.opacity)).size).toBe(2);
 });
});
