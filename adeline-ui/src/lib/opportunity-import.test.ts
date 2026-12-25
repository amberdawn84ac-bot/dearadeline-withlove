import { beforeEach, describe, expect, it, vi } from 'vitest';
import { importLegacyOpportunities } from './opportunity-import';

const key='scout:v1:learner';
const a='https://4-h.org/one', b='https://4-h.org/two';
const one={item:{url:a,title:'One'},stage:'Saved'};
const two={item:{url:b,title:'Two'},stage:'Preparing'};
const put=(value:unknown)=>localStorage.setItem(key,JSON.stringify(value));
const read=()=>JSON.parse(localStorage.getItem(key)||'{}');

describe('legacy opportunity saves',()=>{
  beforeEach(()=>localStorage.clear());

  it('acknowledges only saved entries and keeps conflicting or unavailable versions',async()=>{
    put({[a]:one,[b]:two});
    const submit=vi.fn().mockResolvedValueOnce({saved:true}).mockRejectedValueOnce(Error('Different version'));
    expect(await importLegacyOpportunities(localStorage,key,'learner',submit,()=>true)).toEqual([
      {title:'Two',stage:'Preparing',reason:'Different version'}
    ]);
    expect(read()).toEqual({[b]:two});
    expect(submit).toHaveBeenCalledWith({...one,owner:'learner',revision:0,action:'import'});
    const retry=vi.fn().mockResolvedValue({saved:true});
    expect(await importLegacyOpportunities(localStorage,key,'learner',retry,()=>true)).toEqual([]);
    expect(localStorage.getItem(key)).toBeNull();
    expect(retry).toHaveBeenCalledTimes(1);
  });

  it('does not remove a newer local edit made while the network was pending',async()=>{
    put({[a]:one});
    const changed={...one,stage:'Completed'};
    await importLegacyOpportunities(localStorage,key,'learner',async()=>{put({[a]:changed,[b]:two});},()=>true);
    expect(read()).toEqual({[a]:changed,[b]:two});
  });

  it('does not read another learner store or acknowledge after a switch',async()=>{
    put({[a]:one});
    let current=true;
    const submit=vi.fn(async()=>{current=false;});
    await importLegacyOpportunities(localStorage,key,'other',submit,()=>true);
    expect(submit).not.toHaveBeenCalled();
    await importLegacyOpportunities(localStorage,key,'learner',submit,()=>current);
    expect(read()).toEqual({[a]:one});
  });

  it('keeps malformed data and mismatched URL records',async()=>{
    const submit=vi.fn();
    localStorage.setItem(key,'damaged');
    expect(await importLegacyOpportunities(localStorage,key,'learner',submit,()=>true)).toHaveLength(1);
    expect(localStorage.getItem(key)).toBe('damaged');
    put({[a]:two});
    expect(await importLegacyOpportunities(localStorage,key,'learner',submit,()=>true)).toHaveLength(1);
    expect(read()).toEqual({[a]:two});
    expect(submit).not.toHaveBeenCalled();
  });
});
