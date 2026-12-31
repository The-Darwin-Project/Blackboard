// BlackBoard/ui/src/components/Layout.test.tsx
// @ai-rules:
// 1. [Constraint]: Tests Ops Layout degraded banner, ErrorBoundary reset, 5-pillar Header, /admin active state, Escape/overlayStack, and Cmd/Ctrl+K.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import Layout from './Layout';
import { useWSConnection } from '../contexts/WebSocketContext';
import { useAuth } from '../contexts/AuthContext';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { OpsControlProvider } from '../contexts/OpsStateContext';
import { ActiveStreamsProvider } from '../contexts/ActiveStreamsContext';
import { pushOverlayEscape } from '../utils/overlayStack';

vi.mock('../contexts/WebSocketContext', async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...(actual as object),
  useWSConnection: vi.fn(),
  useWSReconnect: vi.fn(),
  useWSMessage: vi.fn(),
  };
});

vi.mock('../contexts/AuthContext', () => ({
  useAuth: vi.fn(),
}));


vi.mock('./ops/EventChatPanel', () => ({
  default: ({ eventId }: { eventId: string }) => {
    if (eventId === 'bad-event') {
      throw new Error('Simulated panel render crash');
    }
    return <div data-testid="chat-panel">Chat for {eventId}</div>;
  },
}));
describe('Layout connection degraded banner', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(useAuth).mockReturnValue({
      isAuthenticated: true,
      isLoading: false,
      user: { profile: { email: 'test@example.com' } },
    } as never);
  });

  it('renders Retry Now button when connectionDegraded is true', () => {
    const mockReconnect = vi.fn();
    vi.mocked(useWSConnection).mockReturnValue({
      connectionDegraded: true,
      reconnect: mockReconnect,
    } as never);

    render(
      <QueryClientProvider client={new QueryClient()}><MemoryRouter>
        <OpsControlProvider>
          <ActiveStreamsProvider>
            <Layout>
              <div>content</div>
            </Layout>
          </ActiveStreamsProvider>
        </OpsControlProvider>
      </MemoryRouter></QueryClientProvider>
    );

    const retryButton = screen.getByText(/Retry Now/i);
    expect(retryButton).toBeTruthy();
    
    fireEvent.click(retryButton);
    expect(mockReconnect).toHaveBeenCalledTimes(1);
  });

  it('does not render degraded banner when connectionDegraded is false', () => {
    vi.mocked(useWSConnection).mockReturnValue({
      connectionDegraded: false,
      reconnect: vi.fn(),
    } as never);

    render(
      <QueryClientProvider client={new QueryClient()}><MemoryRouter>
        <OpsControlProvider>
          <ActiveStreamsProvider>
            <Layout>
              <div>content</div>
            </Layout>
          </ActiveStreamsProvider>
        </OpsControlProvider>
      </MemoryRouter></QueryClientProvider>
    );

    expect(screen.queryByText(/Retry Now/i)).toBeNull();
  });

  it('resets ErrorBoundary when selectedEventId changes from crashed event to new event', () => {
    vi.mocked(useWSConnection).mockReturnValue({
      connectionDegraded: false,
      reconnect: vi.fn(),
    } as never);

    // Suppress console.error from React error boundary during test
    const consoleSpy = vi.spyOn(console, 'error').mockImplementation(() => {});

    render(
      <QueryClientProvider client={new QueryClient()}><MemoryRouter>
        <OpsControlProvider>
          <ActiveStreamsProvider>
            <Layout>
              <div>content</div>
            </Layout>
          </ActiveStreamsProvider>
        </OpsControlProvider>
      </MemoryRouter></QueryClientProvider>
    );

    // Trigger selectEvent for 'bad-event' via custom event bridge
    fireEvent(window, new CustomEvent('darwin:selectEvent', { detail: 'bad-event' }));

    expect(screen.getByText(/Event panel encountered an error/i)).toBeTruthy();

    // Now switch to 'good-event' -- key change must reset ErrorBoundary
    fireEvent(window, new CustomEvent('darwin:selectEvent', { detail: 'good-event' }));

    expect(screen.queryByText(/Event panel encountered an error/i)).toBeNull();
    expect(screen.getByTestId('chat-panel')).toBeTruthy();
    expect(screen.getByText('Chat for good-event')).toBeTruthy();

    consoleSpy.mockRestore();
  });
});

