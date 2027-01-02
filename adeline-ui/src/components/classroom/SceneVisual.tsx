'use client';

import { useState, type ReactNode } from 'react';
import type { SceneVisual as Visual, VisualElement } from '@/lib/classroom-client';

export function LessonImage({ src, alt }: { src?: string | null; alt: string }) {
  const [failed, setFailed] = useState(false);
  if (!src || failed || !/^(https:\/\/|\/lesson-media\/[a-z0-9-]+\.jpg$)/i.test(src)) {
    return <p className="rounded-lg bg-[#f2ead7] p-3">Image unavailable. {alt}</p>;
  }
  return <img src={src} alt={alt} onError={() => setFailed(true)} className="mx-auto h-auto max-h-[30rem] w-full rounded-xl object-contain" />;
}

// Scale using the full signed domain. Divide first when subtracting the endpoints
// would overflow. Equal values (including all-zero charts) have a stable origin.
export function position(value: number, min: number, max: number): number {
  if (min === max) return 0;
  const span = max - min;
  const ratio = Number.isFinite(span) ? (value - min) / span :
    (value / 2 - min / 2) / (max / 2 - min / 2);
  return Math.min(100, Math.max(0, ratio * 100));
}
function display(value: number) { return String(value); }

function SignedChart({element}: {element: VisualElement}) {
  const labels = element.labels || [];
  const values = element.values || [];
  const min = Math.min(0, ...values), max = Math.max(0, ...values);
  const zero = position(0, min, max);
  return <>
    <figcaption className="font-serif text-xl font-semibold">{element.text || 'Comparison'}</figcaption>
    <ul className="mt-4 space-y-3" aria-label="Chart values">
      {labels.map((label, index) => {
        const value = values[index], end = position(value, min, max);
        return <li key={index} className="grid min-w-0 gap-1">
          <div className="flex min-w-0 flex-wrap items-baseline justify-between gap-x-3">
            <span className="min-w-0 break-words text-sm font-medium">{label}</span>
            <span className="tabular-nums font-semibold">{display(value)}</span>
          </div>
          <div aria-hidden="true" className="relative h-6 w-full rounded bg-[#f0eee5]">
            <div className={'absolute inset-y-1 rounded-sm '+(value < 0 ? 'bg-[#50757a]' : 'bg-[#a27e32]')}
              data-chart-bar={index} style={{left:Math.min(zero,end)+'%',width:Math.abs(end-zero)+'%'}}/>
            <div className="absolute inset-y-0 border-l-2 border-[#183d32]" style={{left:zero+'%'}}/>
          </div>
        </li>;
      })}
    </ul>
    <div aria-hidden="true" className="mt-2 flex justify-between text-xs text-[#456054]"><span>{min}</span><span>{max}</span></div>
    {min < 0 && max > 0 && <p className="mt-2 text-xs">Vertical line = zero. Negative values extend left; positive values extend right.</p>}
    {element.alt && <p className="mt-2 text-sm leading-6">{element.alt}</p>}
  </>;
}

function NumberLine({element}:{element: VisualElement}) {
  const values=element.values || [], labels=element.labels || [];
  const [selected,setSelected]=useState(0);
  if(values.length<2 || values.length!==labels.length)return null;
  const min=values[0], max=values[values.length-1], index=Math.min(selected,values.length-1);
  return <>
    <figcaption className="font-serif text-xl font-semibold">{element.text}</figcaption>
    <div className="mx-4 mb-3 mt-6">
      <div className="relative h-9" aria-hidden="true">
        <div className="absolute inset-x-0 top-4 h-0.5 bg-[#183d32]"/>
        {values.map((value,i)=><span key={i} data-number-position={i} style={{left:position(value,min,max)+'%'}}
          className={'absolute top-3 h-3 w-3 -translate-x-1/2 rounded-full border border-[#183d32] '+(i===index?'z-10 scale-150 bg-[#b78535] ring-2 ring-white':'bg-[#183d32]')}/>)}
      </div>
      <div aria-hidden="true" className="flex justify-between text-sm tabular-nums"><span>{display(min)}</span><span>{display(max)}</span></div>
    </div>
    <p className="rounded-lg bg-[#e7efdf] p-3 font-semibold" aria-live="polite">{labels[index]} · {display(values[index])}</p>
    <div className="mt-3 flex flex-wrap gap-2" aria-label="Select a marked position">
      {labels.map((label,i)=><button type="button" key={i} aria-pressed={i===index} onClick={()=>setSelected(i)}
        className={'min-h-11 rounded-lg border px-3 py-2 text-sm focus-visible:ring-2 focus-visible:ring-[#183d32] '+(i===index?'border-[#183d32] bg-[#183d32] text-white':'border-[#c1baaa] bg-white')}>
        {label} <span className="tabular-nums">({display(values[i])})</span>
      </button>)}
    </div>
    <p className="mt-3 text-sm leading-6">{element.alt}</p>
  </>;
}

