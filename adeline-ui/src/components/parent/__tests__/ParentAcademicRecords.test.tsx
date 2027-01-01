import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi, type Mock } from 'vitest';
import ParentAcademicRecords from '../ParentAcademicRecords';

const mocks = vi.hoisted(() => ({
  transcript: vi.fn(),
  portfolio: vi.fn(),
  generation: 0,
}));
vi.mock('@/lib/brain-client', () => ({
  downloadOfficialTranscript: mocks.transcript,
  downloadMasteryPortfolio: mocks.portfolio,
}));
vi.mock('@/lib/account-session', () => ({ accountGeneration: () => mocks.generation }));
vi.mock('@/components/transcript/OSRHEDashboard', () => ({
  OSRHEDashboard: ({ studentId }: { studentId: string }) => <div>Recorded progress for {studentId}</div>,
}));

let click: Mock<() => void>;
let restoreClick: () => void;
let create: ReturnType<typeof vi.fn>;
let revoke: ReturnType<typeof vi.fn>;
let createDescriptor: PropertyDescriptor | undefined;
let revokeDescriptor: PropertyDescriptor | undefined;
beforeEach(() => {
  mocks.transcript.mockReset();
  mocks.portfolio.mockReset();
  mocks.generation = 0;
  create = vi.fn(() => 'blob:synthetic-pdf');
  revoke = vi.fn();
  createDescriptor = Object.getOwnPropertyDescriptor(URL, 'createObjectURL');
  revokeDescriptor = Object.getOwnPropertyDescriptor(URL, 'revokeObjectURL');
  Object.defineProperty(URL, 'createObjectURL', { configurable: true, value: create });
  Object.defineProperty(URL, 'revokeObjectURL', { configurable: true, value: revoke });
  click = vi.fn(() => {});
  const spy = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => { click(); });
  restoreClick = () => spy.mockRestore();
});
afterEach(() => {
  cleanup();
  restoreClick();
  if (createDescriptor) Object.defineProperty(URL, 'createObjectURL', createDescriptor);
  else Reflect.deleteProperty(URL, 'createObjectURL');
  if (revokeDescriptor) Object.defineProperty(URL, 'revokeObjectURL', revokeDescriptor);
  else Reflect.deleteProperty(URL, 'revokeObjectURL');
});

describe('Parent academic records', () => {
  it('downloads only the explicitly selected learner through existing authenticated export endpoints', async () => {
    const blob = new Blob(['synthetic PDF'], { type: 'application/pdf' });
    mocks.transcript.mockResolvedValueOnce(blob);
    mocks.portfolio.mockResolvedValueOnce(blob);
    render(<ParentAcademicRecords studentId="owned-learner" />);
    expect(screen.getByText('Recorded progress for owned-learner')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Download official transcript' }));
    await waitFor(() => expect(click).toHaveBeenCalledTimes(1));
    expect(mocks.transcript).toHaveBeenCalledWith('owned-learner');
    fireEvent.click(screen.getByRole('button', { name: 'Download learning portfolio' }));
    await waitFor(() => expect(click).toHaveBeenCalledTimes(2));
    expect(mocks.portfolio).toHaveBeenCalledWith('owned-learner');
    expect(create).toHaveBeenCalledTimes(2);
    expect(revoke).toHaveBeenCalledTimes(2);
  });

  it('does not download or report success if access was denied; permits retry', async () => {
    mocks.transcript.mockRejectedValueOnce(new Error('403'));
    render(<ParentAcademicRecords studentId="owned-learner" />);
    fireEvent.click(screen.getByRole('button', { name: 'Download official transcript' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('could not be downloaded');
    expect(click).not.toHaveBeenCalled();
    expect(screen.getByRole('button', { name: 'Download official transcript' })).toBeEnabled();
  });

  it('ignores an export that completes after closing the selected learner', async () => {
    let complete!: (blob: Blob) => void;
    mocks.portfolio.mockReturnValueOnce(new Promise<Blob>(resolve => { complete = resolve; }));
    const view = render(<ParentAcademicRecords studentId="former-selection" />);
    fireEvent.click(screen.getByRole('button', { name: 'Download learning portfolio' }));
    view.unmount();
    render(<ParentAcademicRecords studentId="new-selection" />);
    await act(async () => { complete(new Blob(['synthetic'])); });
    expect(create).not.toHaveBeenCalled();
    expect(click).not.toHaveBeenCalled();
    expect(screen.getByText('Recorded progress for new-selection')).toBeInTheDocument();
  });

  it('does not download after the verified account generation changes', async () => {
    let complete!: (blob: Blob) => void;
    mocks.transcript.mockReturnValueOnce(new Promise<Blob>(resolve => { complete = resolve; }));
    render(<ParentAcademicRecords studentId="owned-learner" />);
    fireEvent.click(screen.getByRole('button', { name: 'Download official transcript' }));
    mocks.generation++;
    await act(async () => { complete(new Blob(['synthetic'])); });
    expect(create).not.toHaveBeenCalled();
    expect(click).not.toHaveBeenCalled();
  });
});
