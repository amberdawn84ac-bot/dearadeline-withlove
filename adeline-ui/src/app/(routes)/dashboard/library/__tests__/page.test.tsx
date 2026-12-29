import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { CurriculumLibrary } from '../page';
import { browseCurriculumLibrary, type LibraryPage } from '@/lib/curriculum-client';

vi.mock('@/lib/curriculum-client', () => ({ browseCurriculumLibrary: vi.fn() }));
vi.mock('@/lib/useStudent', () => ({ useStudent: () => ({ loading: false }) }));
vi.mock('@/components/nav/DashboardAccess', () => ({ DashboardAccess: () => null }));
vi.mock('@/lib/classroom-client', () => ({ TRACKS: { CREATION_SCIENCE: 'Science & Creation' } }));

const page: LibraryPage = {
  tracks:[{id:'CREATION_SCIENCE',title:'Science & Creation',count:2,chapters:[{title:'Energy',count:2}]}],
  catalog_count:2,match_count:2,page:1,page_size:24,items:[
    { id:'energy-a',title:'Energy transfer',description:'Explain energy transfer.',kind:'standard',
      track:'CREATION_SCIENCE',subject:'Science',chapter:'Energy',grade:5,grade_label:'Grade 5',
      review_status:'VERIFIED_IDENTITY',source_title:'Standards',source_url:'https://example.test',
      source_version:'2020',item_id:'library-a',saved_lesson:{item_id:'saved-a',phase:'ready'},
      progress:'demonstrated',missing_foundations:0 },
    { id:'energy-b',title:'Energy storage',description:'Explain energy storage.',kind:'standard',
      track:'CREATION_SCIENCE',subject:'Science',chapter:'Energy',grade:5,grade_label:'Grade 5',
      review_status:'VERIFIED_SUBSKILL',source_title:'Standards',source_url:'',source_version:'2020',
      item_id:'library-b',saved_lesson:null,progress:'not_started',missing_foundations:1 },
  ],
};
beforeEach(()=>{
  window.history.replaceState({}, '', '/dashboard/library');
  vi.mocked(browseCurriculumLibrary).mockReset().mockResolvedValue(page);
});
afterEach(cleanup);
describe('curriculum library',()=>{
  it('browses chapter and links saved and new lessons for the selected learner',async()=>{
    render(<CurriculumLibrary studentId="learner-one"/>);
    expect(screen.getByRole('link',{name:'Try the energy investigation'})).toHaveAttribute('href','/dashboard/lesson/reference-energy-ramp');
    expect(screen.getByRole('link',{name:'Explore electric circuits'})).toHaveAttribute('href','/dashboard/lesson/reference-electric-circuit');
    expect(screen.getByRole('link',{name:'Build equivalent fractions'})).toHaveAttribute('href','/dashboard/lesson/reference-fraction-equivalence');
    const subject=await screen.findByRole('button',{name:/Science & Creation/});
    expect(screen.queryByText('Energy transfer')).toBeNull();
    fireEvent.click(subject);
    fireEvent.click(screen.getByRole('button',{name:/Energy/}));
    const saved=await screen.findByRole('link',{name:'Open saved lesson'});
    expect(saved.getAttribute('href')).toBe('/dashboard/lesson/saved-a');
    expect(screen.getByRole('link',{name:'Plan a lesson'}).getAttribute('href')).toBe('/dashboard/lesson/library-b?target=energy-b');
    expect(screen.getByText(/1 verified prerequisite/)).toBeTruthy();
    expect(browseCurriculumLibrary).toHaveBeenLastCalledWith(expect.objectContaining({track:'CREATION_SCIENCE',chapter:'Energy'}),'learner-one');
    fireEvent.change(screen.getByLabelText('Learning level'),{target:{value:'5'}});
    await waitFor(()=>expect(browseCurriculumLibrary).toHaveBeenLastCalledWith(expect.objectContaining({grade:'5',page:1}),'learner-one'));
  });
  it('routes parent to explicit family-unit planning without learner progress',async()=>{
    render(<CurriculumLibrary/>);
    fireEvent.change(screen.getByLabelText('Search subjects and topics'),{target:{value:'energy'}});
    const links=await screen.findAllByRole('link',{name:'Plan a family unit'});
    expect(links[0].getAttribute('href')).toContain('/dashboard/explore?from_library=1');
    expect(links[0].getAttribute('href')).toContain('topic=Energy+transfer');
    expect(screen.queryByText('Demonstrated')).toBeNull();
    expect(browseCurriculumLibrary).toHaveBeenLastCalledWith(expect.objectContaining({q:'energy'}),undefined);
  });
});