function FractionArea({element}:{element: VisualElement}) {
  const [n,d]=element.values || [];
  if(!Number.isInteger(n)||!Number.isInteger(d)||d<1||d>12||n<0||n>d)return null;
  return <>
    <figcaption className="font-serif text-xl font-semibold">{element.text}</figcaption>
    <div className="my-4 grid items-center gap-4 sm:grid-cols-[5rem_minmax(0,1fr)]">
      <div aria-label={n+' over '+d} className="mx-auto w-16 text-center text-3xl font-semibold tabular-nums">
        <div className="border-b-2 border-current">{n}</div><div>{d}</div>
      </div>
      <div>
        <svg role="img" aria-label={n+' of '+d+' equal parts shaded'} viewBox="0 0 360 76" className="w-full">
          {Array.from({length:d},(_,i)=><rect aria-hidden="true" key={i} data-shaded={i<n} x={3+i*354/d} y="3" width={354/d} height="70" fill={i<n?'#37654b':'#fff9ec'} stroke="#183d32" strokeWidth="1.5"/>)}
        </svg>
        <p className="mt-2 text-sm text-center">{n} of {d} equal parts of one whole</p>
      </div>
    </div>
    <p className="text-sm leading-6">{element.alt}</p>
  </>;
}

function OrderedVisual({element}:{element: VisualElement}) {
  const timeline=element.type==='timeline', labels=element.labels||[], values=element.values||[];
  return <>
    <figcaption className="font-serif text-xl font-semibold">{element.text}</figcaption>
    {timeline&&<p className="mt-1 text-xs">Chronological order · spacing not to scale</p>}
    <ol className="mt-4 space-y-2" aria-label={timeline?'Events in chronological order':'Process stages in order'}>
      {labels.map((label,i)=><li key={i} className="relative grid gap-2 grid-cols-[auto_minmax(0,1fr)]">
        <div className="flex w-12 flex-col items-center">
          <span className="flex min-h-10 min-w-10 items-center justify-center rounded-full bg-[#183d32] px-2 text-sm font-semibold text-white">{i+1}</span>
          {i<labels.length-1&&<span aria-hidden="true" className="my-1 text-xl leading-5">↓</span>}
        </div>
        <div className="mb-1 min-w-0 rounded-xl border border-[#d9cfbc] bg-[#fff9ec] p-3">
          {timeline&&<p className="mb-1 text-sm font-bold text-[#785c27]">{values[i]<0?Math.abs(values[i])+' BCE':values[i]+' CE'}</p>}
          <p className="break-words leading-6">{label}</p>
        </div>
      </li>)}
    </ol>
    <p className="mt-3 text-sm leading-6">{element.alt}</p>
  </>;
}
function LayerSketch({element}: {element: VisualElement}) {
  const labels = element.labels ?? [];
  const palette = ['#dce9ee', '#c3dcd5', '#e7d7aa', '#acbca9'];
  return <>
    <figcaption className="mb-3 font-serif text-xl font-semibold">{element.text || 'Cross-section'}</figcaption>
    <ol aria-label="Layers from top to bottom" className="space-y-1">
      {labels.map((label,i) => <li key={i} className="grid grid-cols-[minmax(64px,1fr)_minmax(0,2fr)] items-center gap-3">
        <svg viewBox="0 0 100 64" className="h-16 w-full" aria-hidden="true">
          <path d="M3 2Q50 -2 97 2L97 62Q50 66 3 62Z" fill={palette[i % palette.length]} stroke="#36584e" strokeWidth="1.5"/>
          <path d="M13 19Q50 9 87 19M13 39Q50 29 87 39" fill="none" stroke="#36584e" strokeOpacity=".3" strokeLinecap="round"/>
          <circle cx="50" cy="32" r="11" fill="#fffdf7" stroke="#36584e"/>
          <text x="50" y="36" textAnchor="middle" fontSize="11" fill="#183d32">{i+1}</text>
        </svg>
        <span className="min-w-0 break-words border-b border-dashed border-[#b8b59f] py-2">{label}</span>
      </li>)}
    </ol>
    <p className="mt-2 text-xs">Schematic · layer thickness not to scale.</p>
    {element.alt && <p className="mt-2 text-sm leading-6">{element.alt}</p>}
  </>;
}

