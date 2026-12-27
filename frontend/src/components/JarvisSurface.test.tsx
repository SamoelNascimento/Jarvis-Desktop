/* Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE. */
import { renderToStaticMarkup } from 'react-dom/server';
import { it, expect } from 'vitest';
import { JarvisSurface, type JarvisAppearance } from './JarvisSurface';
const appearance:JarvisAppearance={compact:true,custom:true,motion:false,variables:{'--jw-accent':'#123456'}};
it('widget and theme survive all speech-phase renders',()=>{
  for(const phase of ['idle','listening','thinking','speaking','idle']){
    const html=renderToStaticMarkup(<JarvisSurface className={`jv jv-${phase}`} appearance={appearance}>content</JarvisSurface>);
    expect(html).toContain(`jv-${phase}`);expect(html).toContain('jw-compact');expect(html).toContain('jw-custom');expect(html).toContain('jw-reduced');expect(html).toContain('--jw-accent:#123456');
  }
});
it('expanded mode has no leftover compact class',()=>{
  const html=renderToStaticMarkup(<JarvisSurface className="jv jv-speaking" appearance={{...appearance,compact:false}}>content</JarvisSurface>);
  expect(html).not.toContain('jw-compact');expect(html).toContain('jv-speaking');
});
