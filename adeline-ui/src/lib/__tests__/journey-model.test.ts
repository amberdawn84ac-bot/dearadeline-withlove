import { describe, expect, it } from 'vitest';
import { initialJourneySelection, journeyBranches, journeySequence } from '../journey-model';
const parts = [
  {key:'a',section:'Foundations',title:'Basics',selected:false,complete:false,needs_keys:[]},
  {key:'b',section:'Motion',title:'Motion',selected:false,complete:false,needs_keys:['a']},
  {key:'c',section:'Motion',title:'Project',selected:true,complete:false,needs_keys:['a','b']},
  {key:'d',section:'Electricity',title:'Circuits',selected:false,complete:false,needs_keys:[]},
];
describe('student journeys',()=>{
  it('includes the transitive proposed foundations once, even when displayed out of order',()=>{
    expect(journeySequence([...parts].reverse(),true).map(p=>p.key)).toEqual(['a','b','c']);
  });
  it('lets learners narrow the proposed sequence and preserves branches',()=>{
    expect(journeySequence(parts,false).map(p=>p.key)).toEqual(['c']);
    expect(journeyBranches(parts).map(g=>[g.title,g.selected])).toEqual([['Foundations',0],['Motion',1],['Electricity',0]]);
  });
  it('keeps the whole map when a learner chooses a short route',()=>{
    const short=initialJourneySelection(parts,'Quick introduction');
    expect(short).toHaveLength(parts.length);
    expect(short.filter(p=>p.selected).map(p=>p.key)).toEqual(['a']);
  });
  it('sets aside covered parts without treating them as academic evidence',()=>{
    expect(journeySequence(parts.map(p=>p.key==='a'?{...p,complete:true}:p),true).map(p=>p.key)).toEqual(['b','c']);
  });
});
