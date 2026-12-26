import { afterEach, describe, expect, it, vi } from 'vitest';
const staleParent = vi.hoisted(() => vi.fn(async () => ({data:{session:{access_token:'stale-parent-token'}}})));
vi.mock('../supabase', () => ({supabase:{auth:{getSession:staleParent}}}));
vi.mock('../brain-client', () => ({clearStudentDataCaches:vi.fn()}));
import { getClassroom, submitClassroomResponse, talkToClassroom, listSavedClassroomWork } from '../classroom-client';

describe('classroom active dashboard identity', () => {
  afterEach(() => {vi.unstubAllGlobals();vi.clearAllMocks();});
  it('never substitutes a cached parent bearer for the learner cookie', async () => {
    const fetcher=vi.fn(async (_url:string,_init:RequestInit) => Response.json({saved:true}));
    vi.stubGlobal('fetch',fetcher);
    await getClassroom('learner','lesson');
    await submitClassroomResponse('learner','lesson','scene','My own work','student-key');
    await talkToClassroom('learner','lesson','scene','My question','question-key');
    expect(staleParent).not.toHaveBeenCalled();
    expect(fetcher).toHaveBeenCalledTimes(3);
    for(const [url,init] of fetcher.mock.calls){
      expect(url).toContain('/brain/classroom/learner/lesson');
      expect(init.credentials).toBe('include');
      expect(new Headers(init.headers).has('Authorization')).toBe(false);
    }
  });
  it('does not claim another learner’s records were loaded after an access denial', async () => {
    vi.stubGlobal('fetch',vi.fn(async()=>Response.json({detail:'Student access required.'},{status:403})));
    await expect(listSavedClassroomWork('other-learner')).rejects.toThrow('Student access required.');
  });
});
