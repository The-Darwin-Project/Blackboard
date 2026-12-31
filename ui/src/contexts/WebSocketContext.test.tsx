// BlackBoard/ui/src/contexts/WebSocketContext.test.tsx
// @ai-rules:
// 1. [Constraint]: Tests WebSocketContext reconnect backoff, 4001/1006 guards, StrictMode remount, and latest-closure dispatch.
import { StrictMode, useState } from 'react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, act, cleanup } from '@testing-library/react';
import { WebSocketProvider, useWSConnection, useWSMessage, useWSReconnect } from './WebSocketContext';
import { useAuth, type AuthState } from './AuthContext';

vi.mock('../api/client', () => ({
  getWSAuthFailureCallback: () => mockLogout,
}));

vi.mock('./AuthContext', () => ({
  useAuth: vi.fn(),
}));

interface MockSocketLike {
  url: string;
  onopen: (() => void) | null;
  onclose: ((event: { code: number }) => void) | null;
  onmessage: ((event: { data: string }) => void) | null;
  onerror: ((err: unknown) => void) | null;
  readyState: number;
  close: () => void;
  send: () => void;
}

type TestWindow = Window & { mockWsInstances: MockSocketLike[] };

const testWindow = () => window as unknown as TestWindow;
const lastSocket = () => testWindow().mockWsInstances[testWindow().mockWsInstances.length - 1];

class MockWebSocket implements MockSocketLike {
  url: string;
  onopen: (() => void) | null = null;
  onclose: ((event: { code: number }) => void) | null = null;
  onmessage: ((event: { data: string }) => void) | null = null;
  onerror: ((err: unknown) => void) | null = null;
  readyState = 0;

  constructor(url: string) {
    this.url = url;
    testWindow().mockWsInstances.push(this);
  }
  close() { this.readyState = 3; }
  send() {}
}

// Fires onopen synchronously when assigned so reconnect-loop guards can be exercised deterministically.
class InstantOpenMockWebSocket implements MockSocketLike {
  url: string;
  private _onopen: (() => void) | null = null;
  onclose: ((event: { code: number }) => void) | null = null;
  onmessage: ((event: { data: string }) => void) | null = null;
  onerror: ((err: unknown) => void) | null = null;
  readyState = 0;

  constructor(url: string) {
    this.url = url;
    testWindow().mockWsInstances.push(this);
  }
  get onopen() { return this._onopen; }
  set onopen(handler: (() => void) | null) {
    this._onopen = handler;
    handler?.();
  }
  close() { this.readyState = 3; }
  send() {}
}

const mockLogout = vi.fn();
const mockRenewToken = vi.fn();

function makeAuthState(overrides: Partial<AuthState> = {}): AuthState {
  return {
    user: { access_token: 'valid-token' } as AuthState['user'],
    isAuthenticated: true,
    isLoading: false,
    isRenewing: false,
    authConfig: null,
    postLoginRedirect: '/',
    login: vi.fn(),
    logout: mockLogout,
    getAccessToken: () => 'valid-token',
    renewToken: mockRenewToken,
    ...overrides,
  };
}

function Probe() {
  const { connected, connectionDegraded, reconnect } = useWSConnection();
  return (
    <div>
      <div data-testid="connected">{String(connected)}</div>
      <div data-testid="degraded">{String(connectionDegraded)}</div>
      <button onClick={reconnect}>reconnect</button>
    </div>
  );
}

function MessageProbe() {
  const [received, setReceived] = useState<string | null>(null);
  useWSMessage((msg) => setReceived(JSON.stringify(msg)));
  return <div data-testid="received">{received ?? 'none'}</div>;
}

