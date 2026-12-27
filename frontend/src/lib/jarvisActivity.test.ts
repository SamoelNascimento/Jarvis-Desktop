/* Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE. */
import { describe, expect, it } from 'vitest';
import { activityView, EMPTY_ACTIVITY } from './jarvisActivity';
describe('contextual activity controls',()=>{
 it('idle has no interruption controls',()=>expect(activityView('idle',EMPTY_ACTIVITY)).toMatchObject({active:false,music:false}));
 it('desktop narration remains cancellable while HUD is idle',()=>expect(activityView('idle',{...EMPTY_ACTIVITY,online:true,routine:true,music:true})).toMatchObject({active:true,music:true}));
 it('music stays stoppable after narration ends',()=>expect(activityView('idle',{...EMPTY_ACTIVITY,online:true,music:true})).toMatchObject({active:false,music:true}));
 it('browser and workbench requests remain cancellable',()=>{expect(activityView('thinking',EMPTY_ACTIVITY).active).toBe(true);expect(activityView('idle',EMPTY_ACTIVITY,true).active).toBe(true);});
 it('pending cancellation remains visible',()=>expect(activityView('idle',{...EMPTY_ACTIVITY,cancelling:true}).active).toBe(true));
});
