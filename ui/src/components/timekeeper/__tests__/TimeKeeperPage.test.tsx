// BlackBoard/ui/src/components/timekeeper/__tests__/TimeKeeperPage.test.tsx
// @ai-rules:
// 1. [Constraint]: Verifies loading/error/Retry, delete Cancel/Confirm/error/reset, and busy Cancel guard.
import { fireEvent, render, screen, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { ScheduleItem } from '../../../api/client';
import TimeKeeperPage from '../TimeKeeperPage';

const mockUseSchedules = vi.fn();
const mockDeleteMutate = vi.fn();
const mockDeleteReset = vi.fn();
const mockDeleteState = { isPending: false, isError: false };

vi.mock('../../../hooks/useTimeKeeper', () => ({
  useSchedules: () => mockUseSchedules(),
  useCreateSchedule: () => ({ mutate: vi.fn(), isPending: false }),
  useUpdateSchedule: () => ({ mutate: vi.fn(), isPending: false }),
  useDeleteSchedule: () => ({
    mutate: mockDeleteMutate,
    reset: mockDeleteReset,
    get isPending() {
      return mockDeleteState.isPending;
    },
    get isError() {
      return mockDeleteState.isError;
    },
  }),
  useToggleSchedule: () => ({ mutate: vi.fn(), isPending: false }),
  useRefineInstructions: () => ({ mutateAsync: vi.fn(), isPending: false }),
}));

vi.mock('../../../contexts/AuthContext', () => ({
  useAuth: () => ({ user: { profile: { email: 'alice@example.com' } } }),
}));

const scheduleFixture: ScheduleItem = {
  id: 'sched-1',
  name: 'Nightly Check',
  schedule_type: 'one_shot',
  cron: null,
  fire_at: Date.UTC(2026, 6, 1, 9, 0) / 1000,
  repo_url: null,
  mr_url: null,
  service: 'api',
  instructions: 'Check cluster health and report findings.',
  approval_mode: 'autonomous',
  on_failure: 'notify',
  notify_emails: ['alice@example.com'],
  enabled: true,
  created_by: 'alice@example.com',
  created_at: Date.UTC(2026, 5, 1, 0, 0) / 1000,
  last_fired: null,
};

describe('TimeKeeperPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockDeleteState.isPending = false;
    mockDeleteState.isError = false;
    mockUseSchedules.mockReturnValue({
      data: [scheduleFixture],
      isLoading: false,
      isError: false,
      refetch: vi.fn(),
    });
  });

  it('renders loading skeleton and error Retry flow', () => {
    mockUseSchedules.mockReturnValueOnce({
      data: undefined,
      isLoading: true,
      isError: false,
      refetch: vi.fn(),
    });
    const { rerender } = render(<TimeKeeperPage />);
    expect(screen.getByRole('status', { name: 'Loading schedules…' })).toBeInTheDocument();

    const refetch = vi.fn();
    mockUseSchedules.mockReturnValue({
      data: undefined,
      isLoading: false,
      isError: true,
      refetch,
    });
    rerender(<TimeKeeperPage />);
    expect(screen.getByRole('alert').textContent).toContain('Failed to load schedules.');
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(refetch).toHaveBeenCalledTimes(1);
  });

  it('keeps cached schedules visible with non-blocking refresh banner on background refetch error', () => {
    const refetch = vi.fn();
    mockUseSchedules.mockReturnValue({
      data: [scheduleFixture],
      isLoading: false,
      isError: true,
      refetch,
    });
    render(<TimeKeeperPage />);
    expect(screen.getByText('Nightly Check')).toBeInTheDocument();
    expect(screen.getByRole('alert').textContent).toContain('Failed to refresh schedules.');
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(refetch).toHaveBeenCalledTimes(1);
  });

  it('closes delete dialog on Cancel without calling delete mutation and resets error state', () => {
    render(<TimeKeeperPage />);
    fireEvent.click(screen.getByTitle('Delete'));
    expect(mockDeleteReset).toHaveBeenCalledTimes(1);
    expect(screen.getByRole('dialog')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(mockDeleteMutate).not.toHaveBeenCalled();
    expect(mockDeleteReset).toHaveBeenCalledTimes(2);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('calls delete mutation on Confirm and closes dialog on success', () => {
    mockDeleteMutate.mockImplementation((_id: string, opts?: { onSuccess?: () => void; onSettled?: () => void }) => {
      opts?.onSuccess?.();
      opts?.onSettled?.();
    });

    render(<TimeKeeperPage />);
    fireEvent.click(screen.getByTitle('Delete'));
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Delete' }));

    expect(mockDeleteMutate).toHaveBeenCalledWith('sched-1', expect.any(Object));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('shows inline error alert inside ConfirmDialog when delete fails', () => {
    mockDeleteState.isError = true;
    render(<TimeKeeperPage />);
    fireEvent.click(screen.getByTitle('Delete'));

    expect(screen.getByRole('alert').textContent).toContain('Failed to delete schedule. Please try again.');
  });

  it('blocks Cancel and Escape while delete mutation is pending', () => {
    mockDeleteState.isPending = true;
    render(<TimeKeeperPage />);
    fireEvent.click(screen.getByTitle('Delete'));

    const cancelBtn = screen.getByRole('button', { name: 'Cancel' }) as HTMLButtonElement;
    expect(cancelBtn.disabled).toBe(true);
    fireEvent.click(cancelBtn);
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(screen.getByRole('dialog')).toBeInTheDocument();
  });
});
