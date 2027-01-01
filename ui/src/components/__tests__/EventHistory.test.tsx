// BlackBoard/ui/src/components/__tests__/EventHistory.test.tsx
// @ai-rules:
// 1. [Constraint]: Tests query-param sync (/reports?id=<id> <-> /reports), cached refetch error banners, scopedKey isolation, clearFilters, and storage/color guards.
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter, Route, Routes, useLocation, useNavigate } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { ReportFull, ReportMeta, ReportSearchResponse } from '../../api/types';
import EventHistory from '../EventHistory';

const mockSearchReports = vi.fn();
const mockGetReport = vi.fn();
const mockUseWorkspaceScope = vi.fn();

vi.mock('../../api/client', () => ({
  searchReports: (...args: unknown[]) => mockSearchReports(...args),
  getReport: (...args: unknown[]) => mockGetReport(...args),
}));

vi.mock('../../contexts/WorkspaceScopeContext', () => ({
  useWorkspaceScope: () => mockUseWorkspaceScope(),
}));

vi.mock('../ReportContent', () => ({
  default: ({ report }: { report: ReportFull }) => (
    <div data-testid="report-content">{report.event_id}: {report.markdown}</div>
  ),
}));

vi.mock('../ReportToolbar', () => ({
  default: ({ eventId }: { eventId: string }) => (
    <div data-testid="report-toolbar">{eventId}</div>
  ),
}));

function makeMeta(id: string, overrides: Partial<ReportMeta> = {}): ReportMeta {
  return {
    event_id: id,
    service: `svc-${id}`,
    source: 'aligner',
    domain: 'complicated',
    severity: 'warning',
    reason: `Reason for ${id}`,
    closed_at: '2026-06-15T10:00:00Z',
    turns: 3,
    ...overrides,
  };
}

function makeFull(id: string): ReportFull {
  return {
    ...makeMeta(id),
    markdown: `# Report ${id}`,
  };
}

function LocationProbe() {
  const loc = useLocation();
  const navigate = useNavigate();
  return (
    <div>
      <div data-testid="location">{`${loc.pathname}${loc.search}`}</div>
      <button type="button" onClick={() => navigate('/reports?id=evt-a')}>Go evt-a</button>
      <button type="button" onClick={() => navigate('/reports?id=evt-b')}>Go evt-b</button>
      <button type="button" onClick={() => navigate('/reports')}>Go list</button>
    </div>
  );
}

