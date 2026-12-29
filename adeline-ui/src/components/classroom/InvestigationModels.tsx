'use client';

import type { ActivityInputs } from '@/lib/classroom-client';
import { dcCircuit, fractionCompare } from '@/lib/classroom-models';

const format = (value: number) => value.toLocaleString(undefined, { maximumFractionDigits: 3 });
type Props = { inputs: ActivityInputs; change: (patch: ActivityInputs) => void };

function Control({ label, value, min, max, step = 1, unit = '', change }: {
  label: string; value: number; min: number; max: number; step?: number; unit?: string; change: (value: number) => void;
}) {
  return <label className="grid gap-2 rounded-xl bg-white p-3 font-medium">
    <span>{label}: <b className="tabular-nums">{format(value)} {unit}</b></span>
    <input aria-label={label} type="range" min={min} max={max} step={step} value={value}
      onChange={event => change(Number(event.target.value))} className="h-11 w-full accent-emerald-800" />
  </label>;
}

function CircuitSchematic({ series, closed }: { series: boolean; closed: boolean }) {
  const wire = closed ? '#37654b' : '#64746b';
  return <svg viewBox="0 0 360 216" role="img"
    aria-label={`Circuit diagram: ${series ? 'two resistors in one series path' : 'two resistors on separate parallel branches'}, source switch ${closed ? 'closed' : 'open'}.`}
    className="w-full rounded-xl bg-white">
    <g fill="none" stroke={wire} strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
      <path d="M34 86V34H64M96 34H112M34 104V184H320"/>
      <path d={closed ? 'M64 34H96' : 'M64 34L91 17'}/>
      {series ? <path d="M112 34V91H130M182 91H232M284 91H320V184"/> :
        <path d="M112 34V147M112 76H188M240 76H320V184M112 147H188M240 147H320"/>}
      <path d="M20 86H48M26 104H42" stroke="#a27e32" strokeWidth="4"/>
    </g>
    <g fill={wire}><circle cx="64" cy="34" r="4"/><circle cx="96" cy="34" r="4"/>
      {!series && <><circle cx="112" cy="76" r="4"/><circle cx="320" cy="147" r="4"/></>}
    </g>
    <g fill="#f5ead1" stroke="#183d32" strokeWidth="2">
      {series ? <><rect x="130" y="82" width="52" height="18" rx="2"/><rect x="232" y="82" width="52" height="18" rx="2"/></> :
        <><rect x="188" y="67" width="52" height="18" rx="2"/><rect x="188" y="138" width="52" height="18" rx="2"/></>}
    </g>
    <g fill="#183d32" fontSize="13" fontWeight="600">
      <text x="10" y="78">+</text><text x="10" y="120">−</text>
      <text x="120" y="25">Switch {closed ? 'closed' : 'open'}</text>
      {series ? <><text x="142" y="75">A</text><text x="244" y="75">B</text></> :
        <><text x="207" y="59">A</text><text x="207" y="130">B</text></>}
      <text x="16" y="204">Ideal DC source</text><text x="242" y="204">{series ? 'Series' : 'Parallel'}</text>
    </g>
  </svg>;
}

