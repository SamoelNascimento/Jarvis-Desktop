/* Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE. */
import { it, expect, vi } from 'vitest';
import { HudWindowRequests, isNativeHud } from './hudWindow';
vi.mock('./api', () => ({ apiFetch: vi.fn() }));
const edge='Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/140.0 Edg/140.0';
it('only the dedicated desktop app can request native sizing', () => {
  expect(isNativeHud(edge,'http://localhost:8000/ultron?app=1')).toBe(true);
  expect(isNativeHud(edge,'http://localhost:8000/ultron')).toBe(false);
  expect(isNativeHud(edge.replace('Edg/140.0',''),'http://localhost:8000/ultron?app=1')).toBe(false);
  expect(isNativeHud(edge,'https://example.test/ultron?app=1')).toBe(false);
});
it('superseded queued widget requests never shrink the window', async () => {
  const send=vi.fn().mockResolvedValue({native:true}); const queue=new HudWindowRequests(send,100);
  await Promise.all([queue.set(true),queue.set(false)]);
  expect(send).toHaveBeenCalledTimes(1);
  expect(send.mock.calls[0][0].data).toMatchObject({compact:false,epoch:100,revision:2});
});
it('an in-flight widget request finishes before expansion is sent', async () => {
  let release!:()=>void; const calls:boolean[]=[];
  const send=vi.fn(async (body:any)=>{calls.push(body.data.compact);if(body.data.compact)await new Promise<void>(r=>{release=r});return {native:true};});
  const queue=new HudWindowRequests(send,100);
  const compact=queue.set(true);await Promise.resolve();await Promise.resolve();
  const expand=queue.set(false);expect(calls).toEqual([true]);release();await Promise.all([compact,expand]);
  expect(calls).toEqual([true,false]);
});
it('duplicate React effects do not resize twice', async () => {
  const send=vi.fn().mockResolvedValue({native:true});const queue=new HudWindowRequests(send,100);
  await Promise.all([queue.set(false),queue.set(false)]);expect(send).toHaveBeenCalledTimes(1);
});
it('failed requests can be retried', async () => {
  const send=vi.fn().mockRejectedValueOnce(new Error('offline')).mockResolvedValue({native:true});
  const queue=new HudWindowRequests(send,100);
  await expect(queue.set(false)).rejects.toThrow('offline');await queue.set(false);expect(send).toHaveBeenCalledTimes(2);
});