function renderHistory(initialEntries: string[] = ['/reports'], qc?: QueryClient) {
  const client = qc ?? new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const utils = render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={initialEntries}>
        <LocationProbe />
        <Routes>
          <Route path="/reports" element={<EventHistory />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return { ...utils, client };
}

describe('EventHistory', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    Element.prototype.scrollIntoView = vi.fn();
    mockUseWorkspaceScope.mockReturnValue({ queryScopeKey: 'team:alpha' });
    mockSearchReports.mockResolvedValue({
      items: [
        makeMeta('evt-a'),
        makeMeta('evt-b', { domain: '__proto__', severity: 'constructor' }),
      ],
      has_more: false,
      next_cursor: null,
    } satisfies ReportSearchResponse);
    mockGetReport.mockImplementation(async (id: string) => makeFull(id));
  });

  afterEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it('syncs /reports?id=evt-a -> /reports?id=evt-b -> /reports while preserving filters', async () => {
    renderHistory(['/reports?id=evt-a&service=svc-evt-a']);

    await waitFor(() => {
      expect(screen.getByTestId('report-content').textContent).toContain('evt-a');
    });
    expect(screen.getByTestId('location').textContent).toBe('/reports?service=svc-evt-a&id=evt-a');

    // Selecting another card updates ?id= while preserving filter params.
    fireEvent.click(screen.getByRole('button', { name: /svc-evt-b/ }));
    await waitFor(() => {
      expect(screen.getByTestId('report-content').textContent).toContain('evt-b');
    });
    expect(screen.getByTestId('location').textContent).toBe('/reports?service=svc-evt-a&id=evt-b');

    // External navigation switches to a different report via ?id=.
    fireEvent.click(screen.getByRole('button', { name: 'Go evt-a' }));
    await waitFor(() => {
      expect(screen.getByTestId('report-content').textContent).toContain('evt-a');
    });
    expect(screen.getByTestId('location').textContent).toBe('/reports?service=svc-evt-a&id=evt-a');

    // Closing detail clears ?id= while preserving filter params.
    fireEvent.click(screen.getByRole('button', { name: 'Back to full list' }));
    await waitFor(() => {
      expect(screen.getByTestId('location').textContent).toBe('/reports?service=svc-evt-a');
    });
    expect(screen.queryByTestId('report-content')).not.toBeInTheDocument();

    // Navigating externally back to /reports keeps list open.
    fireEvent.click(screen.getByRole('button', { name: 'Go list' }));
    await waitFor(() => {
      expect(screen.queryByTestId('report-content')).not.toBeInTheDocument();
    });
  });

  it('keeps cached report and list visible with non-blocking refresh banner on refetch error', async () => {
    const { client } = renderHistory(['/reports?id=evt-a']);
    await waitFor(() => {
      expect(screen.getByTestId('report-content').textContent).toContain('evt-a');
    });

    mockGetReport.mockRejectedValueOnce(new Error('refetch down'));
    await client.refetchQueries({ queryKey: ['report', 'evt-a', 'team:alpha'] });
    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('Failed to refresh report.');
    });
    expect(screen.getByTestId('report-content').textContent).toContain('evt-a');
    const reportCallsBeforeRetry = mockGetReport.mock.calls.length;
    fireEvent.click(within(screen.getByRole('alert')).getByRole('button', { name: 'Retry' }));
    await waitFor(() => {
      expect(mockGetReport).toHaveBeenCalledTimes(reportCallsBeforeRetry + 1);
      expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: 'Back to full list' }));
    await waitFor(() => {
      expect(within(screen.getByRole('table')).getByText('svc-evt-a')).toBeInTheDocument();
    });
    mockSearchReports.mockRejectedValueOnce(new Error('list refetch down'));
    await client.refetchQueries({ predicate: (q) => q.queryKey[0] === 'reportSearch' });
    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('Failed to refresh events.');
    });
    expect(within(screen.getByRole('table')).getByText('svc-evt-a')).toBeInTheDocument();
    const searchCallsBeforeRetry = mockSearchReports.mock.calls.length;
    fireEvent.click(within(screen.getByRole('alert')).getByRole('button', { name: 'Retry' }));
    await waitFor(() => {
      expect(mockSearchReports).toHaveBeenCalledTimes(searchCallsBeforeRetry + 1);
      expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    });
  });

  it('renders list error state with Retry and report detail error state with Retry', async () => {
    mockSearchReports
      .mockRejectedValueOnce(new Error('list down'))
      .mockResolvedValueOnce({ items: [makeMeta('evt-a')], has_more: false, next_cursor: null });

    renderHistory(['/reports']);
    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('Failed to load events.');
    });
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    await waitFor(() => {
      expect(within(screen.getByRole('table')).getByText('svc-evt-a')).toBeInTheDocument();
    });

    mockGetReport
      .mockRejectedValueOnce(new Error('report down'))
      .mockResolvedValueOnce(makeFull('evt-a'));

    fireEvent.click(within(screen.getByRole('table')).getByText('svc-evt-a'));
    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('Failed to load report.');
    });
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    await waitFor(() => {
      expect(screen.getByTestId('report-content').textContent).toContain('evt-a');
    });
  });

  it('isolates cached report and search queries via scopedKey when queryScopeKey changes', async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const { rerender } = renderHistory(['/reports?id=evt-a'], qc);

    await waitFor(() => {
      expect(mockGetReport).toHaveBeenCalledTimes(1);
    });

    mockUseWorkspaceScope.mockReturnValue({ queryScopeKey: 'team:beta' });
    rerender(
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={['/reports?id=evt-a']}>
          <LocationProbe />
          <Routes>
            <Route path="/reports" element={<EventHistory />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(mockGetReport).toHaveBeenCalledTimes(2);
    });

    const keys = qc.getQueryCache().getAll().map((q) => q.queryKey);
    expect(keys.some((k) => k[0] === 'report' && k.includes('team:alpha'))).toBe(true);
    expect(keys.some((k) => k[0] === 'report' && k.includes('team:beta'))).toBe(true);
  });

  it('clears active filters from empty state and falls back safely on invalid localStorage view mode', async () => {
    localStorage.setItem('darwin:eventHistoryView', 'invalid-mode');
    mockSearchReports.mockResolvedValue({ items: [], has_more: false, next_cursor: null });

    renderHistory(['/reports?q=nonexistent&range=7d']);

    await waitFor(() => {
      expect(screen.getByText('No events match your active filters.')).toBeInTheDocument();
    });
    expect(screen.getByTitle('Table view').getAttribute('aria-pressed')).toBe('true');

    const clearBtns = screen.getAllByRole('button', { name: 'Clear filters' });
    fireEvent.click(clearBtns[clearBtns.length - 1]);
    await waitFor(() => {
      expect(screen.getByText('No closed event reports in the last 24h.')).toBeInTheDocument();
    });
    expect(screen.getByTestId('location').textContent).toBe('/reports');
  });

  it('surfaces load-more failure separately and retries next cursor via fetchNextPage', async () => {
    mockSearchReports
      .mockResolvedValueOnce({ items: [makeMeta('evt-a')], has_more: true, next_cursor: 'cur-2' })
      .mockRejectedValueOnce(new Error('page 2 down'))
      .mockResolvedValueOnce({ items: [makeMeta('evt-c')], has_more: false, next_cursor: null });

    renderHistory(['/reports']);
    await waitFor(() => {
      expect(within(screen.getByRole('table')).getByText('svc-evt-a')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Load more/ }));
    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('Failed to load more reports.');
    });
    expect(screen.getByRole('alert').textContent).not.toContain('Failed to refresh events.');

    fireEvent.click(within(screen.getByRole('alert')).getByRole('button', { name: 'Retry' }));
    await waitFor(() => {
      expect(within(screen.getByRole('table')).getByText('svc-evt-c')).toBeInTheDocument();
    });
    expect(mockSearchReports).toHaveBeenLastCalledWith(
      expect.objectContaining({ cursor: 'cur-2' }),
    );
  });

  it('survives localStorage errors when reading or writing view mode', async () => {
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('blocked');
    });
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('quota');
    });

    renderHistory(['/reports']);
    await waitFor(() => {
      expect(within(screen.getByRole('table')).getByText('svc-evt-a')).toBeInTheDocument();
    });
    fireEvent.click(screen.getByTitle('Grid view'));
    expect(screen.getByTitle('Grid view').getAttribute('aria-pressed')).toBe('true');
  });
});
