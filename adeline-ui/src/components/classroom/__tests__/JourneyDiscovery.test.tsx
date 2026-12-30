import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import JourneyDiscovery from '../JourneyDiscovery';
const { makeUnit, getActiveAccount } = vi.hoisted(()=>({makeUnit:vi.fn(),getActiveAccount:vi.fn()}));
vi.mock('../UnitBuilder',()=>({makeUnit}));
vi.mock('@/lib/account-session',()=>({getActiveAccount}));
vi.mock('@/lib/classroom-client',()=>({TRACKS:{CREATION_SCIENCE:'Science & Creation'}}));
describe('journey discovery',()=>{
  beforeEach(()=>{makeUnit.mockReset();getActiveAccount.mockReturnValue({id:'student',role:'STUDENT'});});
  it('uses the active learner level and selected pace, and displays a recoverable provider error',async()=>{
    makeUnit.mockRejectedValueOnce(new Error('Mapping temporarily unavailable'));
    render(<JourneyDiscovery studentId="student" grade="6" interests={['Horses']}/>);
    fireEvent.change(screen.getByLabelText('A question, topic, project or dream'),{target:{value:'How do horses communicate?'}});
    fireEvent.change(screen.getByLabelText('How far do you want to go?'),{target:{value:'One week'}});
    fireEvent.click(screen.getByRole('button',{name:'Build my learning journey'}));
    await waitFor(()=>expect(makeUnit).toHaveBeenCalledWith(expect.objectContaining({topic:'How do horses communicate?',level:'6',targets:[]}),expect.stringMatching(/^new-/),false,{depth:'One week',studentId:'student'}));
    expect(await screen.findByRole('alert')).toHaveTextContent('Mapping temporarily unavailable');
    expect(screen.getByRole('button',{name:'Build my learning journey'})).toBeEnabled();
  });
  it('refuses a changed learner session before attempting generation',async()=>{
    getActiveAccount.mockReturnValue({id:'other',role:'STUDENT'});
    render(<JourneyDiscovery studentId="student" grade="1"/>);
    fireEvent.change(screen.getByLabelText('A question, topic, project or dream'),{target:{value:'Energy'}});
    fireEvent.click(screen.getByRole('button',{name:'Build my learning journey'}));
    expect(await screen.findByRole('alert')).toHaveTextContent('session changed');
    expect(makeUnit).not.toHaveBeenCalled();
  });
});