describe('Layout header branding', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('renders the Darwin logo image alongside the brand text', () => {
    vi.mocked(useAuth).mockReturnValue({
      isAuthenticated: true,
      isLoading: false,
      user: { profile: { email: 'test@example.com' } },
    } as unknown as ReturnType<typeof useAuth>);
    vi.mocked(useWSConnection).mockReturnValue({
      connectionDegraded: false,
      reconnect: vi.fn(),
    } as unknown as ReturnType<typeof useWSConnection>);

    render(
      <QueryClientProvider client={new QueryClient()}><MemoryRouter>
        <OpsControlProvider>
          <ActiveStreamsProvider>
            <Layout />
          </ActiveStreamsProvider>
        </OpsControlProvider>
      </MemoryRouter></QueryClientProvider>
    );

    const logo = screen.getByAltText('Darwin');
    expect(logo.tagName).toBe('IMG');
    expect(logo.getAttribute('src')).toBe('/darwin.svg');
    expect(screen.getAllByText('Darwin').length).toBeGreaterThan(0);
  });

  it('renders 5-pillar nav, highlights Admin (not Live/Streams) on /admin, disables Alt+1, yields Escape to overlays, and opens Cmd+K palette', async () => {
    vi.mocked(useAuth).mockReturnValue({
      isAuthenticated: true,
      isLoading: false,
      user: { profile: { email: 'admin@example.com' } },
    } as unknown as ReturnType<typeof useAuth>);
    vi.mocked(useWSConnection).mockReturnValue({
      connectionDegraded: false,
      reconnect: vi.fn(),
    } as unknown as ReturnType<typeof useWSConnection>);
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      if (String(url).startsWith('/api/iam/me')) {
        return new Response(JSON.stringify({
          email: 'admin@example.com', iam_enabled: true, resolution: 'l1', iam_degraded: false,
          break_glass_eligible: false, is_platform_admin: true, enforce_onboarding: false,
          team_memberships: [], managed_team_slugs: [],
        }), { status: 200, headers: { 'Content-Type': 'application/json' } });
      }
      if (String(url).startsWith('/api/iam/inbox/count')) {
        return new Response(JSON.stringify({ count: 0 }), { status: 200, headers: { 'Content-Type': 'application/json' } });
      }
      if (String(url).startsWith('/config')) {
        return new Response(JSON.stringify({ nightwatcher: { enabled: false }, auth: { enabled: false } }), { status: 200, headers: { 'Content-Type': 'application/json' } });
      }
      return new Response(JSON.stringify([]), { status: 200, headers: { 'Content-Type': 'application/json' } });
    }));

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={['/admin']}>
          <OpsControlProvider>
            <ActiveStreamsProvider>
              <Routes>
                <Route path="*" element={<Layout />}>
                  <Route index element={<div data-testid="streams-route">streams</div>} />
                  <Route path="admin" element={<div data-testid="admin-route">admin</div>} />
                </Route>
              </Routes>
            </ActiveStreamsProvider>
          </OpsControlProvider>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    for (const label of ['Live', 'Cortex & Memory', 'History', 'Telemetry', 'TimeKeeper']) {
      expect(screen.getByRole('button', { name: label })).toBeInTheDocument();
    }

    const adminLink = await screen.findByRole('link', { name: /^Admin/i });
    expect(adminLink.getAttribute('aria-current')).toBe('page');
    expect(screen.getByRole('button', { name: 'Live' }).getAttribute('aria-current')).toBeNull();

    // Alt+1 must no longer navigate away from /admin
    fireEvent.keyDown(window, { key: '1', altKey: true });
    expect(screen.getByTestId('admin-route')).toBeInTheDocument();

    // Escape yields when an overlay is registered on overlayStack
    fireEvent(window, new CustomEvent('darwin:selectEvent', { detail: 'evt-keep' }));
    expect(screen.getByTestId('chat-panel')).toBeInTheDocument();
    const overlayEsc = vi.fn();
    const pop = pushOverlayEscape(overlayEsc, 1);
    try {
      fireEvent.keyDown(window, { key: 'Escape' });
      expect(overlayEsc).toHaveBeenCalledTimes(1);
      expect(screen.getByTestId('chat-panel')).toBeInTheDocument();
    } finally {
      pop();
    }

    // Ctrl+K opens quick-jump CommandPalette; Escape closes ONLY palette (chat panel stays open)
    fireEvent.keyDown(window, { key: 'k', ctrlKey: true });
    await waitFor(() => expect(screen.getByRole('dialog', { name: 'Quick jump' })).toBeInTheDocument());
    fireEvent.keyDown(window, { key: 'Escape' });
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Quick jump' })).not.toBeInTheDocument());
    expect(screen.getByTestId('chat-panel')).toBeInTheDocument();

    // Subsequent Escape with no open overlay closes chat-panel
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(screen.queryByTestId('chat-panel')).not.toBeInTheDocument();
  });

  it('hides Admin link in Header and /admin in CommandPalette for non-admin users', async () => {
    vi.mocked(useAuth).mockReturnValue({
      isAuthenticated: true,
      isLoading: false,
      user: { profile: { email: 'user@example.com' } },
    } as unknown as ReturnType<typeof useAuth>);
    vi.mocked(useWSConnection).mockReturnValue({
      connectionDegraded: false,
      reconnect: vi.fn(),
    } as unknown as ReturnType<typeof useWSConnection>);
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      if (String(url).startsWith('/api/iam/me')) {
        return new Response(JSON.stringify({
          email: 'user@example.com', iam_enabled: true, resolution: 'l1', iam_degraded: false,
          break_glass_eligible: false, is_platform_admin: false, enforce_onboarding: false,
          team_memberships: [], managed_team_slugs: [],
        }), { status: 200, headers: { 'Content-Type': 'application/json' } });
      }
      if (String(url).startsWith('/config')) {
        return new Response(JSON.stringify({ nightwatcher: { enabled: false }, auth: { enabled: false } }), { status: 200, headers: { 'Content-Type': 'application/json' } });
      }
      return new Response(JSON.stringify([]), { status: 200, headers: { 'Content-Type': 'application/json' } });
    }));

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={['/']}>
          <OpsControlProvider>
            <ActiveStreamsProvider>
              <Layout />
            </ActiveStreamsProvider>
          </OpsControlProvider>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await waitFor(() => expect(screen.getByRole('button', { name: 'Live' })).toBeInTheDocument());
    expect(screen.queryByRole('link', { name: /^Admin/i })).toBeNull();
    fireEvent.keyDown(window, { key: 'k', ctrlKey: true });
    await waitFor(() => expect(screen.getByRole('dialog', { name: 'Quick jump' })).toBeInTheDocument());
    expect(screen.queryByRole('option', { name: /^Admin/i })).toBeNull();
  });
});
