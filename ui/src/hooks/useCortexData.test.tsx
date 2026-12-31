// BlackBoard/ui/src/hooks/useCortexData.test.tsx
import { renderHook, waitFor, act } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import * as cortexHooks from './useCortexData';
import { useCortexStatus, useCognitiveTopology, usePulseStream, usePulseGlow } from './useCortexData';
import { setTokenGetter, setOnUnauthorized } from '../api/client';
import React from 'react';

const mockScope = { queryScopeKey: 'team:alpha', scopeKey: 'team:alpha', teamSlug: 'alpha' };
const wsState: { handlers: Array<(msg: Record<string, unknown>) => void> } = { handlers: [] };

vi.mock('../contexts/WorkspaceScopeContext', () => ({
  useWorkspaceScope: () => ({
    iamEnabled: true,
    isPlatformAdmin: false,
    scope: 'team',
    teamSlug: mockScope.teamSlug,
    scopeKey: mockScope.scopeKey,
    queryScopeKey: mockScope.queryScopeKey,
    isReadOnlyGlobal: false,
    availableTeams: ['alpha', 'beta'],
    setScopeSelection: vi.fn(),
  }),
  WorkspaceScopeProvider: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

vi.mock('../contexts/WebSocketContext', () => ({
  useWSConnection: () => ({ connected: true, send: vi.fn() }),
  useWSReconnect: () => {},
  useWSMessage: (handler: (msg: Record<string, unknown>) => void) => {
    React.useEffect(() => {
      wsState.handlers.push(handler);
      return () => {
        wsState.handlers = wsState.handlers.filter((h) => h !== handler);
      };
    }, [handler]);
  },
}));

const createWrapper = () => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return ({ children }: { children: React.ReactNode }) => (
    <QueryClientProvider client={queryClient}>
      {children}
    </QueryClientProvider>
  );
};

describe('hooks/useCortexData', () => {
  beforeEach(() => {
    localStorage.clear();
    wsState.handlers = [];
    mockScope.queryScopeKey = 'team:alpha';
    mockScope.scopeKey = 'team:alpha';
    mockScope.teamSlug = 'alpha';
  });

  afterEach(() => {
    localStorage.clear();
    setTokenGetter(() => null);
    setOnUnauthorized(null);
    vi.restoreAllMocks();
  });

  describe('useCortexStatus', () => {
    it('T-15b.1: calls /api/cortex/status with Authorization and returns payload directly', async () => {
      setTokenGetter(() => 'secret-jwt');
      const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
        new Response(JSON.stringify({ status: 'watching', model: 'gemini', shadow: false }), { status: 200, headers: { 'Content-Type': 'application/json' } })
      );

      const { result } = renderHook(() => useCortexStatus(), { wrapper: createWrapper() });

      await waitFor(() => {
        expect(result.current?.status).toBe('watching');
      });

      expect(fetchSpy).toHaveBeenCalledWith(
        '/api/cortex/status',
        expect.objectContaining({
          headers: expect.objectContaining({ Authorization: 'Bearer secret-jwt' }),
          signal: expect.any(AbortSignal)
        })
      );
    });

    it('T-15b.1: disabled status keeps result.current === null', async () => {
      setTokenGetter(() => 'secret-jwt');
      const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
        new Response(JSON.stringify({ status: 'disabled' }), { status: 200, headers: { 'Content-Type': 'application/json' } })
      );

      const { result } = renderHook(() => useCortexStatus(), { wrapper: createWrapper() });

      await waitFor(() => expect(fetchSpy).toHaveBeenCalled());
      await new Promise(resolve => setTimeout(resolve, 0)); // microtask flush
      
      expect(result.current).toBeNull();
    });

    it('T-15b.2: handles 401 fail-open, triggering onUnauthorized', async () => {
      setTokenGetter(() => 'secret-jwt');
      const onUnauthorized = vi.fn();
      setOnUnauthorized(onUnauthorized);

      vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: 'Token expired' }), { status: 401, headers: { 'Content-Type': 'application/json' } })
      );

      const { result } = renderHook(() => useCortexStatus(), { wrapper: createWrapper() });

      await waitFor(() => {
        expect(onUnauthorized).toHaveBeenCalledTimes(1);
      });

      expect(result.current).toBeNull();
    });

    it('T-15b.3: handles 500 fail-open', async () => {
      const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: 'Internal Server Error' }), { status: 500, headers: { 'Content-Type': 'application/json' } })
      );

      const { result } = renderHook(() => useCortexStatus(), { wrapper: createWrapper() });

      await waitFor(() => expect(fetchSpy).toHaveBeenCalled());
      await new Promise(resolve => setTimeout(resolve, 0));

      expect(result.current).toBeNull();
    });

    it('T-15b.4: aborts AbortSignal on unmount', async () => {
      const fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(() => new Promise(() => {})); // pending promise
      
      const { unmount } = renderHook(() => useCortexStatus(), { wrapper: createWrapper() });
      
      unmount();
      
      expect(fetchSpy).toHaveBeenCalled();
      const signal = (fetchSpy.mock.calls[0][1] as RequestInit).signal;
      expect(signal?.aborted).toBe(true);
    });
  });

  describe('useCognitiveTopology', () => {
    const mockTopology = {
      nodes: [], edges: [], communities: [],
      stats: { node_count: 0, edge_count: 0, community_count: 0, kg_degraded: false, cache_hit: false },
      kg_degraded: false, days: 30, generated_at: 123
    };

    it('calls getCognitiveTopology with parameters and is keyed by queryScopeKey', async () => {
      const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
        new Response(JSON.stringify(mockTopology), { status: 200, headers: { 'Content-Type': 'application/json' } })
      );

      const { result } = renderHook(() => useCognitiveTopology({ days: 30, includeEvents: true }), { wrapper: createWrapper() });

      await waitFor(() => {
        expect(result.current.isSuccess).toBe(true);
      });

      expect(fetchSpy).toHaveBeenCalledWith('/api/cognitive-graph/topology?days=30&include_events=true', expect.anything());
    });

    it('respects enabled: false', () => {
      const fetchSpy = vi.spyOn(globalThis, 'fetch');
      renderHook(() => useCognitiveTopology({ days: 30, includeEvents: true, enabled: false }), { wrapper: createWrapper() });
      expect(fetchSpy).not.toHaveBeenCalled();
    });

    it('preserves placeholderData across includeEvents toggle in the same scope and clears it when queryScopeKey changes', async () => {
      const alphaTopology = { ...mockTopology, generated_at: 1001 };
      const fetchSpy = vi.spyOn(globalThis, 'fetch')
        .mockResolvedValueOnce(new Response(JSON.stringify(alphaTopology), { status: 200, headers: { 'Content-Type': 'application/json' } }))
        .mockImplementation(() => new Promise(() => {}));

      const wrapper = createWrapper();
      const { result, rerender } = renderHook(
        ({ includeEvents }: { includeEvents: boolean }) => useCognitiveTopology({ days: 30, includeEvents }),
        { initialProps: { includeEvents: false }, wrapper },
      );

      await waitFor(() => expect(result.current.data?.generated_at).toBe(1001));

      // Toggle includeEvents under the same scope -> retains previous data as placeholder
      rerender({ includeEvents: true });
      await waitFor(() => expect(fetchSpy).toHaveBeenCalledTimes(2));
      expect(result.current.isPlaceholderData).toBe(true);
      expect(result.current.data?.generated_at).toBe(1001);

      // Switch tenant scope -> clears placeholderData immediately
      mockScope.queryScopeKey = 'team:beta';
      mockScope.scopeKey = 'team:beta';
      mockScope.teamSlug = 'beta';
      rerender({ includeEvents: true });
      await waitFor(() => expect(result.current.data).toBeUndefined());
      expect(result.current.isPlaceholderData).toBe(false);
    });
  });

  describe('usePulseStream scope reset', () => {
    it('resets batches on queryScopeKey change and ignores stale in-flight backfill resolved after beta', async () => {
      let resolveAlpha!: (res: Response) => void;
      let resolveBeta!: (res: Response) => void;
      vi.spyOn(globalThis, 'fetch')
        .mockImplementationOnce(() => new Promise<Response>((resolve) => { resolveAlpha = resolve; }))
        .mockImplementationOnce(() => new Promise<Response>((resolve) => { resolveBeta = resolve; }));

      const { result, rerender } = renderHook(() => usePulseStream(), { wrapper: createWrapper() });

      // Emit a live batch in alpha scope
      act(() => {
        wsState.handlers.forEach((h) => h({
          type: 'pulse_batch',
          batch: { _stream_id: 'a-1', event_id: 'evt-a', timestamp: 1, pulses: [] },
        }));
      });
      expect(result.current).toHaveLength(1);

      // Switch to beta scope -> batches immediately reset to []
      mockScope.queryScopeKey = 'team:beta';
      mockScope.scopeKey = 'team:beta';
      mockScope.teamSlug = 'beta';
      rerender();
      expect(result.current).toEqual([]);

      // Resolve beta FIRST
      await act(async () => {
        resolveBeta(new Response(JSON.stringify({
          batches: [{ _stream_id: 'beta-1', event_id: 'evt-b', timestamp: 3, pulses: [] }],
          count: 1,
        }), { status: 200, headers: { 'Content-Type': 'application/json' } }));
        await new Promise((r) => setTimeout(r, 0));
      });
      await waitFor(() => expect(result.current).toHaveLength(1));
      expect(result.current[0]._stream_id).toBe('beta-1');

      // Late alpha backfill must be ignored and beta-1 must stay intact
      await act(async () => {
        resolveAlpha(new Response(JSON.stringify({
          batches: [{ _stream_id: 'stale-a', event_id: 'evt-a', timestamp: 2, pulses: [] }],
          count: 1,
        }), { status: 200, headers: { 'Content-Type': 'application/json' } }));
        await new Promise((r) => setTimeout(r, 0));
      });
      expect(result.current).toHaveLength(1);
      expect(result.current[0]._stream_id).toBe('beta-1');
    });

    it('StrictMode double-invoke backfill keeps batches intact and A->B->A does not resurrect stale A', async () => {
      let fetchIdx = 0;
      const resolvers: Array<(res: Response) => void> = [];
      vi.spyOn(globalThis, 'fetch').mockImplementation(() => {
        fetchIdx += 1;
        return new Promise<Response>((resolve) => { resolvers.push(resolve); });
      });

      const { result, rerender } = renderHook(() => usePulseStream(), { wrapper: createWrapper(), reactStrictMode: true });
      await waitFor(() => expect(fetchIdx).toBeGreaterThanOrEqual(2));

      // Emit a batch in alpha, switch to beta, then switch back to alpha -> stale alpha must not resurrect
      act(() => {
        wsState.handlers.forEach((h) => h({
          type: 'pulse_batch',
          batch: { _stream_id: 'a-old', event_id: 'evt-a', timestamp: 1, pulses: [] },
        }));
      });
      expect(result.current.map((b) => b._stream_id)).toEqual(['a-old']);

      mockScope.queryScopeKey = 'team:beta';
      mockScope.scopeKey = 'team:beta';
      mockScope.teamSlug = 'beta';
      rerender();
      expect(result.current).toEqual([]);

      mockScope.queryScopeKey = 'team:alpha';
      mockScope.scopeKey = 'team:alpha';
      mockScope.teamSlug = 'alpha';
      rerender();
      expect(result.current).toEqual([]);

      // Latest backfill resolves and populates cleanly in StrictMode
      await act(async () => {
        resolvers[resolvers.length - 1](new Response(JSON.stringify({
          batches: [{ _stream_id: 'a-fresh', event_id: 'evt-a', timestamp: 10, pulses: [] }],
          count: 1,
        }), { status: 200, headers: { 'Content-Type': 'application/json' } }));
        await new Promise((r) => setTimeout(r, 0));
      });
      await waitFor(() => expect(result.current.map((b) => b._stream_id)).toEqual(['a-fresh']));
    });
  });

  describe('usePulseGlow expiry', () => {
    it('marks neuron glowing on pulse_batch, expires after 2000ms by incrementing glowTick, and clears timer on unmount', () => {
      vi.useFakeTimers();
      try {
        const { result, unmount } = renderHook(() => usePulseGlow(), { wrapper: createWrapper() });
        expect(result.current.isGlowing('tool:search')).toBe(false);
        expect(result.current.glowTick).toBe(0);

        act(() => {
          wsState.handlers.forEach((h) => h({
            type: 'pulse_batch',
            batch: { event_id: 'evt-1', timestamp: 1, pulses: [{ neuron_id: 'tool:search', neuron_type: 'tool' }] },
          }));
        });
        expect(result.current.isGlowing('tool:search')).toBe(true);
        expect(result.current.glowTick).toBe(1);

        act(() => {
          vi.advanceTimersByTime(2000);
        });
        expect(result.current.isGlowing('tool:search')).toBe(false);
        expect(result.current.glowTick).toBe(2);

        // Emit again and unmount before expiry — no pending timer should fire
        act(() => {
          wsState.handlers.forEach((h) => h({
            type: 'pulse_batch',
            batch: { event_id: 'evt-2', timestamp: 2, pulses: [{ neuron_id: 'tool:search', neuron_type: 'tool' }] },
          }));
        });
        expect(vi.getTimerCount()).toBe(1);
        unmount();
        expect(vi.getTimerCount()).toBe(0);
      } finally {
        vi.useRealTimers();
      }
    });
  });

  describe('exports check', () => {
    it('T-17: verifies useCognitiveTopology/useCortexGraph/useCortexStatus are exported and legacy useKG* hooks are retired', () => {
      expect(cortexHooks.useCognitiveTopology).toBeTypeOf('function');
      expect(cortexHooks.useCortexGraph).toBeTypeOf('function');
      expect(cortexHooks.useCortexStatus).toBeTypeOf('function');
      expect('useKGServices' in cortexHooks).toBe(false);
      expect('useKGServiceDetail' in cortexHooks).toBe(false);
      expect('useKGStats' in cortexHooks).toBe(false);
    });
  });
});
