// BlackBoard/ui/src/components/workspace/__tests__/workspace-layout.test.tsx
// @ai-rules:
// 1. [Pattern]: Isolates WorkspaceLayout routing, shortcuts, degraded WS banner, and Escape overlay yield with mocked children.
// 2. [Constraint]: Close Session is tested via WorkspaceHeader mock (not WorkspaceCenterStage).
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { MemoryRouter, Routes, Route, useLocation, useNavigationType } from 'react-router-dom';
import WorkspaceLayout from '../WorkspaceLayout';
import * as OpsStateContext from '../../../contexts/OpsStateContext';
import * as WebSocketContext from '../../../contexts/WebSocketContext';
import { pushOverlayEscape } from '../../../utils/overlayStack';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

vi.mock('../../ui/CommandPalette', () => ({
  default: () => <div data-testid="command-palette-stub" />,
}));

vi.mock('../WorkspaceHeader', () => ({
  default: ({ onToggleSessions, onToggleInspector, onDeselectEvent }: {
    onToggleSessions: () => void;
    onToggleInspector: () => void;
    onDeselectEvent?: () => void;
  }) => (
    <header data-testid="workspace-header">
      <button data-testid="btn-toggle-sessions" onClick={onToggleSessions}>Toggle Sessions</button>
      <button data-testid="btn-toggle-inspector" onClick={onToggleInspector}>Toggle Inspector</button>
      <button data-testid="btn-close-session" onClick={onDeselectEvent}>Close</button>
      <a href="/" data-testid="link-to-ops">Ops Center</a>
    </header>
  ),
}));

vi.mock('../WorkspaceSessionsHub', () => ({
  default: ({ isOpen, onNewTask }: { isOpen: boolean; onNewTask: () => void }) => (
    isOpen ? (
      <aside data-testid="workspace-sessions-hub">
        Sessions Hub
        <button data-testid="btn-evict" onClick={onNewTask}>Evict</button>
      </aside>
    ) : null
  ),
}));

vi.mock('../WorkspaceCenterStage', () => ({
  default: ({ selectedEventId }: { selectedEventId: string | null }) => (
    <main data-testid="workspace-center-stage">Center Stage: {selectedEventId || 'none'}</main>
  ),
}));

function LocationProbe() {
  const { pathname } = useLocation();
  const navType = useNavigationType();
  return <div data-testid="location" data-nav-type={navType}>{pathname}</div>;
}

vi.mock('../WorkspaceInspector', () => ({
  default: ({ isOpen }: { isOpen: boolean }) => (
    isOpen ? <aside data-testid="workspace-inspector">Inspector Drawer</aside> : null
  ),
}));