describe('WebSocketContext resilience', () => {
  const originalWebSocket = globalThis.WebSocket;

  beforeEach(() => {
    vi.clearAllMocks();
    vi.useFakeTimers();
    testWindow().mockWsInstances = [];
    globalThis.WebSocket = MockWebSocket as unknown as typeof WebSocket;
    vi.mocked(useAuth).mockReturnValue(makeAuthState());
  });

  afterEach(() => {
    vi.useRealTimers();
    globalThis.WebSocket = originalWebSocket;
    cleanup();
  });

  it('repeated 1006 closes do not trigger logout callback', () => {
    render(<WebSocketProvider><Probe /></WebSocketProvider>);
    for (let i = 0; i < 15; i++) {
      const ws = lastSocket();
      act(() => {
        ws.onclose?.({ code: 1006 });
        vi.advanceTimersByTime(10000);
      });
    }
    expect(mockLogout).not.toHaveBeenCalled();
  });

  it('10 consecutive immediate 1006 drops triggers renewToken, not logout', () => {
    render(<WebSocketProvider><Probe /></WebSocketProvider>);
    for (let i = 0; i < 10; i++) {
      const ws = lastSocket();
      act(() => {
        ws.onclose?.({ code: 1006 });
        vi.advanceTimersByTime(10000);
      });
    }
    expect(mockRenewToken).toHaveBeenCalled();
    expect(mockLogout).not.toHaveBeenCalled();
  });

  it('3 consecutive 4001 closes triggers logout callback', () => {
    render(<WebSocketProvider><Probe /></WebSocketProvider>);
    for (let i = 0; i < 3; i++) {
      const ws = lastSocket();
      act(() => {
        ws.onclose?.({ code: 4001 });
        vi.advanceTimersByTime(10000);
      });
    }
    expect(mockLogout).toHaveBeenCalled();
  });

  it('onopen right before 4001 does not reset rejection counter', () => {
    render(<WebSocketProvider><Probe /></WebSocketProvider>);
    // Simulate a server that completes the WS handshake before immediately rejecting with 4001; logout must still trigger.
    for (let i = 0; i < 3; i++) {
      const ws = lastSocket();
      act(() => {
        ws.onopen?.();
        ws.onclose?.({ code: 4001 });
        vi.advanceTimersByTime(10000);
      });
    }
    expect(mockLogout).toHaveBeenCalled();
  });

  it('onmessage resets 4001 rejection counter', () => {
    render(<WebSocketProvider><Probe /></WebSocketProvider>);
    for (let i = 0; i < 2; i++) {
      const ws = lastSocket();
      act(() => {
        ws.onclose?.({ code: 4001 });
        vi.advanceTimersByTime(10000);
      });
    }
    const ws3 = lastSocket();
    act(() => {
      ws3.onopen?.();
      ws3.onmessage?.({ data: '{}' });
    });
    for (let i = 0; i < 2; i++) {
      const ws = lastSocket();
      act(() => {
        ws.onclose?.({ code: 4001 });
        vi.advanceTimersByTime(10000);
      });
    }
    expect(mockLogout).not.toHaveBeenCalled();
  });

  it('stable connection for 1500ms resets 4001 rejection counter', () => {
    render(<WebSocketProvider><Probe /></WebSocketProvider>);
    for (let i = 0; i < 2; i++) {
      const ws = lastSocket();
      act(() => {
        ws.onclose?.({ code: 4001 });
        vi.advanceTimersByTime(10000);
      });
    }
    const ws3 = lastSocket();
    act(() => {
      ws3.onopen?.();
      vi.advanceTimersByTime(1500);
    });
    for (let i = 0; i < 2; i++) {
      const ws = lastSocket();
      act(() => {
        ws.onclose?.({ code: 4001 });
        vi.advanceTimersByTime(10000);
      });
    }
    expect(mockLogout).not.toHaveBeenCalled();
  });

  it('connectionDegraded becomes true at retry 6 and reconnect clears it', () => {
    render(<WebSocketProvider><Probe /></WebSocketProvider>);
    for (let i = 0; i < 6; i++) {
      const ws = lastSocket();
      act(() => {
        ws.onclose?.({ code: 1006 });
        vi.advanceTimersByTime(10000);
      });
    }
    expect(screen.getByTestId('degraded').textContent).toBe('true');
    act(() => { screen.getByText('reconnect').click(); });
    act(() => { lastSocket().onopen?.(); });
    expect(screen.getByTestId('degraded').textContent).toBe('false');
  });

  it('connect referential stability across AuthContext re-renders', () => {
    const { rerender } = render(<WebSocketProvider><Probe /></WebSocketProvider>);
    const initialWsCount = testWindow().mockWsInstances.length;
    vi.mocked(useAuth).mockReturnValue(makeAuthState({ isRenewing: true }));
    rerender(<WebSocketProvider><Probe /></WebSocketProvider>);
    expect(testWindow().mockWsInstances.length).toBe(initialWsCount);
  });

  it('a socket callback still functions after unmount/remount (isMountedRef reset)', () => {
    globalThis.WebSocket = InstantOpenMockWebSocket as unknown as typeof WebSocket;
    render(<StrictMode><WebSocketProvider><MessageProbe /></WebSocketProvider></StrictMode>);
    act(() => { lastSocket().onmessage?.({ data: JSON.stringify({ type: 'remount-probe' }) }); });
    expect(screen.getByTestId('received').textContent).toContain('remount-probe');
  });

  it('hung renewToken() unblocks connect() via the 20s AUTH_RENEWAL_TIMEOUT_MS safety timeout', async () => {
    mockRenewToken.mockReturnValue(new Promise(() => {}));
    render(<WebSocketProvider><Probe /></WebSocketProvider>);
    for (let i = 0; i < 10; i++) {
      const ws = lastSocket();
      await act(async () => {
        ws.onclose?.({ code: 1006 });
        await vi.advanceTimersByTimeAsync(10000);
      });
      const newWs = lastSocket();
      if (newWs !== ws) act(() => { newWs.onopen?.(); });
    }
    expect(mockRenewToken).toHaveBeenCalled();
    const wsCountWhileHung = testWindow().mockWsInstances.length;
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
    expect(testWindow().mockWsInstances.length).toBe(wsCountWhileHung);
    await act(async () => { await vi.advanceTimersByTimeAsync(20_000); });
    await act(async () => { await vi.advanceTimersByTimeAsync(10_000); });
    expect(testWindow().mockWsInstances.length).toBeGreaterThan(wsCountWhileHung);
  });

  it('invokes the latest useWSMessage and useWSReconnect closures after rerender without stale capture', () => {
    const onMsg = vi.fn();
    const onReconnect = vi.fn();

    function TagProbe({ tag }: { tag: string }) {
      useWSMessage((msg) => onMsg(tag, msg.type));
      useWSReconnect(() => onReconnect(tag));
      return null;
    }

    const { rerender } = render(<WebSocketProvider><TagProbe tag="v1" /></WebSocketProvider>);
    rerender(<WebSocketProvider><TagProbe tag="v2" /></WebSocketProvider>);

    act(() => {
      const ws1 = lastSocket();
      ws1.onmessage?.({ data: JSON.stringify({ type: 'ping-test' }) });
      ws1.onclose?.({ code: 1006 });
      vi.advanceTimersByTime(10_000);
    });
    act(() => {
      lastSocket().onopen?.();
    });

    expect(onMsg).toHaveBeenCalledWith('v2', 'ping-test');
    expect(onMsg).not.toHaveBeenCalledWith('v1', expect.anything());
    expect(onReconnect).toHaveBeenCalledWith('v2');
    expect(onReconnect).not.toHaveBeenCalledWith('v1');
  });
});
