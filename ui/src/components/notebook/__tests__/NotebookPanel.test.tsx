// BlackBoard/ui/src/components/notebook/__tests__/NotebookPanel.test.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; covers NotebookPanel patch error reset and delete dialog Cancel/confirm/busy guards.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import NotebookPanel from '../NotebookPanel';

const mockGetNotebook = vi.fn();
const mockUpdateNote = vi.fn();
const mockDeleteNote = vi.fn();

vi.mock('../../../api/client', () => ({
  getNotebook: (...a: unknown[]) => mockGetNotebook(...a),
  updateNote: (...a: unknown[]) => mockUpdateNote(...a),
  deleteNote: (...a: unknown[]) => mockDeleteNote(...a),
}));

const NOTE = {
  note_id: 'note-1',
  event_id: 'evt-12345678',
  category: 'convention',
  content: 'Initial note text',
  timestamp: '2026-12-31T10:00:00Z',
};

function renderPanel() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}><NotebookPanel /></QueryClientProvider>);
}

describe('NotebookPanel guards and error resets', () => {
  beforeEach(() => {
    localStorage.clear();
    mockGetNotebook.mockResolvedValue({ notes: [NOTE] });
    mockUpdateNote.mockReset();
    mockDeleteNote.mockReset();
  });

  afterEach(() => {
    cleanup();
    localStorage.clear();
    vi.clearAllMocks();
  });

  it('resets patch error when cancelling edit (X or Escape) or restarting edit', async () => {
    mockUpdateNote.mockRejectedValueOnce(new Error('patch boom'));
    renderPanel();
    await screen.findByText('Initial note text');

    fireEvent.click(screen.getByRole('button', { name: 'Edit field note' }));
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'Updated' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save note' }));
    await screen.findByRole('alert');

    fireEvent.click(screen.getByRole('button', { name: 'Cancel edit' }));
    fireEvent.click(screen.getByRole('button', { name: 'Edit field note' }));
    expect(screen.queryByRole('alert')).toBeNull();

    mockUpdateNote.mockRejectedValueOnce(new Error('patch boom 2'));
    fireEvent.click(screen.getByRole('button', { name: 'Save note' }));
    await screen.findByRole('alert');
    fireEvent.keyDown(screen.getByRole('textbox'), { key: 'Escape' });
    fireEvent.click(screen.getByRole('button', { name: 'Edit field note' }));
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('guards delete Cancel while pending, fires single DELETE on double-click, and closes on success', async () => {
    let resolveDel: ((v: unknown) => void) | undefined;
    mockDeleteNote.mockImplementation(() => new Promise(res => { resolveDel = res; }));
    renderPanel();
    await screen.findByText('Initial note text');

    fireEvent.click(screen.getByRole('button', { name: 'Dismiss field note' }));
    const cancel = screen.getByRole('button', { name: 'Cancel' });
    fireEvent.click(cancel);
    expect(screen.queryByRole('dialog')).toBeNull();

    fireEvent.click(screen.getByRole('button', { name: 'Dismiss field note' }));
    const confirm = screen.getByRole('button', { name: 'Dismiss' });
    fireEvent.click(confirm);
    fireEvent.click(confirm);
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    await waitFor(() => expect(mockDeleteNote).toHaveBeenCalledTimes(1));
    expect(screen.getByRole('dialog')).toBeTruthy();

    resolveDel?.({});
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  });
});
