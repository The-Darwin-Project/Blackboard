// BlackBoard/ui/src/hooks/useQueue.test.tsx
// @ai-rules:
// 1. [Constraint]: VMER-2983 step-5 / T-6 -- useEventDocument must stop its 5_000ms background poll once the
//    event is `closed` (closed docs are immutable + archived; polling them wastes Redis/PG reads per open tab).
// 2. [Pattern]: Layer 3 driver = mocked getEventDocument + fake timers (setTimeout/setInterval only, so
//    react-query's microtask scheduling still runs); advance virtual time via vi.advanceTimersByTimeAsync.
// 3. [Gotcha]: Fresh QueryClient per test (retry off) -- shared caches leak refetch timers across tests.
import { renderHook, act } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import type { ReactNode } from 'react';

vi.mock('../api/client', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../api/client')>();
  return { ...actual, getEventDocument: vi.fn() };
});

import { getEventDocument } from '../api/client';
import { useEventDocument } from './useQueue';

const mockGetEventDocument = vi.mocked(getEventDocument);

function makeWrapper() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return function Wrapper({ children }: { children: ReactNode }) {
    return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
  };
}

// Layer 2 DSL: "given an event with status S, when the tab stays open for N ms, then fetch count is C".
async function openTabFor(status: string, ms: number): Promise<number> {
  mockGetEventDocument.mockResolvedValue({ id: 'evt-poll01', status } as unknown as Awaited<ReturnType<typeof getEventDocument>>);
  renderHook(() => useEventDocument('evt-poll01'), { wrapper: makeWrapper() });
  await act(async () => {
    await vi.advanceTimersByTimeAsync(0);
  });
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
  return mockGetEventDocument.mock.calls.length;
}

beforeEach(() => {
  vi.clearAllMocks();
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'setInterval', 'clearInterval'] });
});

afterEach(() => {
  vi.useRealTimers();
});

describe('useEventDocument closed-session poll stop (T-6)', () => {
  it('stops the 5s background poll once the event document is closed', async () => {
    const calls = await openTabFor('closed', 16_000);
    expect(calls).toBe(1);
  });

  it('keeps polling every 5s while the event is still active (control)', async () => {
    const calls = await openTabFor('active', 16_000);
    expect(calls).toBeGreaterThanOrEqual(3);
  });
});
