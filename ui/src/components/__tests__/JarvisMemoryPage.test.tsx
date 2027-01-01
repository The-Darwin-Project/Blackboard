// BlackBoard/ui/src/components/__tests__/JarvisMemoryPage.test.tsx
// @ai-rules:
// 1. [Constraint]: Verifies query error/Retry, partial loading, filter-scoped error banners, scopedKey isolation, and dismiss Cancel/Confirm guards.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import JarvisMemoryPage from '../JarvisMemoryPage';

const mockGetHandoffs = vi.fn();
const mockGetProposals = vi.fn();
const mockDismissProposals = vi.fn();

vi.mock('../../contexts/WebSocketContext', () => ({
  useWSMessage: vi.fn(),
  useWSReconnect: vi.fn(),
}));

vi.mock('../../contexts/WorkspaceScopeContext', () => ({
  useWorkspaceScope: () => ({ queryScopeKey: 'team:alpha' }),
}));

vi.mock('../../api/client', () => ({
  getHandoffReports: (...a: unknown[]) => mockGetHandoffs(...a),
  getProposals: (...a: unknown[]) => mockGetProposals(...a),
  dismissProposals: (...a: unknown[]) => mockDismissProposals(...a),
}));

const PROPOSAL = {
  timestamp: 1700000100,
  title: 'Improve retry guidance',
  description: 'Add backoff hints',
  severity: 'would_improve',
  event_id: 'evt-42',
};

function renderPage() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const result = render(<QueryClientProvider client={qc}><JarvisMemoryPage /></QueryClientProvider>);
  return { qc, ...result };
}

describe('JarvisMemoryPage', () => {
  beforeEach(() => {
    localStorage.clear();
    mockGetHandoffs.mockReset(); mockGetProposals.mockReset(); mockDismissProposals.mockReset();
  });
  afterEach(() => { cleanup(); localStorage.clear(); vi.clearAllMocks(); });

  it('isolates failing source from healthy source and preserves cached data on refetch error', async () => {
    mockGetHandoffs.mockRejectedValueOnce(new Error('handoff down'));
    mockGetProposals.mockResolvedValue([PROPOSAL]);
    const { qc } = renderPage();
    await screen.findByText('Improve retry guidance');
    expect(screen.getByRole('alert').textContent).toContain('Failed to load handoff reports.');
    mockGetHandoffs.mockResolvedValueOnce([{ timestamp: 1700000200, report: 'Recovered handoff' }]);
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    await screen.findByText('Recovered handoff');
    expect(screen.getByText('Improve retry guidance')).toBeTruthy();
    const keys = qc.getQueryCache().getAll().map(q => q.queryKey);
    expect(keys).toContainEqual(['jarvis-handoff-reports', 'team:alpha']);
    expect(keys).toContainEqual(['jarvis-proposals', 'team:alpha']);
    mockGetHandoffs.mockRejectedValueOnce(new Error('refetch down'));
    await qc.refetchQueries({ queryKey: ['jarvis-handoff-reports', 'team:alpha'] });
    await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('Failed to refresh handoff reports.'));
    expect(screen.getByText('Recovered handoff')).toBeTruthy();
  });

  it('handles duplicate-timestamp entries safely and guards dismiss Cancel/Confirm', async () => {
    mockGetHandoffs.mockResolvedValue([{ timestamp: 1700000100, report: 'Handoff note' }]);
    mockGetProposals.mockResolvedValue([PROPOSAL, { ...PROPOSAL, title: 'Second proposal' }]);
    let resolveDismiss: ((v: unknown) => void) | undefined;
    mockDismissProposals.mockImplementation(() => new Promise(res => { resolveDismiss = res; }));
    renderPage();

    await screen.findByText('Improve retry guidance');
    expect(screen.getByText('Second proposal')).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: 'Dismiss proposal Improve retry guidance' }));
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(screen.queryByRole('dialog')).toBeNull();

    fireEvent.click(screen.getByRole('button', { name: 'Dismiss proposal Improve retry guidance' }));
    const confirm = screen.getByRole('button', { name: 'Dismiss' });
    fireEvent.click(confirm);
    fireEvent.click(confirm);
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    await waitFor(() => expect(mockDismissProposals).toHaveBeenCalledTimes(1));
    expect(screen.getByRole('dialog')).toBeTruthy();

    resolveDismiss?.({});
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  });

  it('renders full-failure ErrorState when both sources fail and retries both', async () => {
    mockGetHandoffs.mockRejectedValueOnce(new Error('handoff boom'));
    mockGetProposals.mockRejectedValueOnce(new Error('proposals boom'));
    renderPage();

    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('Failed to load JARVIS memory.');
      expect(screen.getByRole('alert').textContent).toContain('handoff boom');
    });

    mockGetHandoffs.mockResolvedValueOnce([{ timestamp: 1700000200, report: 'Recovered handoff' }]);
    mockGetProposals.mockResolvedValueOnce([PROPOSAL]);
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));

    await screen.findByText('Recovered handoff');
    expect(screen.getByText('Improve retry guidance')).toBeTruthy();
  });

  it('shows proposals error banner and preserves cached proposals on refetch error', async () => {
    mockGetHandoffs.mockResolvedValue([{ timestamp: 1700000200, report: 'Healthy handoff' }]);
    mockGetProposals.mockRejectedValueOnce(new Error('proposals down'));
    const { qc } = renderPage();

    await screen.findByText('Healthy handoff');
    expect(screen.getByRole('alert').textContent).toContain('Failed to load proposals.');

    mockGetProposals.mockResolvedValueOnce([PROPOSAL]);
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    await screen.findByText('Improve retry guidance');

    mockGetProposals.mockRejectedValueOnce(new Error('proposals refetch down'));
    await qc.refetchQueries({ queryKey: ['jarvis-proposals', 'team:alpha'] });
    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('Failed to refresh proposals.');
    });
    expect(screen.getByText('Improve retry guidance')).toBeTruthy();
  });

  it('shows compact loading indicator when one source errors while the other is still loading', async () => {
    let resolveProposals: ((v: unknown) => void) | undefined;
    mockGetHandoffs.mockRejectedValueOnce(new Error('handoff down'));
    mockGetProposals.mockImplementation(() => new Promise(res => { resolveProposals = res; }));
    renderPage();

    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('Failed to load handoff reports.');
    });
    expect(screen.getByRole('status', { name: 'Loading remaining JARVIS memory…' })).toBeInTheDocument();

    resolveProposals?.([PROPOSAL]);
    await screen.findByText('Improve retry guidance');
    expect(screen.queryByRole('status', { name: 'Loading remaining JARVIS memory…' })).not.toBeInTheDocument();
  });

  it('scopes visible error banners and error detail strictly to the active filter source', async () => {
    mockGetHandoffs.mockRejectedValue(new Error('handoff secret error'));
    mockGetProposals.mockRejectedValue(new Error('proposals visible error'));
    renderPage();

    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('Failed to load JARVIS memory.');
    });

    fireEvent.click(screen.getByRole('tab', { name: /Proposals/ }));
    await waitFor(() => {
      const alertText = screen.getByRole('alert').textContent ?? '';
      expect(alertText).toContain('proposals visible error');
      expect(alertText).not.toContain('handoff secret error');
    });

    fireEvent.click(screen.getByRole('tab', { name: /Handoffs/ }));
    await waitFor(() => {
      const alertText = screen.getByRole('alert').textContent ?? '';
      expect(alertText).toContain('handoff secret error');
      expect(alertText).not.toContain('proposals visible error');
    });
  });
});
