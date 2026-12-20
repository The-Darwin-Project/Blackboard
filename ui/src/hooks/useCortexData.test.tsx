// BlackBoard/ui/src/hooks/useCortexData.test.tsx
import { renderHook, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import * as cortexHooks from './useCortexData';
import { useCortexStatus, useCognitiveTopology } from './useCortexData';
import { setTokenGetter, setOnUnauthorized } from '../api/client';
import React from 'react';

const mockScope = { queryScopeKey: 'team:alpha', scopeKey: 'team:alpha', teamSlug: 'alpha' };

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
  useWSMessage: () => {},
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
