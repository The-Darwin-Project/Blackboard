// BlackBoard/ui/src/components/__tests__/InsightsPage.test.tsx
// @ai-rules:
// 1. [Constraint]: Tests bulk delete Cancel (no mutation), single/bulk delete failure alerts, and busy Cancel guard.
import { fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { ReactNode } from 'react';
import InsightsPage from '../InsightsPage';

const mockDeleteMutate = vi.fn();
const mockRenameMutate = vi.fn();
const mockBulkDeleteMutate = vi.fn();
const mockBulkState = { isPending: false };

vi.mock('recharts', async (importOriginal) => {
  const actual = await importOriginal<typeof import('recharts')>();
  return {
    ...actual,
    ResponsiveContainer: ({ children }: { children: ReactNode }) => <div>{children}</div>,
    LineChart: ({ children }: { children: ReactNode }) => <div>{children}</div>,
  };
});

vi.mock('../../contexts/OpsStateContext', () => ({
  useOpsControl: () => ({ selectedEventId: null }),
}));

vi.mock('../../hooks/useQueue', () => ({
  useActiveEvents: () => ({ data: [] }),
}));

vi.mock('../../hooks/useObservations', () => ({
  useGlobalObservations: () => ({
    isLoading: false,
    isError: false,
    data: {
      max_report_series: 10,
      observations: [
        {
          name: 'api_latency',
          unit: 'ms',
          trend: 'rising',
          latest_value: 120,
          min: 80,
          max: 140,
          count: 2,
          span_minutes: 30,
          points: [
            { timestamp: '2026-06-15T10:00:00Z', value: 80, service: 'api' },
            { timestamp: '2026-06-15T10:30:00Z', value: 120, service: 'api' },
          ],
        },
      ],
    },
  }),
  useObservations: () => ({ isLoading: false, isError: false, data: undefined }),
}));

vi.mock('../../hooks/useObservationsMutations', () => ({
  useDeleteObservation: () => ({ mutate: mockDeleteMutate, isPending: false }),
  useRenameObservation: () => ({ mutate: mockRenameMutate, isPending: false }),
  useBulkDeleteObservations: () => ({
    mutate: mockBulkDeleteMutate,
    get isPending() {
      return mockBulkState.isPending;
    },
  }),
}));

describe('InsightsPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockBulkState.isPending = false;
  });

  it('cancels bulk delete dialog without firing mutation', () => {
    render(<InsightsPage />);
    fireEvent.click(screen.getByLabelText('Select api_latency'));
    fireEvent.click(screen.getByRole('button', { name: 'Delete (1)' }));
    expect(screen.getByRole('dialog')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(mockBulkDeleteMutate).not.toHaveBeenCalled();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('shows failure alert when single delete fails', () => {
    mockDeleteMutate.mockImplementation((_name: string, opts?: { onError?: () => void }) => {
      opts?.onError?.();
    });

    render(<InsightsPage />);
    fireEvent.click(screen.getByLabelText('Actions for api_latency'));
    fireEvent.click(screen.getByRole('button', { name: 'Delete' }));
    fireEvent.click(screen.getByRole('button', { name: 'Delete' }));

    expect(mockDeleteMutate).toHaveBeenCalledWith('api_latency', expect.any(Object));
    expect(screen.getByText("Delete of 'api_latency' failed. Please try again.")).toBeInTheDocument();
  });

  it('shows failure alert when bulk delete fails', () => {
    mockBulkDeleteMutate.mockImplementation((_names: string[], opts?: { onError?: () => void }) => {
      opts?.onError?.();
    });

    render(<InsightsPage />);
    fireEvent.click(screen.getByLabelText('Select api_latency'));
    fireEvent.click(screen.getByRole('button', { name: 'Delete (1)' }));
    const dialogButtons = screen.getAllByRole('button', { name: 'Delete (1)' });
    fireEvent.click(dialogButtons[dialogButtons.length - 1]);

    expect(mockBulkDeleteMutate).toHaveBeenCalledWith(['api_latency'], expect.any(Object));
    expect(screen.getByText('Bulk delete failed. Please try again.')).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('blocks synchronous double-submit on bulk delete confirm', () => {
    render(<InsightsPage />);
    fireEvent.click(screen.getByLabelText('Select api_latency'));
    fireEvent.click(screen.getByRole('button', { name: 'Delete (1)' }));
    const dialogButtons = screen.getAllByRole('button', { name: 'Delete (1)' });
    const confirmBtn = dialogButtons[dialogButtons.length - 1];
    fireEvent.click(confirmBtn);
    fireEvent.click(confirmBtn);

    expect(mockBulkDeleteMutate).toHaveBeenCalledTimes(1);
  });

  it('guards Cancel and Escape while bulk delete is pending', () => {
    mockBulkState.isPending = true;
    render(<InsightsPage />);
    fireEvent.click(screen.getByLabelText('Select api_latency'));
    // Toolbar bulk button is disabled while pending; open via rerender transition to cover dialog guard.
    mockBulkState.isPending = false;
    const { rerender } = render(<InsightsPage />);
    fireEvent.click(screen.getAllByLabelText('Select api_latency')[1]);
    const openBtns = screen.getAllByRole('button', { name: 'Delete (1)' });
    fireEvent.click(openBtns[openBtns.length - 1]);
    expect(screen.getByRole('dialog')).toBeInTheDocument();

    mockBulkState.isPending = true;
    rerender(<InsightsPage />);

    const cancelBtn = screen.getByRole('button', { name: 'Cancel' }) as HTMLButtonElement;
    expect(cancelBtn.disabled).toBe(true);
    fireEvent.click(cancelBtn);
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(screen.getByRole('dialog')).toBeInTheDocument();
  });
});
