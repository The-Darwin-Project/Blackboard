// BlackBoard/ui/src/components/ShiftsPage.test.tsx
// @ai-rules:
// 1. [Constraint]: Verifies ShiftCard/ShiftDetailPanel badges, parseHttpUrl XSS guard, and ShiftsPage loading/empty/error states.
import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import ShiftsPage, { ShiftCard, ShiftDetailPanel } from './ShiftsPage';
import type { ShiftReportSummary, ShiftReportFull } from '../api/types';

const mockUseCurrentShift = vi.fn();
const mockUseShiftsList = vi.fn();
const mockUseShiftDetail = vi.fn();

vi.mock('../hooks/useShifts', () => ({
  useCurrentShift: () => mockUseCurrentShift(),
  useShiftsList: (week: string) => mockUseShiftsList(week),
  useShiftDetail: (date: string, win: string) => mockUseShiftDetail(date, win),
}));

const baseSummary: ShiftReportSummary = {
  shift_date: '2026-04-29',
  window: 'morning',
  status: 'completed',
  escalation_count: 3,
  incident_count: 1,
  noise_reduction_pct: 66,
  failed_cluster_count: 0,
};

const baseReport: ShiftReportFull = {
  shift_date: '2026-04-29',
  window: 'morning',
  window_start: '2026-04-29T06:00:00Z',
  window_end: '2026-04-29T14:00:00Z',
  status: 'completed',
  manifest: [],
  incidents: [],
  investigations: [],
  summary_text: '',
  metrics: { escalation_count: 3, incident_count: 1, noise_reduction_pct: 66 },
  started_at: null,
  completed_at: null,
};

describe('ShiftCard failed cluster badge', () => {
  it('does not render the badge when failed_cluster_count is 0', () => {
    render(<ShiftCard dateStr="2026-04-29" window="morning" shift={baseSummary}
      onClick={() => {}} isSelected={false} />);
    expect(screen.queryByText(/failed/)).toBeNull();
  });

  it('renders the badge when failed_cluster_count is greater than 0', () => {
    render(<ShiftCard dateStr="2026-04-29" window="morning"
      shift={{ ...baseSummary, failed_cluster_count: 2 }}
      onClick={() => {}} isSelected={false} />);
    expect(screen.getByText('2 failed')).toBeTruthy();
  });
});

describe('ShiftDetailPanel', () => {
  it('toggles failed cluster badge from metrics.failed_cluster_count', () => {
    const { rerender } = render(<ShiftDetailPanel report={baseReport} onClose={() => {}} />);
    expect(screen.queryByText(/clusters failed/)).toBeNull();

    const report = { ...baseReport, metrics: { ...baseReport.metrics, failed_cluster_count: 4 } };
    rerender(<ShiftDetailPanel report={report} onClose={() => {}} />);
    expect(screen.getByText('4 clusters failed (Jira error)')).toBeTruthy();
  });

  it('blocks javascript: URLs and renders valid https: Jira URLs safely', () => {
    const report: ShiftReportFull = {
      ...baseReport,
      incidents: [
        {
          summary: 'XSS attempt',
          description: 'Bad scheme',
          platform: 'ocp',
          priority: 'Major',
          status: 'New',
          affected_events: ['evt-1'],
          jira_url: 'javascript:alert(1)',
        },
        {
          summary: 'Valid link',
          description: 'Safe scheme',
          platform: 'ocp',
          priority: 'Critical',
          status: 'New',
          affected_events: ['evt-2'],
          jira_url: 'https://tracker.example.com/browse/INC-1',
        },
      ],
    };
    render(<ShiftDetailPanel report={report} onClose={() => {}} />);
    const links = screen.getAllByRole('link', { name: 'View in Jira' });
    expect(links).toHaveLength(1);
    expect(links[0].getAttribute('href')).toBe('https://tracker.example.com/browse/INC-1');
    expect(links[0].getAttribute('rel')).toBe('noopener noreferrer');
  });

  it('falls back to valid smartsheet_url when jira_url is javascript: or malformed', () => {
    const report: ShiftReportFull = {
      ...baseReport,
      incidents: [
        {
          summary: 'Bad jira good smartsheet',
          description: 'Fallback test',
          platform: 'ocp',
          priority: 'Major',
          status: 'New',
          affected_events: ['evt-3'],
          jira_url: 'javascript:alert(1)',
          smartsheet_url: 'https://sheets.example.com/s/123',
        },
        {
          summary: 'Both unsafe',
          description: 'No link rendered',
          platform: 'ocp',
          priority: 'Minor',
          status: 'New',
          affected_events: ['evt-4'],
          jira_url: 'javascript:alert(2)',
          smartsheet_url: 'data:text/html,hi',
        },
      ],
    };
    render(<ShiftDetailPanel report={report} onClose={() => {}} />);
    const links = screen.getAllByRole('link', { name: 'View in Jira' });
    expect(links).toHaveLength(1);
    expect(links[0].getAttribute('href')).toBe('https://sheets.example.com/s/123');
  });
});

