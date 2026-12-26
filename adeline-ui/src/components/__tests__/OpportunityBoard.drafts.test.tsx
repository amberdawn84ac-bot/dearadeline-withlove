import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('@/lib/supabase',()=>({supabase:{auth:{getSession:async()=>({data:{session:{access_token:'synthetic'}}})}}}));
import OpportunityBoard from '@/components/OpportunityBoard';

const item={id:'listing',title:'Portfolio program',url:'https://4-h.org/activities',source:'4-H',scope:'STATE',
  category:'AGRICULTURE',location:'Oklahoma',grades:'8',description:'Prepare a portfolio',verification_status:'DIRECTORY',parent_review_required:true};
const original={owner:'student-a',item,revision:1,stage:'Saved',decision:'Unchecked',requirements:[],done:[]};
const blank={stage:'Saved',due:null,age:null,min_age:null,min_grade:null,max_grade:null,rules:'',
  decision:'Unchecked',venue:'',skills:'',done:[],project:false,evidence:''};
const record=(rules:string,revision=1)=>({link:item.url,revision,base_revision:1,fields:{...blank,rules},item});
const response=(body:unknown,status=200)=>new Response(JSON.stringify(body),{status,headers:{'Content-Type':'application/json'}});

describe('OpportunityBoard private drafts',()=>{
  let plan:typeof original;
  let draft:ReturnType<typeof record>|null;
  let fail=false;
  const fetcher=vi.fn();
  beforeEach(()=>{
    plan=structuredClone(original);draft=null;fail=false;fetcher.mockReset();
    fetcher.mockImplementation(async (url:string,init?:RequestInit)=>{
      const account=new URL(url,'https://test.invalid').searchParams.get('expected_account');
      if(init?.method==='POST'){
        const body=JSON.parse(String(init.body));
        if(url.includes('/board/draft')){
          if(fail)return response({detail:'Connection unavailable'},503);
          if(body.revision!==(draft?.revision||0))return response({detail:'Newer draft'},409);
          draft={...body,revision:body.revision+1,item:body.fields?item:null};
          return response(draft);
        }
        plan={...plan,...body,revision:plan.revision+1};
        draft={...record('',(draft?.revision||0)+1),fields:null,item:null} as unknown as ReturnType<typeof record>;
        return response({plan,draft});
      }
      return response(account==='parent-a'?[{owner:original.owner,name:'Student A',grade:8,managed:true,
        leads:[],plans:[plan],drafts:draft?[draft]:[]}]:[{owner:'student-b',name:'Student B',grade:6,managed:true,leads:[],plans:[],drafts:[]}]);
    });
    vi.stubGlobal('fetch',fetcher);
    vi.spyOn(window,'confirm').mockReturnValue(true);
  });
  afterEach(()=>{vi.unstubAllGlobals();vi.restoreAllMocks();});

  async function open(){
    const summary=await screen.findByText('Student A · Portfolio program');
    fireEvent.click(summary);
    return screen.getByLabelText('Rules and source notes');
  }

  it('debounces private notes, keeps exact raw prerequisite text and restores them on reopen before official save',async()=>{
    const view=render(<OpportunityBoard accountId="parent-a" family/>);
    const rules=await open();
    fireEvent.change(rules,{target:{value:'Still checking residency'}});
    fireEvent.change(screen.getByLabelText('Prerequisites · one per line'),{target:{value:'  Prepare portfolio\n\n  Ask for a reference\n'}});
    expect(screen.getByText('Save changes')).toBeDisabled();
    await screen.findByText('Private draft saved to your account. Not submitted.');
    expect(plan.revision).toBe(1);
    expect(draft?.fields.skills).toBe('  Prepare portfolio\n\n  Ask for a reference\n');
    view.unmount();
    render(<OpportunityBoard accountId="parent-a" family/>);
    expect(await open()).toHaveValue('Still checking residency');
    expect(screen.getByLabelText('Prerequisites · one per line')).toHaveValue('  Prepare portfolio\n\n  Ask for a reference\n');
    await waitFor(()=>expect(screen.getByText('Save changes')).not.toBeDisabled());
    fireEvent.click(screen.getByText('Save changes'));
    await screen.findByText('Saved to your account.');
    expect(plan.revision).toBe(2);
    expect(draft?.fields).toBeNull();
  });

  it('keeps failed local input and requires explicit resolution of a newer device draft',async()=>{
    render(<OpportunityBoard accountId="parent-a" family/>);
    const rules=await open();
    fail=true;
    fireEvent.change(rules,{target:{value:'My unfinished notes'}});
    await screen.findByText(/Connection unavailable/);
    expect(rules).toHaveValue('My unfinished notes');
    expect(screen.getByText('Save changes')).toBeDisabled();
    fail=false;draft=record('Other device notes');
    fireEvent.click(screen.getByText('Refresh',{selector:'button'}));
    await screen.findByText(/Another device changed your private draft/);
    expect(rules).toHaveValue('My unfinished notes');
    fireEvent.click(screen.getByText('Keep my notes instead'));
    await screen.findByText('Private draft saved to your account. Not submitted.');
    expect(draft?.fields.rules).toBe('My unfinished notes');
    expect(draft?.revision).toBe(2);
    expect(plan.revision).toBe(1);
  });

  it('does not transfer a saved draft to a different signed-in account',async()=>{
    draft=record('Private first household notes');
    const view=render(<OpportunityBoard accountId="parent-a" family/>);
    expect(await open()).toHaveValue('Private first household notes');
    view.rerender(<OpportunityBoard accountId="parent-b" family/>);
    await screen.findByText('Save a listing to plan deadlines, prerequisites and coursework.');
    expect(screen.queryByDisplayValue('Private first household notes')).not.toBeInTheDocument();
    expect(screen.queryByText('Student A · Portfolio program')).not.toBeInTheDocument();
  });
});
