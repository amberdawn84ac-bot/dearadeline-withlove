import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const mocks = vi.hoisted(() => ({
  reportActivity: vi.fn(),
  streamConversation: vi.fn(),
  getConversationHistory: vi.fn(),
}));

vi.mock('@/lib/brain-client', () => ({
  scaffold: vi.fn(),
  listProjects: vi.fn(),
  getProject: vi.fn(),
  reportActivity: mocks.reportActivity,
  streamConversation: mocks.streamConversation,
  getConversationHistory: mocks.getConversationHistory,
  uploadActivityEvidence: vi.fn(),
}));

vi.mock('@/hooks/useALUStream', () => ({
  useALUStream: () => ({
    components: {},
    componentOrder: [],
    remediations: {},
    statusMessage: null,
    triggerRemediation: vi.fn(),
  }),
}));

import { AdelineChatPanel } from '@/components/AdelineChatPanel';

describe('AdelineChatPanel teaching intent', () => {
  afterEach(() => vi.unstubAllGlobals());
  beforeEach(() => {
    vi.clearAllMocks();
    Element.prototype.scrollIntoView = vi.fn();
    mocks.getConversationHistory.mockResolvedValue({ messages: [], has_more: false });
    mocks.streamConversation.mockImplementation(async function* () {
      yield { type: 'text', delta: 'Cancer begins when changes in a cell disrupt its normal controls.' };
      yield { type: 'done' };
    });
  });

  it('sends the cancer request to the teaching conversation instead of activity reporting', async () => {
    render(<AdelineChatPanel studentId="student-1" gradeLevel="8" />);

    const input = screen.getByPlaceholderText('Ask Adeline or enter a topic…');
    await waitFor(() => expect(input).not.toBeDisabled());
    fireEvent.change(input, {
      target: { value: 'I want to learn about cancer. I read six kids have got Ewing sarcoma in Ladera Ranch.' },
    });
    fireEvent.keyDown(input, { key: 'Enter', code: 'Enter' });

    await waitFor(() => expect(mocks.streamConversation).toHaveBeenCalledOnce());
    expect(mocks.reportActivity).not.toHaveBeenCalled();
    expect(await screen.findByText(/Cancer begins when changes in a cell/)).toBeInTheDocument();
  });

  it('shows authorization errors instead of an empty Adeline bubble', async () => {
    mocks.streamConversation.mockImplementation(async function* () {
      yield { type: 'error', message: 'Your learner session could not be authorized.' };
    });
    render(<AdelineChatPanel studentId="student-1" gradeLevel="8" />);
    const input = screen.getByPlaceholderText('Ask Adeline or enter a topic…');
    await waitFor(() => expect(input).not.toBeDisabled());
    fireEvent.change(input, { target: { value: 'What is matter?' } });
    fireEvent.keyDown(input, { key: 'Enter', code: 'Enter' });
    expect(await screen.findByText('Your learner session could not be authorized.')).toBeInTheDocument();
  });

  it('shows interrupted connections instead of leaving a spinner forever', async () => {
    mocks.streamConversation.mockImplementation(async function* () {});
    render(<AdelineChatPanel studentId="student-1" gradeLevel="8" />);
    const input = screen.getByPlaceholderText('Ask Adeline or enter a topic…');
    await waitFor(() => expect(input).not.toBeDisabled());
    fireEvent.change(input, { target: { value: 'What is matter?' } });
    fireEvent.keyDown(input, { key: 'Enter', code: 'Enter' });
    expect(await screen.findByText(/connection ended before an answer arrived/)).toBeInTheDocument();
  });

  it('loads saved student conversation and switches accounts without leaking messages', async () => {
    mocks.getConversationHistory.mockImplementation(async (studentId: string) => ({
      messages: [{ id: '1', role: 'user', content: `Saved question for ${studentId}`, created_at: null }],
      has_more: false,
    }));
    const { rerender, unmount } = render(<AdelineChatPanel studentId="student-1" gradeLevel="8" />);
    expect(await screen.findByText('Saved question for student-1')).toBeInTheDocument();
    rerender(<AdelineChatPanel studentId="student-2" gradeLevel="8" />);
    expect(screen.queryByText('Saved question for student-1')).not.toBeInTheDocument();
    expect(await screen.findByText('Saved question for student-2')).toBeInTheDocument();
    unmount();
    render(<AdelineChatPanel studentId="student-1" gradeLevel="8" />);
    expect(await screen.findByText('Saved question for student-1')).toBeInTheDocument();
  });

  it('does not silently present unsaved streamed work as saved', async () => {
    mocks.streamConversation.mockImplementation(async function* () {
      yield { type: 'text', delta: 'An answer that could not be persisted.' };
      yield { type: 'done', saved: false };
    });
    render(<AdelineChatPanel studentId="student-1" gradeLevel="8" />);
    const input = screen.getByPlaceholderText('Ask Adeline or enter a topic…');
    await waitFor(() => expect(input).not.toBeDisabled());
    fireEvent.change(input, { target: { value: 'What is matter?' } });
    fireEvent.keyDown(input, { key: 'Enter', code: 'Enter' });
    expect(await screen.findByText(/conversation could not be saved/)).toBeInTheDocument();
  });

  it('reopens a generated resource alongside its saved conversation', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        title: 'Forensic scientist', version: 2, current_block_index: 0, total_blocks: 1, status: 'active',
        current_block: { block_type: 'NARRATIVE', title: 'Observe', content: 'Look at the evidence.' },
        messages: [{ role: 'assistant', content: 'Let’s separate facts from conclusions.', resource_block: {
          block_type: 'NARRATIVE', title: 'What does the print show?',
          content: 'A muddy print is visible. What would test the garden claim?',
          metadata: { instructional_resource: true },
        } }],
      }),
    }));
    render(<AdelineChatPanel studentId="student-1" gradeLevel="8" spacePlanItemId="unit-1" />);
    expect(await screen.findByText(/What does the print show\?/)).toBeInTheDocument();
    expect(screen.getByText(/What would test the garden claim/)).toBeInTheDocument();
    expect(screen.getByText(/Let’s separate facts/)).toBeInTheDocument();
  });
  it('retries a saved question on a new device without adding a duplicate learner bubble', async () => {
    const key = 'saved-question-123';
    mocks.getConversationHistory.mockResolvedValue({
      messages: [{ id: '12', role: 'user', content: 'Why does water evaporate?', created_at: null,
        submission_key: key, pending: true }], has_more: false,
    });
    mocks.streamConversation.mockImplementation(async function* () {
      yield { type: 'accepted', submissionKey: key, questionId: '12' };
      yield { type: 'text', delta: 'Water molecules move.' };
      yield { type: 'done', saved: true, answerId: '13' };
    });
    render(<AdelineChatPanel studentId="student-1" gradeLevel="6" />);
    fireEvent.click(await screen.findByRole('button', { name: 'Retry unanswered question' }));
    expect(await screen.findByText('Water molecules move.')).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Retry unanswered question' })).toBeNull());
    expect(screen.getAllByText('Why does water evaporate?')).toHaveLength(1);
    expect(mocks.streamConversation).toHaveBeenCalledWith(expect.objectContaining({
      studentId: 'student-1', message: 'Why does water evaporate?', submissionKey: key,
    }));
  });

  it('keeps an unconfirmed request and retries the identical submission key', async () => {
    mocks.streamConversation.mockImplementationOnce(async function* () {
      yield { type: 'error', message: 'The connection failed.' };
    }).mockImplementationOnce(async function* (params: { submissionKey: string }) {
      yield { type: 'accepted', submissionKey: params.submissionKey, questionId: '24' };
      yield { type: 'text', delta: 'The recovered answer.' };
      yield { type: 'done', saved: true, answerId: '25' };
    });
    render(<AdelineChatPanel studentId="student-1" gradeLevel="6" />);
    const input = screen.getByPlaceholderText('Ask Adeline or enter a topic…');
    await waitFor(() => expect(input).not.toBeDisabled());
    fireEvent.change(input, { target: { value: 'What is friction?' } });
    fireEvent.keyDown(input, { key: 'Enter', code: 'Enter' });
    fireEvent.click(await screen.findByRole('button', { name: 'Retry saving this question' }));
    expect(await screen.findByText('The recovered answer.')).toBeInTheDocument();
    expect(mocks.streamConversation.mock.calls[0][0].submissionKey).toBe(mocks.streamConversation.mock.calls[1][0].submissionKey);
    expect(screen.getAllByText('What is friction?')).toHaveLength(1);
    expect(screen.queryByText('The connection failed.')).toBeNull();
  });

  it('restores interactive display segments without reconstructing them from text', async () => {
    mocks.getConversationHistory.mockResolvedValue({
      messages: [{ id: '7', role: 'adeline', content: 'Internal context, not display text', created_at: null,
        segments: [{ type: 'text', content: 'Visible saved lesson' },
          { type: 'block', data: { block_type: 'NARRATIVE', title: 'Saved teaching card', content: 'Water flows downhill.' } }] }],
      has_more: false,
    });
    render(<AdelineChatPanel studentId="student-1" gradeLevel="6" />);
    expect(await screen.findByText('Visible saved lesson')).toBeInTheDocument();
    expect(await screen.findByText('Water flows downhill.')).toBeInTheDocument();
    expect(screen.queryByText('Internal context, not display text')).toBeNull();
  });

});