describe('WorkspaceLayout (T-2, T-3, T-4, T-14, T-15)', () => {
  let queryClient: QueryClient;
  const mockSelectEvent = vi.fn();
  const mockDeselectEvent = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    vi.spyOn(OpsStateContext, 'useOpsControl').mockReturnValue({
      selectedEventId: 'evt-initial', selectEvent: mockSelectEvent, deselectEvent: mockDeselectEvent,
      registeredAgents: [], ephemeralAgents: [], kargoStages: [], kargoEventResult: null,
      contentTiles: [], hotspotTileId: null, setHotspot: vi.fn(), openContentTile: vi.fn(),
      closeContentTile: vi.fn(), autoHotspot: false, toggleAutoHotspot: vi.fn(), connected: true, send: vi.fn(),
    } as never);
    Object.defineProperty(window, 'innerWidth', { writable: true, configurable: true, value: 1200 });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  const renderLayout = (initialRoute = '/workspace') => render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialRoute]}>
        <LocationProbe />
        <Routes>
          <Route path="/workspace" element={<WorkspaceLayout />} />
          <Route path="/workspace/:eventId" element={<WorkspaceLayout />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );

  it('T-2: mounts isolated shell without Layout.tsx or 12 Ops tabs', () => {
    renderLayout('/workspace');
    expect(screen.getByTestId('workspace-header')).toBeInTheDocument();
    expect(screen.getByTestId('workspace-sessions-hub')).toBeInTheDocument();
    expect(screen.getByTestId('workspace-center-stage')).toBeInTheDocument();
    expect(screen.queryByText('Streams')).not.toBeInTheDocument();
    expect(screen.queryByText('Topology')).not.toBeInTheDocument();
    expect(screen.queryByText('Guide')).not.toBeInTheDocument();
    expect(screen.queryByText('TimeKeeper')).not.toBeInTheDocument();
  });

  it('T-3: keyboard shortcut (Cmd+B / Ctrl+B) toggles left Sessions panel', () => {
    renderLayout('/workspace');
    expect(screen.getByTestId('workspace-sessions-hub')).toBeInTheDocument();
    fireEvent.keyDown(window, { key: 'b', metaKey: true });
    expect(screen.queryByTestId('workspace-sessions-hub')).not.toBeInTheDocument();
    fireEvent.keyDown(window, { key: 'b', ctrlKey: true });
    expect(screen.getByTestId('workspace-sessions-hub')).toBeInTheDocument();
  });

  it('T-4: keyboard shortcut (Cmd+J / Ctrl+J) toggles right Inspector panel', () => {
    renderLayout('/workspace');
    expect(screen.getByTestId('workspace-inspector')).toBeInTheDocument();
    fireEvent.keyDown(window, { key: 'j', metaKey: true });
    expect(screen.queryByTestId('workspace-inspector')).not.toBeInTheDocument();
    fireEvent.keyDown(window, { key: 'j', ctrlKey: true });
    expect(screen.getByTestId('workspace-inspector')).toBeInTheDocument();
  });

  it('T-14: route param :eventId synchronizes with session selection on mount', () => {
    renderLayout('/workspace/evt-param-999');
    expect(mockSelectEvent).toHaveBeenCalledWith('evt-param-999');
  });

  it('T-15: responsive resize auto-collapses sidebars on small screens (<1024px)', () => {
    renderLayout('/workspace');
    window.innerWidth = 900;
    fireEvent(window, new Event('resize'));
    expect(screen.queryByTestId('workspace-sessions-hub')).not.toBeInTheDocument();
    expect(screen.queryByTestId('workspace-inspector')).not.toBeInTheDocument();
  });

  it('Escape key triggers deselectEvent when focus is outside text inputs', () => {
    renderLayout('/workspace/evt-param-999');
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(mockDeselectEvent).toHaveBeenCalled();
    mockDeselectEvent.mockClear();

    const input = document.createElement('input');
    document.body.appendChild(input);
    input.focus();
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(mockDeselectEvent).not.toHaveBeenCalled();
    document.body.removeChild(input);
  });

  it('passes onDeselectEvent to WorkspaceHeader: Close Session replaces route with /workspace', () => {
    renderLayout('/workspace/evt-param-999');
    fireEvent.click(screen.getByTestId('btn-close-session'));
    expect(mockDeselectEvent).toHaveBeenCalled();
    expect(screen.getByTestId('location').textContent).toBe('/workspace');
    expect(screen.getByTestId('location').getAttribute('data-nav-type')).toBe('REPLACE');
  });

  it('eviction / new-task deselect replaces history so Back does not return to the evicted session', () => {
    renderLayout('/workspace/evt-param-999');
    fireEvent.click(screen.getByTestId('btn-evict'));
    expect(screen.getByTestId('location').textContent).toBe('/workspace');
    expect(screen.getByTestId('location').getAttribute('data-nav-type')).toBe('REPLACE');
  });

  it('does not apply select-none on root container, restoring native text selection across workspace', () => {
    const { container } = renderLayout('/workspace');
    const root = container.querySelector('.h-screen') as HTMLElement | null;
    expect(root).toBe(screen.getByTestId('workspace-layout'));
    expect(root!.className).not.toContain('select-none');
  });

  it('renders ConnectionDegradedBanner and triggers reconnect on Retry Now', () => {
    const reconnect = vi.fn();
    vi.spyOn(WebSocketContext, 'useWSConnection').mockReturnValue({
      connected: false, reconnecting: true, connectionDegraded: true, send: vi.fn(), reconnect,
    });
    renderLayout('/workspace/evt-param-999');
    expect(screen.getByText(/Connection lost\. Reconnecting/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Retry Now' }));
    expect(reconnect).toHaveBeenCalledTimes(1);
  });

  it('Escape yields without deselecting session when an overlay is registered on overlayStack', () => {
    renderLayout('/workspace/evt-param-999');
    mockDeselectEvent.mockClear();
    const onOverlayEscape = vi.fn();
    const pop = pushOverlayEscape(onOverlayEscape, 1);
    try {
      fireEvent.keyDown(window, { key: 'Escape' });
      expect(onOverlayEscape).toHaveBeenCalledTimes(1);
      expect(mockDeselectEvent).not.toHaveBeenCalled();
    } finally {
      pop();
    }
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(mockDeselectEvent).toHaveBeenCalled();
  });

  it('Escape still deselects when the only overlay entry declines via shouldHandle', () => {
    renderLayout('/workspace/evt-param-999');
    mockDeselectEvent.mockClear();
    const onOverlayEscape = vi.fn();
    const pop = pushOverlayEscape(onOverlayEscape, 1, () => false);
    try {
      fireEvent.keyDown(window, { key: 'Escape' });
      expect(onOverlayEscape).not.toHaveBeenCalled();
      expect(mockDeselectEvent).toHaveBeenCalled();
      expect(screen.getByTestId('location').textContent).toBe('/workspace');
      expect(screen.getByTestId('location').getAttribute('data-nav-type')).toBe('REPLACE');
    } finally {
      pop();
    }
  });
});
