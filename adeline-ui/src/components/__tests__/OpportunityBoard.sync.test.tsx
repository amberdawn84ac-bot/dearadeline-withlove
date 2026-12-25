import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import OpportunityBoard from '../OpportunityBoard';

vi.mock('@/lib/supabase',()=>({supabase:{auth:{getSession:async()=>({data:{session:null}})}}}));

const item={id:'one',title:'Livestock show',url:'https://4-h.org/show',source:'4-H',scope:'STATE',
  category:'AGRICULTURE',location:'Oklahoma',grades:'6-12',description:'Youth livestock event.',
  deadline:null,verification_status:'DIRECTORY',parent_review_required:true};
const original={owner:'learner',item,revision:1,stage:'Saved',requirements:[],done:[],decision:'Unchecked',rules:''};
const profile=(plans:unknown[],owner='learner')=>[{owner,name:'Alex',grade:8,managed:true,leads:[],plans}];

describe('account board sync',()=>{
  beforeEach(()=>localStorage.clear());
  afterEach(()=>vi.unstubAllGlobals());

  it('uses the committed record and revision immediately, even without a list refresh',async()=>{
    const writes:Record<string,unknown>[]=[];
    const fetcher=vi.fn(async(_url:string,init:RequestInit)=>{
      if(init.method==='GET')return Response.json(profile([original]));
      const body=JSON.parse(String(init.body));
      writes.push(body);
      return Response.json({saved:true,plan:{...original,...body,revision:body.revision+1}});
    });
    vi.stubGlobal('fetch',fetcher);
    render(<OpportunityBoard family accountId="parent"/>);
    const stage=await screen.findByLabelText('Application stage');
    fireEvent.change(stage,{target:{value:'Preparing'}});
    fireEvent.click(screen.getByText('Save changes'));
    await screen.findByText('Saved to your account.');
    fireEvent.change(stage,{target:{value:'Parent review'}});
    fireEvent.click(screen.getByText('Save changes'));
    await waitFor(()=>expect(writes).toHaveLength(2));
    expect(writes.map(w=>w.revision)).toEqual([1,2]);
    expect(fetcher.mock.calls.every(([url])=>url.includes('expected_account=parent'))).toBe(true);
  });

  it('preserves dirty notes when a stale write conflicts and requires reviewing the saved version',async()=>{
    let current=original;
    const fetcher=vi.fn(async(_url:string,init:RequestInit)=>{
      if(init.method==='GET')return Response.json(profile([current]));
      current={...original,revision:2,rules:'Saved on another device'};
      return Response.json({detail:'This application changed on another device.'},{status:409});
    });
    vi.stubGlobal('fetch',fetcher);
    render(<OpportunityBoard family accountId="parent"/>);
    const notes=await screen.findByLabelText('Rules and source notes');
    fireEvent.change(notes,{target:{value:'Unsaved local notes'}});
    fireEvent.click(screen.getByText('Save changes'));
    await screen.findByText(/A newer version is available/);
    expect(notes).toHaveValue('Unsaved local notes');
    expect(screen.getByText('Save changes')).toBeDisabled();
    fireEvent.click(screen.getByText('Load saved version'));
    expect(notes).toHaveValue('Saved on another device');
    expect(screen.getByText('Save changes')).toBeEnabled();
  });

  it('does not show old household results when an active account changes mid-request',async()=>{
    let finish:(r:Response)=>void=()=>{};
    vi.stubGlobal('fetch',vi.fn(async(url:string)=>{
      if(url.includes('expected_account=first'))return new Promise<Response>(r=>{finish=r;});
      return Response.json(profile([],'other-learner'));
    }));
    const {rerender}=render(<OpportunityBoard family accountId="first"/>);
    await waitFor(()=>expect(fetch).toHaveBeenCalled());
    rerender(<OpportunityBoard family accountId="second"/>);
    await screen.findByText('Save a listing to plan deadlines, prerequisites and coursework.');
    finish(Response.json(profile([original])));
    await waitFor(()=>expect(screen.queryByText(/Livestock show/)).toBeNull());
  });
});
