// BlackBoard/ui/src/contexts/OpsStateContext.ws.test.tsx
// @ai-rules:
// 1. [Constraint]: Vitest suite for OpsControlProvider WS message handling, selection lifecycle, and approval error / onboarding_required delegation.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { renderHook, act, render, screen, fireEvent, cleanup } from '@testing-library/react';
import { createElement, type ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { ActiveEvent } from '../api/types';

type WSHandler = (msg: Record<string, unknown>) => void;
let wsHandler: WSHandler | null = null;
let wsReconnectHandler: (() => void) | null = null;
let mockConnected = true;
const mockSend = vi.fn();

vi.mock('./WebSocketContext', () => ({
  useWSMessage: (h: WSHandler) => { wsHandler = h; },
  useWSReconnect: (h: () => void) => { wsReconnectHandler = h; },
  useWSConnection: () => ({ connected: mockConnected, reconnecting: false, send: mockSend }),
}));
vi.mock('../hooks/useKargo', () => ({
  useKargoStages: () => ({ data: [] }),
  useKargoStagesInvalidation: () => ({ setKargoStages: vi.fn(), invalidateKargoStages: vi.fn() }),
}));
vi.mock('../api/client', () => ({
  getAgents: vi.fn().mockResolvedValue([]),
  getActiveEvents: vi.fn().mockResolvedValue([]),
  getWSAuthFailureCallback: () => () => {},
  notifyOnboardingRequired: vi.fn(),
}));
// Avoid a live fetch (which would overwrite the seeded cache); keep the real invalidation/patch helpers.
vi.mock('../hooks/useQueue', async (orig) => {
  const real = await orig<typeof import('../hooks/useQueue')>();
  return { ...real, useActiveEvents: () => ({ data: [] }) };
});

import { OpsControlProvider, useOpsControl } from './OpsStateContext';

const KEY = ['activeEvents'];
const baseEvent = {
  id: 'e1',
  source: 'chat',
  service: 'svc',
  status: 'active',
  reason: '',
  turns: 0,
  created: '',
  evidence: { display_text: 'x', source_type: 't', domain: 'disorder', severity: 'info' },
} as unknown as ActiveEvent;

beforeEach(() => {
  sessionStorage.clear();
  localStorage.clear();
});

afterEach(() => {
  sessionStorage.clear();
  localStorage.clear();
});

describe('OpsControlProvider domain_updated / severity_updated', () => {
  let qc: QueryClient;

  beforeEach(() => {
    qc = new QueryClient();
    qc.setQueryData(KEY, [baseEvent]);
    const wrapper = ({ children }: { children: ReactNode }) =>
      createElement(QueryClientProvider, { client: qc }, createElement(OpsControlProvider, null, children));
    renderHook(() => null, { wrapper });
  });

  const evidence = () => qc.getQueryData<ActiveEvent[]>(KEY)![0].evidence;

  it('domain_updated patches brain_domain and preserves base domain', () => {
    act(() => wsHandler!({ type: 'domain_updated', event_id: 'e1', domain: 'complex' }));
    expect(evidence().brain_domain).toBe('complex');
    expect(evidence().domain).toBe('disorder');
    expect(evidence().display_text).toBe('x');
  });

  it('severity_updated patches brain_severity and preserves base severity', () => {
    act(() => wsHandler!({ type: 'severity_updated', event_id: 'e1', severity: 'critical' }));
    expect(evidence().brain_severity).toBe('critical');
    expect(evidence().severity).toBe('info');
  });

  it.each([undefined, '', 42, null])('domain_updated ignores invalid domain %j', (domain) => {
    act(() => wsHandler!({ type: 'domain_updated', event_id: 'e1', domain }));
    expect(evidence().brain_domain).toBeUndefined();
    expect(evidence().domain).toBe('disorder');
  });

  it.each([undefined, '', 'bogus', 7])('severity_updated ignores invalid severity %j', (severity) => {
    act(() => wsHandler!({ type: 'severity_updated', event_id: 'e1', severity }));
    expect(evidence().brain_severity).toBeUndefined();
    expect(evidence().severity).toBe('info');
  });

  it('ignores messages without an event_id', () => {
    act(() => wsHandler!({ type: 'domain_updated', domain: 'clear' }));
    expect(evidence().brain_domain).toBeUndefined();
  });
});

describe('OpsControlProvider event_closed selection lifecycle', () => {
  const STORAGE_KEY = 'darwin:selectedEventId';

  const setup = (path: string, selected: string | null = 'evt-1') => {
    window.history.pushState({}, '', path);
    sessionStorage.clear();
    if (selected) sessionStorage.setItem(STORAGE_KEY, selected);
    const qc = new QueryClient();
    const wrapper = ({ children }: { children: ReactNode }) =>
      createElement(QueryClientProvider, { client: qc }, createElement(OpsControlProvider, null, children));
    return renderHook(() => useOpsControl(), { wrapper });
  };

  afterEach(() => {
    window.history.pushState({}, '', '/');
    sessionStorage.clear();
  });

  it('on /workspace/<id>: keeps in-memory selection but clears sessionStorage', () => {
    const { result } = setup('/workspace/evt-1');
    expect(result.current.selectedEventId).toBe('evt-1');
    act(() => wsHandler!({ type: 'event_closed', event_id: 'evt-1' }));
    expect(result.current.selectedEventId).toBe('evt-1');
    expect(sessionStorage.getItem(STORAGE_KEY)).toBeNull();
  });

  it('on exactly /workspace: keeps in-memory selection but clears sessionStorage', () => {
    const { result } = setup('/workspace');
    act(() => wsHandler!({ type: 'event_closed', event_id: 'evt-1' }));
    expect(result.current.selectedEventId).toBe('evt-1');
    expect(sessionStorage.getItem(STORAGE_KEY)).toBeNull();
  });

  it('on /: clears both in-memory selection and sessionStorage', () => {
    const { result } = setup('/');
    act(() => wsHandler!({ type: 'event_closed', event_id: 'evt-1' }));
    expect(result.current.selectedEventId).toBeNull();
    expect(sessionStorage.getItem(STORAGE_KEY)).toBeNull();
  });

  it('on /workspaces-other (prefix-only match): clears both', () => {
    const { result } = setup('/workspaces-other');
    act(() => wsHandler!({ type: 'event_closed', event_id: 'evt-1' }));
    expect(result.current.selectedEventId).toBeNull();
    expect(sessionStorage.getItem(STORAGE_KEY)).toBeNull();
  });

  it.each(['/', '/workspace/evt-1'])('on %s: a non-selected event closing preserves both', (path) => {
    const { result } = setup(path);
    act(() => wsHandler!({ type: 'event_closed', event_id: 'evt-other' }));
    expect(result.current.selectedEventId).toBe('evt-1');
    expect(sessionStorage.getItem(STORAGE_KEY)).toBe('evt-1');
  });
});

describe('OpsControlProvider approval error banner', () => {
  beforeEach(() => { mockSend.mockClear(); });
  afterEach(() => { cleanup(); });

  const mountProvider = () => {
    const qc = new QueryClient();
    return render(
      createElement(QueryClientProvider, { client: qc },
        createElement(OpsControlProvider, null, createElement('div', null, 'child')),
      ),
    );
  };

  it('renders sha_drift alert with Confirm New SHA action and clears on confirm', () => {
    mountProvider();
    act(() => wsHandler!({
      type: 'error', kind: 'sha_drift', event_id: 'evt-d', live_sha: 'deadbeef1', message: 'HEAD SHA drifted',
    }));
    expect(screen.getByRole('alert').textContent).toContain('HEAD SHA drifted');
    fireEvent.click(screen.getByRole('button', { name: 'Confirm New SHA' }));
    expect(mockSend).toHaveBeenCalledWith({ type: 'approve', event_id: 'evt-d', expected_sha: 'deadbeef1' });
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('renders closed alert without Confirm New SHA and dismisses via Dismiss button', () => {
    mountProvider();
    act(() => wsHandler!({
      type: 'error', kind: 'closed', event_id: 'evt-c', message: 'Event is already closed',
    }));
    expect(screen.getByRole('alert').textContent).toContain('Event is already closed');
    expect(screen.queryByRole('button', { name: 'Confirm New SHA' })).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Dismiss' }));
    expect(screen.queryByRole('alert')).toBeNull();
  });
});

describe('OpsControlProvider headhunter query invalidation (T-16)', () => {
  let qc: QueryClient;
  let invalidateSpy: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    qc = new QueryClient();
    invalidateSpy = vi.spyOn(qc, 'invalidateQueries');
    const wrapper = ({ children }: { children: ReactNode }) =>
      createElement(QueryClientProvider, { client: qc }, createElement(OpsControlProvider, null, children));
    renderHook(() => null, { wrapper });
  });

  afterEach(() => {
    invalidateSpy.mockRestore();
    cleanup();
  });

  it('Given OpsControlProvider mounted, When WS event_created arrives, Then invalidates headhunterPending and headhunterStatus queries', () => {
    invalidateSpy.mockClear();
    act(() => wsHandler!({ type: 'event_created', event_id: 'evt-hh-new' }));
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ['headhunterPending'] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ['headhunterStatus'] });
  });

  it('Given OpsControlProvider mounted, When WS event_status_changed arrives, Then invalidates headhunterPending and headhunterStatus queries', () => {
    invalidateSpy.mockClear();
    act(() => wsHandler!({ type: 'event_status_changed', event_id: 'evt-hh-park', status: 'waiting_approval' }));
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ['headhunterPending'] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ['headhunterStatus'] });
  });
});

