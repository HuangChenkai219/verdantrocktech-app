import {useId} from 'react';

/** Animate the parts in their local SVG coordinate space. A quick exit does not
 * interrupt an ongoing gesture. Motion never starts from a business action. */
export function moveIcon(element: HTMLElement) {
  if (document.documentElement.dataset.motion === 'reduce' ||
      window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const svg = element.querySelector<SVGSVGElement>('.module-symbol svg');
  if (!svg || svg.getAnimations({subtree: true}).some(a => a.playState === 'running')) return;

  function play(selector: string, transforms: string[], duration: number, delay = 0) {
    svg?.querySelector(selector)?.animate(
      transforms.map(transform => ({transform, easing: 'cubic-bezier(.35,0,.32,1)'})),
      {duration, delay}
    );
  }
  switch(svg.dataset.glyph) {
    case 'material':
      play('.vessel', ['rotate(0deg)','rotate(-13deg)','rotate(9deg)','rotate(-4deg)','rotate(0deg)'], 680);
      play('.liquid', ['rotate(0deg)','rotate(16deg)','rotate(-12deg)','rotate(7deg)','rotate(-3deg)','rotate(0deg)'], 825, 28);
      break;
    case 'customers':
      play('.person-back', ['none','translate(-2px,-1px)','translate(.35px,0)','none'], 500);
      play('.person-front', ['none','translate(1.3px,-1.55px)','translate(0,.25px)','none'], 530, 64);
      break;
    case 'leads':
      play('.layer-top', ['none','translateY(-2px)','none'], 460);
      play('.layer-bottom', ['none','translateY(1.65px)','none'], 460, 60);
      break;
    case 'settings':
      play('.slider-one', ['none','translateX(4px)','none'], 540);
      play('.slider-two', ['none','translateX(-4px)','none'], 540, 45);
      break;
    case 'workbench':
      for (let i=0;i<4;i++) play('rect:nth-of-type('+(i+1)+')', ['none','scale(.72)','none'], 370, i*56);
  }
}

export function ModuleIcon({path,selected}: {path:string;selected:boolean}) {
  const clip = useId().replace(/:/g,'');
  const flask='M9 3v6L3.3 18.5C2.6 19.7 3.4 21 5 21h14c1.6 0 2.4-1.3 1.7-2.5L15 9V3Z';
  const glyph=path.slice(1);
  const fill=selected?'currentColor':'none';
  return <span className="module-symbol" data-selected={selected} aria-hidden="true">
    <svg width="21" height="21" viewBox="0 0 24 24" data-glyph={glyph} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      {glyph==='workbench'&&<g fill={fill}>
        <rect x="3" y="3" width="7" height="10" rx="1.7"/>
        <rect x="14" y="3" width="7" height="6" rx="1.7"/>
        <rect x="14" y="13" width="7" height="8" rx="1.7"/>
        <rect x="3" y="17" width="7" height="4" rx="1.7"/>
      </g>}
      {glyph==='leads'&&<>
        <path className="layer-top" d="M3 7l8-4a2.2 2.2 0 0 1 2 0l8 4a.7.7 0 0 1 0 1.2l-8 4a2.2 2.2 0 0 1-2 0l-8-4A.7.7 0 0 1 3 7Z" fill={fill}/>
        <path d="m2.7 12.3 8.3 4.2a2.2 2.2 0 0 0 2 0l8.3-4.2" />
        <path className="layer-bottom" d="m2.7 16.8 8.3 4.2a2.2 2.2 0 0 0 2 0l8.3-4.2" />
      </>}
      {glyph==='customers'&&<>
        <g className="person-back" fill={fill}>
          <circle cx="16.9" cy="8.6" r="2.85"/>
          <path d="M16 14.2c3.7-.2 6 1.7 6 5v.6h-4.1"/>
        </g>
        <g className="person-front" fill={fill}>
          <circle cx="8.5" cy="7.4" r="3.55"/>
          <path d="M2 19.8c0-4 2.4-6.1 6.5-6.1s6.5 2.1 6.5 6.1Z"/>
        </g>
      </>}
      {glyph==='material'&&<>
        <defs><clipPath id={clip}><path d={flask}/></clipPath></defs>
        <g className="vessel">
          <path d={flask} fill={fill}/>
          <g clipPath={'url(#'+clip+')'}>
            <path className="liquid" d="M0 14.8 Q5 12 11.8 14.1 T24 13.8V27H0Z" fill={selected?'var(--action)':'currentColor'} fillOpacity={selected?1:.28} stroke={selected?'var(--action)':'currentColor'} strokeWidth="1.35"/>
          </g>
          <path d={flask}/><path d="M7 3h10"/>
          <circle cx="10" cy="17.4" r=".85" stroke="none" fill="currentColor"/>
        </g>
      </>}
      {glyph==='settings'&&<>
        <path d="M3 7h18M3 17h18"/>
        <g className="slider-one"><circle cx="8" cy="7" r="3" fill={selected?'currentColor':'var(--rail)'}/></g>
        <g className="slider-two"><circle cx="16" cy="17" r="3" fill={selected?'currentColor':'var(--rail)'}/></g>
      </>}
    </svg>
  </span>
}
