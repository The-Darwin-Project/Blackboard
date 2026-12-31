// BlackBoard/ui/src/hooks/__tests__/useShifts.test.ts
// @ai-rules:
// 1. [Constraint]: <= 100L; verifies unmocked useShifts hooks scope React Query keys with queryScopeKey.
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderHook, waitFor } from '@testing-library/react';
import { createElement, type ReactNode } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useCurrentShift, useShiftDetail, useShiftsList } from '../useShifts';

const mockGetCurrentShift = vi.fn();
const mockGetShiftsList = vi.fn();
const mockGetShiftDetail = vi.fn();
const mockUseWorkspaceScope = vi.fn();

vi.mock('../../api/client', () => ({
  getCurrentShift: (...args: unknown[]) => mockGetCurrentShift(...args),
  getShiftsList: (...args: unknown[]) => mockGetShiftsList(...args),
  getShiftDetail: (...args: unknown[]) => mockGetShiftDetail(...args),
}));

vi.mock('../../contexts/WorkspaceScopeContext', () => ({
  useWorkspaceScope: () => mockUseWorkspaceScope(),
}));

function makeWrapper(qc: QueryClient) {
  return ({ children }: { children: ReactNode }) =>
    createElement(QueryClientProvider, { client: qc }, children);
}

describe('useShifts scoped query keys', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUseWorkspaceScope.mockReturnValue({ queryScopeKey: 'team:alpha' });
    mockGetCurrentShift.mockResolvedValue({ pending_count: 0, next_sweep_utc: null });
    mockGetShiftsList.mockResolvedValue([]);
    mockGetShiftDetail.mockResolvedValue({ shift_date: '2026-06-15', window: 'morning' });
  });

  it('passes scopedKey into React Query cache keys for all shift hooks', async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const wrapper = makeWrapper(qc);

    const current = renderHook(() => useCurrentShift(), { wrapper });
    const list = renderHook(() => useShiftsList('2026-W25'), { wrapper });
    const detail = renderHook(() => useShiftDetail('2026-06-15', 'morning'), { wrapper });

    await waitFor(() => {
      expect(current.result.current.isSuccess).toBe(true);
      expect(list.result.current.isSuccess).toBe(true);
      expect(detail.result.current.isSuccess).toBe(true);
    });

    const keys = qc.getQueryCache().getAll().map((q) => q.queryKey);
    expect(keys).toContainEqual(['shifts', 'current', 'team:alpha']);
    expect(keys).toContainEqual(['shifts', 'list', '2026-W25', 'team:alpha']);
    expect(keys).toContainEqual(['shifts', 'detail', '2026-06-15', 'morning', 'team:alpha']);
  });

  it('isolates cached shift entries when queryScopeKey changes', async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const wrapper = makeWrapper(qc);

    const { rerender } = renderHook(() => useShiftsList('2026-W25'), { wrapper });
    await waitFor(() => expect(mockGetShiftsList).toHaveBeenCalledTimes(1));

    mockUseWorkspaceScope.mockReturnValue({ queryScopeKey: 'team:beta' });
    rerender();
    await waitFor(() => expect(mockGetShiftsList).toHaveBeenCalledTimes(2));

    const keys = qc.getQueryCache().getAll().map((q) => q.queryKey);
    expect(keys).toContainEqual(['shifts', 'list', '2026-W25', 'team:alpha']);
    expect(keys).toContainEqual(['shifts', 'list', '2026-W25', 'team:beta']);
  });
});
