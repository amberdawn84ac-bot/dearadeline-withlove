import type { InstructionalContext, ReadinessItem } from '@/lib/classroom-client';

const actions: Record<ReadinessItem['action'], string> = {
  diagnose_then_teach: 'Check readiness, then teach as needed',
  reinforce: 'Reinforce with a different example',
  reteach: 'Reteach with a different model',
  retrieve: 'Recall or reconstruct before help',
  transfer: 'Apply independently in a new setting',
};

export default function ReadinessSummary({ context }: { context: InstructionalContext }) {
  return <details className="mt-5 rounded-xl border border-[#d9cfbc] p-4">
    <summary className="cursor-pointer font-semibold">How this lesson is tailored</summary>
    <p className="mt-3 text-sm">Based on the curriculum and saved, reviewed work when planning began. A missing record is not a failed skill.</p>
    {context.scope === 'unmapped' && <p className="mt-3 text-sm">This exploration has no verified curriculum targets yet. It can still produce reviewable work.</p>}
    {context.foundations.length > 0 && <div className="mt-3">
      <h3 className="font-semibold">Foundations to consider first</h3>
      <ul className="mt-2 space-y-2">{context.foundations.map(item => <li key={item.id} className="text-sm"><strong>{item.title}</strong> · {actions[item.action]}</li>)}</ul>
    </div>}
    {context.targets.length > 0 && <div className="mt-3">
      <h3 className="font-semibold">Learning targets</h3>
      <ul className="mt-2 space-y-2">{context.targets.map(item => <li key={item.id} className="text-sm"><strong>{item.title}</strong> · {actions[item.action]}</li>)}</ul>
    </div>}
    {context.additional_foundations > 0 && <p className="mt-3 text-sm">{context.additional_foundations} additional recorded foundations are outside this lesson's planning window.</p>}
    {(context.graph_incomplete || context.unresolved_targets.length > 0) && <p className="mt-3 text-sm">Some curriculum connections could not be resolved. The lesson does not assume those skills have been covered.</p>}
  </details>;
}