describe('ShiftsPage states', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUseCurrentShift.mockReturnValue({ data: undefined });
    mockUseShiftDetail.mockReturnValue({ data: undefined, isLoading: false, isError: false, refetch: vi.fn() });
  });

  it('renders loading skeleton while shifts load', () => {
    mockUseShiftsList.mockReturnValue({ data: undefined, isLoading: true, isError: false, refetch: vi.fn() });
    render(<ShiftsPage />);
    expect(screen.getByRole('status', { name: 'Loading shifts…' })).toBeInTheDocument();
  });

  it('renders empty state when no shifts exist for the week', () => {
    mockUseShiftsList.mockReturnValue({ data: [], isLoading: false, isError: false, refetch: vi.fn() });
    render(<ShiftsPage />);
    expect(screen.getByText('No shift reports recorded for this week.')).toBeInTheDocument();
  });

  it('renders error alert and invokes refetch on Retry', () => {
    const refetch = vi.fn();
    mockUseShiftsList.mockReturnValue({ data: undefined, isLoading: false, isError: true, refetch });
    render(<ShiftsPage />);
    expect(screen.getByRole('alert').textContent).toContain('Failed to load shifts.');
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(refetch).toHaveBeenCalledTimes(1);
  });

  it('keeps calendar visible with refresh-error banner and invokes refetch on Retry', () => {
    const refetch = vi.fn();
    const todayShift: ShiftReportSummary = {
      ...baseSummary,
      shift_date: new Date().toISOString().slice(0, 10),
    };
    mockUseShiftsList.mockReturnValue({ data: [todayShift], isLoading: false, isError: true, refetch });
    render(<ShiftsPage />);
    expect(screen.getByText('3 → 1')).toBeInTheDocument();
    expect(screen.getByRole('alert').textContent).toContain('Failed to refresh shifts. Showing last loaded calendar.');
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(refetch).toHaveBeenCalledTimes(1);
  });

  it('renders useShiftDetail loading, initial error/Retry, and non-blocking refresh error banner', () => {
    const refetchDetail = vi.fn();
    mockUseShiftsList.mockReturnValue({ data: [], isLoading: false, isError: false, refetch: vi.fn() });
    mockUseShiftDetail.mockReturnValue({ data: undefined, isLoading: true, isError: false, refetch: refetchDetail });

    const { rerender } = render(<ShiftsPage />);
    fireEvent.click(screen.getAllByRole('button', { name: /06:00/ })[0]);
    expect(screen.getByRole('status', { name: 'Loading shift details…' })).toBeInTheDocument();

    mockUseShiftDetail.mockReturnValue({ data: undefined, isLoading: false, isError: true, refetch: refetchDetail });
    rerender(<ShiftsPage />);
    expect(screen.getByRole('alert').textContent).toContain('Failed to load shift details.');
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(refetchDetail).toHaveBeenCalledTimes(1);

    mockUseShiftDetail.mockReturnValue({ data: baseReport, isLoading: false, isError: true, refetch: refetchDetail });
    rerender(<ShiftsPage />);
    expect(screen.getByText('2026-04-29 morning shift')).toBeInTheDocument();
    expect(screen.getByRole('alert').textContent).toContain('Failed to refresh shift details.');
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(refetchDetail).toHaveBeenCalledTimes(2);
  });
});