describe('OpsControlProvider headhunter invalidation coalescing (M10)', () => {
  it('Given a 5-message WS event burst, When processed within 1500ms, Then fires 1 leading invalidation and 1 coalesced trailing invalidation after 1500ms', () => {
    vi.useFakeTimers();
    const qc = new QueryClient();
    const invalidateSpy = vi.spyOn(qc, 'invalidateQueries');
    try {
      const wrapper = ({ children }: { children: ReactNode }) =>
        createElement(QueryClientProvider, { client: qc }, createElement(OpsControlProvider, null, children));
      renderHook(() => null, { wrapper });

      invalidateSpy.mockClear();

      act(() => {
        wsHandler!({ type: 'event_created', event_id: 'evt-burst-1' });
        wsHandler!({ type: 'event_status_changed', event_id: 'evt-burst-1', status: 'active' });
        wsHandler!({ type: 'event_created', event_id: 'evt-burst-2' });
        wsHandler!({ type: 'event_status_changed', event_id: 'evt-burst-2', status: 'waiting_approval' });
        wsHandler!({ type: 'event_closed', event_id: 'evt-burst-1' });
      });

      const pendingCallsBefore = () =>
        invalidateSpy.mock.calls.filter(([arg]) => (arg as { queryKey?: unknown[] })?.queryKey?.[0] === 'headhunterPending').length;
      const statusCallsBefore = () =>
        invalidateSpy.mock.calls.filter(([arg]) => (arg as { queryKey?: unknown[] })?.queryKey?.[0] === 'headhunterStatus').length;

      expect(pendingCallsBefore()).toBe(1);
      expect(statusCallsBefore()).toBe(1);

      act(() => {
        vi.advanceTimersByTime(1499);
      });
      expect(pendingCallsBefore()).toBe(1);
      expect(statusCallsBefore()).toBe(1);

      act(() => {
        vi.advanceTimersByTime(1);
      });
      expect(pendingCallsBefore()).toBe(2);
      expect(statusCallsBefore()).toBe(2);
    } finally {
      invalidateSpy.mockRestore();
      cleanup();
      vi.useRealTimers();
    }
  });
});