export function CircuitView({ inputs, change }: Props) {
  const model = dcCircuit(inputs), series = inputs.topology === 'series', closed = inputs.switch_state === 'closed';
  const results = [
    ['Source', Number(inputs.voltage_v), model.sourceCurrent, model.sourcePower],
    ['Resistor A', model.voltageA, model.currentA, model.powerA],
    ['Resistor B', model.voltageB, model.currentB, model.powerB],
  ] as const;
  const select = (key: 'topology' | 'switch_state', value: string) => change({ [key]: value });
  return <div className="space-y-4">
    <p>Compare two resistors in one path or in separate branches. Open and close the source switch to investigate what completes a circuit.</p>
    <div className="grid gap-3 sm:grid-cols-2">
      <Control label="Source voltage" value={Number(inputs.voltage_v)} min={1} max={12} unit="V" change={value => change({ voltage_v: value })}/>
      <Control label="Resistance A" value={Number(inputs.resistance_a)} min={10} max={100} step={10} unit="Ω" change={value => change({ resistance_a: value })}/>
      <Control label="Resistance B" value={Number(inputs.resistance_b)} min={10} max={100} step={10} unit="Ω" change={value => change({ resistance_b: value })}/>
    </div>
    <fieldset className="flex flex-wrap gap-2"><legend className="mb-2 font-semibold">Circuit arrangement</legend>
      {(['series', 'parallel'] as const).map(value => <label key={value} className="flex min-h-11 items-center gap-2 rounded-xl border border-[#bba978] bg-white px-4 py-2"><input type="radio" name="dc-topology" checked={inputs.topology === value} onChange={() => select('topology', value)}/>{value === 'series' ? 'Series' : 'Parallel'}</label>)}
    </fieldset>
    <fieldset className="flex flex-wrap gap-2"><legend className="mb-2 font-semibold">Source switch</legend>
      {(['open', 'closed'] as const).map(value => <label key={value} className="flex min-h-11 items-center gap-2 rounded-xl border border-[#bba978] bg-white px-4 py-2"><input type="radio" name="dc-switch" checked={inputs.switch_state === value} onChange={() => select('switch_state', value)}/>{value === 'open' ? 'Open switch' : 'Closed switch'}</label>)}
    </fieldset>
    <CircuitSchematic series={series} closed={closed}/>
    <div aria-live="polite" className="space-y-3 rounded-xl bg-white p-4">
      <p className="font-semibold">Equivalent connected load: {format(model.load)} Ω</p>
      {!closed && <p className="rounded-lg bg-[#f2ead7] p-3">The switch interrupts the source circuit. All currents and resistor power are zero; the source still has its voltage.</p>}
      <div className="overflow-x-auto"><table className="w-full text-left text-sm">
        <caption className="mb-2 text-left font-semibold">Measured model values</caption>
        <thead><tr>{['Part', 'Voltage (V)', 'Current (mA)', 'Power (W)'].map(label => <th key={label} scope="col" className="border-b p-2">{label}</th>)}</tr></thead>
        <tbody>{results.map(([label, voltage, current, power]) => <tr key={label}>
          <th scope="row" className="border-b p-2 font-medium">{label}</th>
          <td className="border-b p-2 tabular-nums">{format(voltage)}</td><td className="border-b p-2 tabular-nums">{format(current * 1000)}</td><td className="border-b p-2 tabular-nums">{format(power)}</td>
        </tr>)}</tbody>
      </table></div>
      <p className="text-sm">1,000 mA = 1 A. Source power: {format(model.sourcePower)} W; resistor power combined: {format(model.powerA + model.powerB)} W.</p>
    </div>
    <p className="text-sm">Virtual ideal model: fixed resistances, no battery internal resistance, heating effects, wire resistance or component ratings. The displayed connected-load resistance is the value of the two resistors, not the resistance of an open circuit. Do not use this model as physical wiring instructions.</p>
  </div>;
}

export function FractionCompareView({ inputs, change }: Props) {
  const model = fractionCompare(inputs);
  const parts = (suffix: 'a' | 'b') => {
    const n = Number(inputs['numerator_' + suffix]), d = Number(inputs['denominator_' + suffix]), label = suffix.toUpperCase();
    return <article key={suffix} className="min-w-0 space-y-3 rounded-xl bg-white p-3">
      <div className="flex items-center justify-between gap-2"><h4 className="font-semibold">Fraction {label}</h4><p className="text-2xl font-semibold tabular-nums" aria-label={n + ' over ' + d}>{n}/{d}</p></div>
      <div role="img" aria-label={`Fraction ${label}: ${n} of ${d} equal parts shaded`} className="grid h-16 w-full overflow-hidden rounded-md border-2 border-[#183d32]" style={{gridTemplateColumns: `repeat(${d}, minmax(0, 1fr))`}}>
        {Array.from({length:d}, (_,i) => <span key={i} data-fraction-shaded={i < n} aria-hidden="true" className={`border-r border-[#183d32] last:border-r-0 ${i < n ? suffix === 'a' ? 'bg-[#37654b]' : 'bg-[#427c9a]' : 'bg-[#fff9ec]'}`}/>)}
      </div>
      <Control label={`Equal parts in ${label}`} value={d} min={1} max={12} change={value => change({ ['denominator_' + suffix]: value, ['numerator_' + suffix]: Math.min(n, value) })}/>
      <Control label={`Shaded parts in ${label}`} value={n} min={0} max={d} change={value => change({ ['numerator_' + suffix]: value })}/>
    </article>;
  };
  const sign = model.relation === 'less' ? '<' : model.relation === 'greater' ? '>' : '=';
  const na = Number(inputs.numerator_a), da = Number(inputs.denominator_a), nb = Number(inputs.numerator_b), db = Number(inputs.denominator_b);
  return <div className="space-y-4">
    <p>Both strips represent the same-sized whole. Divide them into equal parts and change the shading. If you reduce the number of available parts below the number shaded, the shading adjusts to fit.</p>
    <div className="space-y-3">{parts('a')}{parts('b')}</div>
    <div className="space-y-3 rounded-xl bg-white p-4" aria-live="polite">
      <h4 className="font-semibold">Compare the fractions exactly</h4>
      <p className="text-2xl font-semibold tabular-nums" aria-label={`Fraction A is ${model.relation === 'equal' ? 'equal to' : model.relation + ' than'} fraction B`}>{na}/{da} {sign} {nb}/{db}</p>
      <p>Partition each whole into {model.common} equal parts. The equivalent fractions are <b>{model.left}/{model.common}</b> and <b>{model.right}/{model.common}</b>.</p>
      <p className="text-sm">The comparison uses whole-number equivalents, not rounded decimal values.</p>
    </div>
  </div>;
}
