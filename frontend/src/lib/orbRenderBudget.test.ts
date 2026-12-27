/* Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE. */
import { describe, expect, it } from 'vitest';
import { OrbRenderBudget, orbPixelRatio } from './orbRenderBudget';
describe('demand-driven orb',()=>{
 it('keeps active response animation at 30 FPS even on 120 Hz screens',()=>{
  const budget=new OrbRenderBudget();let count=0;
  for(let frame=0;frame<120;frame++)if(budget.accept(frame*1000/120,true,true))count++;
  expect(count).toBe(30);
 });
 it('settles once and performs no expensive redraws during long idle',()=>{
  const budget=new OrbRenderBudget();let later=0;
  for(let t=0;t<1000;t+=16)budget.accept(t,false,true,'idle');
  for(let t=1000;t<60000;t+=16)if(budget.accept(t,false,true,'idle'))later++;
  expect(later).toBe(0);
 });
 it('draws immediately on state, accent, size or visibility changes',()=>{
  const budget=new OrbRenderBudget();budget.accept(0,false,true,'idle:400:cyan');
  expect(budget.accept(2000,false,true,'listen:400:cyan')).toBe(true);
  expect(budget.accept(2010,false,true,'listen:500:blue')).toBe(true);
  expect(budget.accept(2020,true,false)).toBe(false);
  expect(budget.accept(2030,true,true)).toBe(true);
 });
 it('can invalidate an unchanged cached frame explicitly',()=>{
  const budget=new OrbRenderBudget();budget.accept(0,false,true);
  expect(budget.accept(2000,false,true)).toBe(false);
  budget.invalidate();expect(budget.accept(2001,false,true)).toBe(true);
 });
 it('does not render hidden active scenes and resumes immediately',()=>{
  const budget=new OrbRenderBudget();let draws=0;
  for(let frame=0;frame<600;frame++)if(budget.accept(frame*16,true,false,'speaking'))draws++;
  expect(draws).toBe(0);expect(budget.accept(9601,true,true,'speaking')).toBe(true);
 });
 it('reduced motion produces one frame per state change without settling',()=>{
  const budget=new OrbRenderBudget();let draws=0;
  for(let frame=0;frame<120;frame++)if(budget.accept(frame*16,false,true,'idle',false))draws++;
  expect(draws).toBe(1);expect(budget.accept(3000,false,true,'speaking',false)).toBe(true);
 });
 it('bounds canvas density without reducing text resolution',()=>{expect(orbPixelRatio(1)).toBe(1);expect(orbPixelRatio(2)).toBe(1.25);expect(orbPixelRatio(3)).toBe(1.25);});
});