describe('WS turn_updated and approvalError handling', () => {
  let qc: QueryClient;

  beforeEach(() => {
    qc = new QueryClient();
    mockSend.mockClear();
  });

  it('T-19b: turn_updated WS message patches the query cache directly and invalidates', () => {
    qc.setQueryData(['eventDocument', 'e1'], {
      id: 'e1',
      status: 'waiting_approval',
      conversation: [
        { turn: 1, action: 'request_approval', pendingApproval: true }
      ]
    });

    const invalidateSpy = vi.spyOn(qc, 'invalidateQueries');

    const wrapper = ({ children }: { children: ReactNode }) =>
      createElement(QueryClientProvider, { client: qc }, createElement(OpsControlProvider, null, children));
    renderHook(() => null, { wrapper });

    act(() => {
      wsHandler!({
        type: 'turn_updated',
        event_id: 'e1',
        turn: {
          turn: 1,
          action: 'request_approval',
          pendingApproval: false,
          approval_resolution: { outcome: 'option', option_id: 'o1' }
        }
      });
    });

    const evt = qc.getQueryData<{ conversation: Array<{ pendingApproval?: boolean; approval_resolution?: { option_id?: string } }> }>(['eventDocument', 'e1']);
    expect(evt).toBeDefined();
    expect(evt!.conversation[0].pendingApproval).toBe(false);
    expect(evt!.conversation[0].approval_resolution?.option_id).toBe('o1');
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ['eventDocument', 'e1'] });
  });

  it('T-19c: confirmApprovalDrift sends structured multi-option approval_decision', () => {
    const wrapper = ({ children }: { children: ReactNode }) =>
      createElement(QueryClientProvider, { client: qc }, createElement(OpsControlProvider, null, children));

    const { result } = renderHook(() => useOpsControl(), { wrapper });

    act(() => {
      wsHandler!({
        type: 'error',
        kind: 'sha_drift',
        event_id: 'e1',
        message: 'drift',
        live_sha: 'newsha',
        option_id: 'o1',
        approval_id: 'apv-1'
      });
    });

    expect(result.current.approvalError?.eventId).toBe('e1');

    act(() => {
      result.current.confirmApprovalDrift('e1');
    });

    expect(mockSend).toHaveBeenCalledWith({
      type: 'approval_decision',
      event_id: 'e1',
      option_id: 'o1',
      approval_id: 'apv-1',
      expected_sha: 'newsha'
    });

    // Fallback test
    act(() => {
      wsHandler!({
        type: 'error',
        kind: 'sha_drift',
        event_id: 'e2',
        message: 'drift',
        live_sha: 'oldsha'
      });
    });

    act(() => {
      result.current.confirmApprovalDrift('e2');
    });

    expect(mockSend).toHaveBeenCalledWith({
      type: 'approve',
      event_id: 'e2',
      expected_sha: 'oldsha'
    });
  });

  it('T-6a: onOpsError forwards liveSha, optionId, and approvalId into approvalError state for inline drift retry', () => {
    const wrapper = ({ children }: { children: ReactNode }) =>
      createElement(QueryClientProvider, { client: qc }, createElement(OpsControlProvider, null, children));

    const { result } = renderHook(() => useOpsControl(), { wrapper });

    act(() => {
      window.dispatchEvent(new CustomEvent('darwin:opsError', {
        detail: {
          eventId: 'evt-ops-drift',
          kind: 'sha_drift',
          message: 'HEAD SHA drifted on PR #42',
          liveSha: 'cafebabe9999',
          optionId: 'opt-merge',
          approvalId: 'apv-ops-99',
        },
      }));
    });

    expect(result.current.approvalError).toMatchObject({
      eventId: 'evt-ops-drift',
      kind: 'sha_drift',
      message: 'HEAD SHA drifted on PR #42',
      liveSha: 'cafebabe9999',
      optionId: 'opt-merge',
      approvalId: 'apv-ops-99',
    });

    fireEvent.click(screen.getByRole('button', { name: 'Confirm New SHA' }));
    expect(mockSend).toHaveBeenCalledTimes(1);
    expect(mockSend).toHaveBeenCalledWith({
      type: 'approval_decision',
      event_id: 'evt-ops-drift',
      option_id: 'opt-merge',
      approval_id: 'apv-ops-99',
      expected_sha: 'cafebabe9999',
    });
  });

  it('T-6b: confirmApprovalDrift passes updated SHA/optionId and guards against duplicate concurrent submissions while in-flight', () => {
    const wrapper = ({ children }: { children: ReactNode }) =>
      createElement(QueryClientProvider, { client: qc }, createElement(OpsControlProvider, null, children));

    const { result } = renderHook(() => useOpsControl(), { wrapper });

    act(() => {
      wsHandler!({
        type: 'error',
        kind: 'sha_drift',
        event_id: 'evt-dup',
        message: 'drift',
        live_sha: 'sha-new-1',
        option_id: 'opt-approve',
        approval_id: 'apv-dup-1',
      });
    });

    act(() => {
      result.current.confirmApprovalDrift();
      result.current.confirmApprovalDrift();
    });

    expect(mockSend).toHaveBeenCalledTimes(1);
    expect(mockSend).toHaveBeenCalledWith({
      type: 'approval_decision',
      event_id: 'evt-dup',
      option_id: 'opt-approve',
      approval_id: 'apv-dup-1',
      expected_sha: 'sha-new-1',
    });
  });

  it('C1-2: confirmApprovalDrift sends structured approval_decision payload with targetEventId and override opts', () => {
    const wrapper = ({ children }: { children: ReactNode }) =>
      createElement(QueryClientProvider, { client: qc }, createElement(OpsControlProvider, null, children));

    const { result } = renderHook(() => useOpsControl(), { wrapper });

    act(() => {
      result.current.confirmApprovalDrift('evt-override', {
        liveSha: '1234abcd',
        optionId: 'opt-2',
        approvalId: 'apv-9',
      });
    });

    expect(mockSend).toHaveBeenCalledTimes(1);
    expect(mockSend).toHaveBeenCalledWith({
      type: 'approval_decision',
      event_id: 'evt-override',
      option_id: 'opt-2',
      approval_id: 'apv-9',
      expected_sha: '1234abcd',
    });
  });

  it('C9-1a: confirmApprovalDrift while disconnected does not send WS frame or lock driftInFlightRef', () => {
    mockConnected = false;
    try {
      const wrapper = ({ children }: { children: ReactNode }) =>
        createElement(QueryClientProvider, { client: qc }, createElement(OpsControlProvider, null, children));

      const { result, rerender } = renderHook(() => useOpsControl(), { wrapper });

      act(() => {
        result.current.confirmApprovalDrift('evt-offline', {
          liveSha: 'sha-offline',
          optionId: 'approve',
          approvalId: 'apv-offline',
        });
      });

      expect(mockSend).not.toHaveBeenCalled();

      mockConnected = true;
      rerender();

      act(() => {
        result.current.confirmApprovalDrift('evt-offline', {
          liveSha: 'sha-offline',
          optionId: 'approve',
          approvalId: 'apv-offline',
        });
      });

      expect(mockSend).toHaveBeenCalledTimes(1);
      expect(mockSend).toHaveBeenCalledWith({
        type: 'approval_decision',
        event_id: 'evt-offline',
        option_id: 'approve',
        approval_id: 'apv-offline',
        expected_sha: 'sha-offline',
      });
    } finally {
      mockConnected = true;
    }
  });

  it.each([
    ['event_status_changed', { type: 'event_status_changed', event_id: 'evt-1', status: 'active' }],
    ['turn_updated', { type: 'turn_updated', event_id: 'evt-1', turn: { turn: 1, action: 'request_approval', pendingApproval: false } }],
    ['event_closed', { type: 'event_closed', event_id: 'evt-1' }],
  ])('C9-1b: after WS drift confirmation resolves via %s, subsequent confirmApprovalDrift is not dropped', (_label, wsMsg) => {
    const wrapper = ({ children }: { children: ReactNode }) =>
      createElement(QueryClientProvider, { client: qc }, createElement(OpsControlProvider, null, children));

    const { result } = renderHook(() => useOpsControl(), { wrapper });

    act(() => {
      result.current.confirmApprovalDrift('evt-1', {
        liveSha: 'sha11111',
        optionId: 'approve',
        approvalId: 'apv-1',
      });
    });
    expect(mockSend).toHaveBeenCalledTimes(1);

    act(() => {
      wsHandler!(wsMsg);
    });

    act(() => {
      result.current.confirmApprovalDrift('evt-2', {
        liveSha: 'abcd1234',
        optionId: 'approve',
        approvalId: 'apv-2',
      });
    });

    expect(mockSend).toHaveBeenCalledTimes(2);
    expect(mockSend).toHaveBeenLastCalledWith({
      type: 'approval_decision',
      event_id: 'evt-2',
      option_id: 'approve',
      approval_id: 'apv-2',
      expected_sha: 'abcd1234',
    });
  });

  it('C9-1b: after WS reconnect callback fires, subsequent confirmApprovalDrift is not dropped', () => {
    const wrapper = ({ children }: { children: ReactNode }) =>
      createElement(QueryClientProvider, { client: qc }, createElement(OpsControlProvider, null, children));

    const { result } = renderHook(() => useOpsControl(), { wrapper });

    act(() => {
      result.current.confirmApprovalDrift('evt-1', {
        liveSha: 'sha11111',
        optionId: 'approve',
        approvalId: 'apv-1',
      });
    });
    expect(mockSend).toHaveBeenCalledTimes(1);

    act(() => {
      wsReconnectHandler!();
    });

    act(() => {
      result.current.confirmApprovalDrift('evt-2', {
        liveSha: 'abcd1234',
        optionId: 'approve',
        approvalId: 'apv-2',
      });
    });

    expect(mockSend).toHaveBeenCalledTimes(2);
    expect(mockSend).toHaveBeenLastCalledWith({
      type: 'approval_decision',
      event_id: 'evt-2',
      option_id: 'approve',
      approval_id: 'apv-2',
      expected_sha: 'abcd1234',
    });
  });
});