function ConceptMap({element}:{element: VisualElement}) {
  const rows = (element.rows ?? []).filter(row => row.length === 3);
  const [selected,setSelected] = useState<number | null>(null);
  return <>
    <figcaption className="mx-auto max-w-md rounded-2xl border-2 border-[#315747] bg-[#e4eee0] p-4 text-center font-serif text-2xl font-semibold break-words">{element.text}</figcaption>
    <ul className="mt-1 grid grid-cols-1 gap-4 sm:grid-cols-2" aria-label="Relationships from the central concept">
      {rows.map(([relation,concept,detail],i) => <li key={i} className="min-w-0">
        <div className="flex flex-col items-center text-center">
          <svg viewBox="0 0 60 26" aria-hidden="true" className="h-7 w-16"><path d="M30 1Q26 11 30 23m-7-7 7 7 7-7" fill="none" stroke="#a27e32" strokeLinecap="round" strokeWidth="2"/></svg>
          <span className="break-words px-2 text-sm font-semibold text-[#725723]">{relation}</span>
        </div>
        <button type="button" aria-pressed={selected===i} onClick={()=>setSelected(selected===i?null:i)}
          className={`mt-2 w-full min-w-0 rounded-xl border p-3 text-left focus-visible:ring-2 focus-visible:ring-[#315747] ${selected===i?'border-[#315747] bg-[#e4eee0] ring-2 ring-[#315747]':'border-[#d9cfbc] bg-[#fff9ec]'}`}>
          <span className="block break-words font-serif text-lg font-semibold">{concept}</span>
          <span className="mt-1 block break-words text-sm leading-6">{detail}</span>
        </button>
        <span className="sr-only">{element.text} {relation} {concept}</span>
      </li>)}
    </ul>
    <p className="mt-4 text-sm leading-6">{element.alt}</p>
  </>;
}

function AnnotatedImage({element}:{element: VisualElement}) {
  const rows = (element.rows??[]).filter(row=>row.length===2);
  return <>
    <figcaption className="mb-3 font-serif text-xl font-semibold">{element.text}</figcaption>
    <LessonImage key={element.url} src={element.url} alt={element.alt || 'Sourced lesson illustration'}/>
    <h4 className="mt-4 font-semibold">Observation key</h4>
    <p className="mt-1 text-sm leading-6">Study prompts: compare these with the original source. The image has not been independently checked for each label.</p>
    <dl className="mt-2 grid gap-2 sm:grid-cols-2">
      {rows.map(([feature,observation],i)=><div key={i} className="min-w-0 rounded-xl border border-[#d9cfbc] bg-[#f9f3e4] p-3">
        <dt className="break-words font-semibold">{feature}</dt><dd className="mt-1 break-words text-sm leading-6">{observation}</dd>
      </div>)}
    </dl>
  </>;
}

export default function SceneVisual({ visual, activeId, hiddenIds = [], notebook = true }: { visual: Visual; activeId?: string | null; hiddenIds?: string[]; notebook?: boolean }) {
  return <section aria-label="Visual explanation" className={notebook ? 'space-y-4 rounded-2xl border border-[#d4c5a7] bg-[#f9f3e4] p-3 sm:p-5' : 'space-y-4'}>
    <div className="grid min-w-0 gap-4">
      {visual.elements.filter(element => !hiddenIds.includes(element.id)).map(element => {
        const marked = activeId === element.id;
        const frame = `min-w-0 rounded-2xl border border-[#d9cfbc] p-4 ${notebook ? 'bg-[#fffdf7] shadow-sm' : 'bg-white'} ${marked ? 'ring-2 ring-[#bba978] ring-offset-2' : ''}`;
        const figure=(content:ReactNode)=><figure key={element.id} id={`visual-${element.id}`} className={frame}>{content}</figure>;
        if (element.type === 'concept_map') return figure(<ConceptMap element={element}/>);
        if (element.type === 'annotated_image') return figure(<AnnotatedImage element={element}/>);
        if (element.type === 'number_line') return figure(<NumberLine element={element}/>);
        if (element.type === 'fraction_area') return figure(<FractionArea element={element}/>);
        if (element.type === 'process' || element.type === 'timeline') return figure(<OrderedVisual element={element}/>);
        if (element.type === 'chart' && element.labels && element.values) return figure(<SignedChart element={element}/>);
        if (element.type === 'layer_stack' && element.labels) {
          return figure(<LayerSketch element={element}/>);
        }
        if (element.type === 'table' && element.headers && element.rows) {
          return <div key={element.id} id={`visual-${element.id}`} className={`${frame} overflow-x-auto`} tabIndex={0} role="region" aria-label={element.text || 'Data table'}>
            <table className="w-full text-left text-sm"><caption className="mb-2 text-left font-semibold">{element.text || 'Table'}</caption>
              <thead><tr>{element.headers.map((header,i) => <th scope="col" key={i} className="border-b p-2">{header}</th>)}</tr></thead>
              <tbody>{element.rows.map((row, index) => <tr key={index}>{row.map((cell, cellIndex) => <td key={cellIndex} className="border-b p-2">{cell}</td>)}</tr>)}</tbody>
            </table>
          </div>;
        }
        if (element.type === 'image') {
          return figure(<><LessonImage key={element.url} src={element.url} alt={element.alt || 'Lesson illustration'} />
            {element.text && <figcaption className="mt-2 leading-7">{element.text}</figcaption>}</>);
        }
        return <div key={element.id} id={`visual-${element.id}`} className={frame}>
          {element.type === 'formula' ? <p className="break-words font-mono text-xl">{element.text}</p> : <p className="break-words text-lg leading-8">{element.text}</p>}
        </div>;
      })}
    </div>
    {!hiddenIds.length && <p className="text-lg leading-8">{visual.reading}</p>}
  </section>;
}
