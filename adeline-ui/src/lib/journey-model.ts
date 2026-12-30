/** Topic dependencies are proposed teaching order, not verified curriculum mastery. */
export type JourneyPart = { key: string; section: string; title: string; selected: boolean; complete: boolean; needs_keys: string[] };
export function journeySequence<T extends JourneyPart>(parts: T[], foundations: boolean): T[] {
  const byId = new Map(parts.map(part => [part.key, part]));
  const seen = new Set<string>(), ordered: T[] = [];
  function visit(part: T) {
    if (seen.has(part.key) || part.complete) return;
    seen.add(part.key);
    if (foundations) for (const id of part.needs_keys) {
      const prior = byId.get(id);
      if (prior) visit(prior);
    }
    ordered.push(part);
  }
  parts.filter(part => part.selected).forEach(visit);
  return ordered;
}
export function journeyBranches<T extends JourneyPart>(parts: T[]) {
  const groups = new Map<string, T[]>();
  for (const part of parts) {
    const group = groups.get(part.section) ?? [];
    group.push(part);
    groups.set(part.section, group);
  }
  return [...groups].map(([title, items]) => ({title, items, selected: items.filter(p => p.selected).length}));
}

/** A short journey starts with a smaller selection; the complete topic map stays editable. */
export function initialJourneySelection<T extends JourneyPart>(parts:T[],depth:string):T[] {
  const cap:Record<string,number>={'Quick introduction':1,'Individual investigation':1,'One week':4,'Four weeks':16};
  const limit=cap[depth];
  if(!limit) return parts;
  const leaders=journeyBranches(parts).map(g=>g.items[0]);
  const ids=new Set([...leaders,...parts].map(part=>part.key).filter((id,i,all)=>all.indexOf(id)===i).slice(0,limit));
  return parts.map(part=>({...part,selected:ids.has(part.key)}));
}

/** A changed target invalidates the previous alignment; a choice is not evidence. */
export function targetSelectionPatch(target:string,previous:string|undefined) {
  return target===(previous||'') ? {target} : {target,adaptation:null};
}

/** Both matched and unmatched new alignments require an explicit learner decision. */
export function shouldReviewAlignment(journey:boolean|undefined,lesson:string,alignment:unknown,previous:unknown,sameGuide:boolean) {
  return Boolean(journey&&!lesson&&alignment&&(!previous||!sameGuide));
}
