// BlackBoard/ui/src/components/workspace/__tests__/workspace-inspector.test.tsx
// @ai-rules:
// 1. [Pattern]: Unit tests for WorkspaceInspector tabs, state indicators, and floating stream integration.
// 2. [Contract]: Verifies active stream badge rendering and onOpenStream floating window triggers.
// 3. [Pattern]: PlanProgress is mocked as a probe exposing the activeAgentRoles it receives; usePlanState/canonicalRole are REAL
//    (they live in hooks/usePlanState.ts and utils/planState.ts), so role normalization is exercised end to end.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, within, waitFor } from '@testing-library/react';
import WorkspaceInspector from '../WorkspaceInspector';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import * as OpsStateContext from '../../../contexts/OpsStateContext';
import * as ActiveStreamsContextModule from '../../../contexts/activeStreamsStore';
import * as WorkspaceScopeContext from '../../../contexts/WorkspaceScopeContext';
import * as clientApi from '../../../api/client';
import * as queueHook from '../../../hooks/useQueue';
import { DOMAIN_COLORS } from '../../../constants/colors';

// jsdom normalises inline colours to rgb(); convert the hex constants the same way for comparison.
const rgb = (hex: string) => {
  const probe = document.createElement('span');
  probe.style.color = hex;
  return probe.style.color;
};

// Mock child tabs
vi.mock('../../PlanProgress', () => ({
  default: ({ conversation, onOpenStream, activeAgentRoles }: {
    conversation: unknown[];
    onOpenStream?: (role: string) => void;
    activeAgentRoles?: Set<string>;
  }) => (
    <div data-testid="plan-progress">
      <span>Plan with {conversation?.length || 0} turns</span>
      <span data-testid="plan-active-roles">{[...(activeAgentRoles ?? [])].sort().join(',')}</span>
      {onOpenStream && (
        <button
          data-testid="mock-stream-trigger"
          onClick={() => onOpenStream('developer')}
        >
          Trigger Dev Activity
        </button>
      )}
    </div>
  ),
}));

vi.mock('../WorkspaceDiffViewer', () => ({
  default: ({ diffs }: { diffs: string[] }) => (
    <div data-testid="workspace-diff-viewer">Diffs: {diffs?.length || 0}</div>
  ),
}));

vi.mock('../WorkspaceSwarmPanel', () => ({
  default: () => <div data-testid="workspace-swarm-panel">Swarm Panel</div>,
}));

vi.mock('../../CiContextCard', () => ({
  default: ({ context }: { context: { cnv_version?: string } }) => (
    <div data-testid="ci-context-card">CI {context.cnv_version}</div>
  ),
}));

vi.mock('../../ActivityStream', () => ({
  default: () => <div data-testid="activity-stream">Activity Logs</div>,
}));

describe('WorkspaceInspector (T-8 & Tabs)', () => {
  let queryClient: QueryClient;

  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });

    vi.spyOn(queueHook, 'useEventDocument').mockReturnValue({
      data: {
        id: 'evt-123',
        service: 'order-service',
        status: 'active',
        source: 'gitlab',
        created_by_email: 'alice@example.com',
        token_usage: {
          total_tokens: 5000,
          input_tokens: 3000,
          output_tokens: 1500,
          thinking_tokens: 500,
          cached_tokens: 0,
          calls: 2,
        },
        conversation: [
          {
            turn: 1,
            actor: 'developer',
            action: 'plan',
            timestamp: 1700000000,
            taskForAgent: {
              steps: [
                { id: '1', agent: 'developer', summary: 'Check codebase' },
              ],
            },
          },
          {
            turn: 2,
            actor: 'developer',
            action: 'tool_result',
            timestamp: 1700000001,
            result: '```diff\ndiff --git a/file b/file\n@@ -1 +1 @@\n-a\n+b\n```',
          },
        ],
      },
      isLoading: false,
      isError: false,
    } as never);

    vi.spyOn(OpsStateContext, 'useOpsControl').mockReturnValue({
      registeredAgents: [],
      ephemeralAgents: [],
      selectedEventId: 'evt-123',
      selectEvent: vi.fn(),
      deselectEvent: vi.fn(),
      kargoStages: [],
      kargoEventResult: null,
      contentTiles: [],
      hotspotTileId: null,
      setHotspot: vi.fn(),
      openContentTile: vi.fn(),
      closeContentTile: vi.fn(),
      autoHotspot: false,
      toggleAutoHotspot: vi.fn(),
      connected: true,
      send: vi.fn(),
    } as never);

    vi.spyOn(ActiveStreamsContextModule, 'useActiveStreamsSafe').mockReturnValue({
      activeStreams: {},
    });
  });

  const renderComponent = (props: {
    isOpen?: boolean;
    onClose?: () => void;
    selectedEventId?: string | null;
  } = {}) => {
    const ui = (p: typeof props) => (
      <QueryClientProvider client={queryClient}>
        <WorkspaceInspector
          isOpen={p.isOpen ?? true}
          onClose={p.onClose || vi.fn()}
          selectedEventId={p.selectedEventId ?? 'evt-123'}
        />
      </QueryClientProvider>
    );
    const result = render(ui(props));
    return { ...result, rerenderWith: (next: typeof props) => result.rerender(ui(next)) };
  };

  it('renders tab buttons (Plan, Diffs, Swarm, Logs) and allows switching between them', () => {
    renderComponent({ isOpen: true });

    // Verify tabs are available
    const planTab = screen.getByRole('button', { name: /plan/i });
    const diffsTab = screen.getByRole('button', { name: /diff/i });
    const swarmTab = screen.getByRole('button', { name: /swarm/i });
    const logsTab = screen.getByRole('button', { name: /log|stream/i });

    expect(planTab).toBeInTheDocument();
    expect(diffsTab).toBeInTheDocument();
    expect(swarmTab).toBeInTheDocument();
    expect(logsTab).toBeInTheDocument();

    // Default tab or clicking Plan
    fireEvent.click(planTab);
    expect(screen.getByTestId('plan-progress')).toBeInTheDocument();

    // Switch to Diffs
    fireEvent.click(diffsTab);
    expect(screen.getByTestId('workspace-diff-viewer')).toBeInTheDocument();

    // Switch to Swarm
    fireEvent.click(swarmTab);
    expect(screen.getByTestId('workspace-swarm-panel')).toBeInTheDocument();

    // Switch to Logs
    fireEvent.click(logsTab);
    expect(screen.getByTestId('activity-stream')).toBeInTheDocument();
  });

  it('renders nothing or collapsed state when isOpen is false', () => {
    const { container } = renderComponent({ isOpen: false });
    // When closed, either container is empty or hidden
    expect(container.querySelector('[data-testid="workspace-diff-viewer"]')).toBeNull();
  });

  it('renders session overview details, token telemetry, and fallback message when no plan is present', () => {
    // Override eventDoc to have conversation turns but NO structured plan
    vi.spyOn(queueHook, 'useEventDocument').mockReturnValue({
      data: {
        id: 'evt-1528dc00',
        service: 'general',
        status: 'active',
        source: 'chat',
        created_by_email: 'dhansis@redhat.com',
        token_usage: {
          total_tokens: 12500,
          input_tokens: 8000,
          output_tokens: 3500,
          thinking_tokens: 1000,
          cached_tokens: 0,
          calls: 4,
        },
        conversation: [
          {
            turn: 1,
            actor: 'user',
            action: 'message',
            timestamp: 1700000000,
            message: 'Please review and edit guide',
          },
        ],
      },
      isLoading: false,
      isError: false,
    } as never);

    renderComponent({ isOpen: true, selectedEventId: 'evt-1528dc00' });

    // Verify session overview card rendered
    expect(screen.getByText('general')).toBeInTheDocument();
    expect(screen.getByText('dhansis@redhat.com')).toBeInTheDocument();
    expect(screen.getByText('12.5K')).toBeInTheDocument(); // token formatting
    expect(screen.getByText('4 calls')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Copy Event ID' })).toBeInTheDocument();

    // Verify Plan tab fallback renders friendly message instead of returning null
    expect(screen.getByText('No execution plan for this session')).toBeInTheDocument();
    expect(screen.getByText(/Structured execution plans appear here/i)).toBeInTheDocument();
  });
  describe('session overview', () => {
    const mockDoc = (over: Record<string, unknown>) =>
      vi.spyOn(queueHook, 'useEventDocument').mockReturnValue({
        data: {
          id: 'evt-ov',
          service: 'overview-svc',
          status: 'active',
          source: 'chat',
          conversation: [],
          ...over,
        },
        isLoading: false,
        isError: false,
      } as never);

    it.each([
      ['absent', {}],
      ['zero total', { token_usage: { total_tokens: 0, input_tokens: 0, output_tokens: 0, thinking_tokens: 0, cached_tokens: 0, calls: 0 } }],
    ])('hides the token telemetry when token_usage is %s', (_label, over) => {
      mockDoc(over);
      renderComponent({ selectedEventId: 'evt-ov' });
      expect(screen.getByText('overview-svc')).toBeInTheDocument();
      expect(screen.queryByText('Tokens')).not.toBeInTheDocument();
      expect(screen.queryByText(/calls/)).not.toBeInTheDocument();
    });

    it('shows the live marker only while the session is not closed', () => {
      mockDoc({ token_usage: { total_tokens: 100, input_tokens: 100, calls: 1 } });
      const { unmount } = renderComponent({ selectedEventId: 'evt-ov' });
      expect(screen.getByText('live')).toBeInTheDocument();
      unmount();

      mockDoc({ status: 'closed', token_usage: { total_tokens: 100, input_tokens: 100, calls: 1 } });
      renderComponent({ selectedEventId: 'evt-ov' });
      expect(screen.queryByText('live')).not.toBeInTheDocument();
    });

    it('prefers evidence.triggered_by over created_by_email', () => {
      mockDoc({
        created_by_email: 'creator@example.com',
        event: { evidence: { triggered_by: 'trigger@example.com' } },
      });
      renderComponent({ selectedEventId: 'evt-ov' });
      expect(screen.getByText('trigger@example.com')).toBeInTheDocument();
      expect(screen.queryByText('creator@example.com')).not.toBeInTheDocument();
    });

    it('falls back to created_by_email when triggered_by is absent or null', () => {
      mockDoc({ created_by_email: 'creator@example.com', event: { evidence: { triggered_by: null } } });
      renderComponent({ selectedEventId: 'evt-ov' });
      expect(screen.getByText('creator@example.com')).toBeInTheDocument();
    });

    it('renders no triggering user when neither identity is present', () => {
      mockDoc({});
      renderComponent({ selectedEventId: 'evt-ov' });
      expect(screen.queryByText(/@/)).not.toBeInTheDocument();
    });

    it('renders the CI context card when evidence.ci_context is present and omits it otherwise', () => {
      mockDoc({ event: { evidence: { ci_context: { cnv_version: '4.22' } } } });
      const { unmount } = renderComponent({ selectedEventId: 'evt-ov' });
      expect(screen.getByTestId('ci-context-card').textContent).toBe('CI 4.22');
      unmount();

      mockDoc({ event: { evidence: {} } });
      renderComponent({ selectedEventId: 'evt-ov' });
      expect(screen.queryByTestId('ci-context-card')).not.toBeInTheDocument();
    });

    it('collapses and expands the overview card', () => {
      mockDoc({ created_by_email: 'creator@example.com' });
      renderComponent({ selectedEventId: 'evt-ov' });
      expect(screen.getByText('creator@example.com')).toBeInTheDocument();
      fireEvent.click(screen.getByRole('button', { name: /overview-svc/ }));
      expect(screen.queryByText('creator@example.com')).not.toBeInTheDocument();
    });

    it.each(['constructor', '__proto__', 'weird'])('renders unknown/prototype domain %s with the casual fallback color', (domain) => {
      mockDoc({ event: { evidence: { brain_domain: domain } } });
      renderComponent({ selectedEventId: 'evt-ov' });
      const badge = screen.getByText(domain);
      expect(badge.style.color).toBe(rgb(DOMAIN_COLORS.casual.text));
    });

    it('lowercases the domain and applies its palette (case-insensitive)', () => {
      mockDoc({ event: { evidence: { brain_domain: 'CHAOTIC' } } });
      renderComponent({ selectedEventId: 'evt-ov' });
      const badge = screen.getByText('chaotic');
      expect(badge.style.color).toBe(rgb(DOMAIN_COLORS.chaotic.text));
      expect(badge.style.color).not.toBe(rgb(DOMAIN_COLORS.casual.text));
    });

    it('prefers brain_domain over evidence.domain', () => {
      mockDoc({ event: { evidence: { brain_domain: 'complex', domain: 'disorder' } } });
      renderComponent({ selectedEventId: 'evt-ov' });
      expect(screen.getByText('complex').style.color).toBe(rgb(DOMAIN_COLORS.complex.text));
      expect(screen.queryByText('disorder')).not.toBeInTheDocument();
    });

    it.each(['disorder', 'complicated'] as const)(
      'falls back to evidence.domain (%s) when brain_domain is absent',
      (domain) => {
        for (const brain of [null, undefined, '']) {
          mockDoc({ event: { evidence: { brain_domain: brain, domain } } });
          const { unmount } = renderComponent({ selectedEventId: 'evt-ov' });
          const badge = screen.getByText(domain);
          expect(badge.style.color).toBe(rgb(DOMAIN_COLORS[domain].text));
          unmount();
        }
      },
    );

    it.each([
      ['both null', { brain_domain: null, domain: null }],
      ['both undefined', {}],
    ])("defaults to 'disorder' when brain_domain and evidence.domain are %s", (_label, evidence) => {
      mockDoc({ event: { evidence } });
      renderComponent({ selectedEventId: 'evt-ov' });
      expect(screen.getByText('disorder').style.color).toBe(rgb(DOMAIN_COLORS.disorder.text));
    });

    it("defaults to 'disorder' when the event has no evidence at all", () => {
      mockDoc({});
      renderComponent({ selectedEventId: 'evt-ov' });
      expect(screen.getByText('disorder').style.color).toBe(rgb(DOMAIN_COLORS.disorder.text));
    });

    it('includes tool_use_tokens in the token breakdown bar and legend', () => {
      mockDoc({
        token_usage: {
          total_tokens: 1000, input_tokens: 600, output_tokens: 0, thinking_tokens: 0,
          cached_tokens: 0, tool_use_tokens: 400, calls: 2,
        },
      });
      const { container } = renderComponent({ selectedEventId: 'evt-ov' });
      expect(screen.getByText('Tools')).toBeInTheDocument();
      expect(screen.getByText('400')).toBeInTheDocument();
      const segment = Array.from(container.querySelectorAll<HTMLElement>('div[style]'))
        .find(el => el.style.width === '40%');
      expect(segment).toBeDefined();
      expect(segment!.style.background).toBe(rgb('#38bdf8'));
    });
  });

  it('does not apply select-none on the inspector <aside>, keeping text selectable', () => {
    const { container } = renderComponent();
    const aside = container.querySelector('aside');
    expect(aside).not.toBeNull();
    expect(aside!.className).not.toContain('select-none');
  });

  describe('ambient activity beacon and floating stream window', () => {
    it('shows the ambient activity beacon on Plan tab when an active agent stream exists', () => {
      vi.spyOn(ActiveStreamsContextModule, 'useActiveStreamsSafe').mockReturnValue({
        activeStreams: {
          'developer:evt-123': {
            actor: 'developer',
            eventId: 'evt-123',
            isActive: true,
            messages: ['Running tests...'],
          },
        },
      });

      renderComponent({ selectedEventId: 'evt-123' });

      expect(screen.getByTestId('plan-tab-activity-beacon')).toBeInTheDocument();
    });

    it('opens hoisted FloatingWindow on openStream, persists it across tab switches, and closes it', () => {
      vi.spyOn(ActiveStreamsContextModule, 'useActiveStreamsSafe').mockReturnValue({
        activeStreams: {
          'developer:evt-123': {
            actor: 'developer',
            eventId: 'evt-123',
            isActive: true,
            messages: ['Compiling typescript...'],
          },
        },
      });

      renderComponent({ selectedEventId: 'evt-123' });

      // Initially no floating window
      expect(screen.queryByTestId('floating-window')).not.toBeInTheDocument();

      // Trigger open stream from child component
      const streamBtn = screen.getByTestId('mock-stream-trigger');
      fireEvent.click(streamBtn);

      // Floating window is mounted
      expect(screen.getByTestId('floating-window')).toBeInTheDocument();
      expect(within(screen.getByTestId('floating-window')).getByText('developer')).toBeInTheDocument();

      // Switch to Diffs tab
      const diffsTab = screen.getByRole('button', { name: /^Diffs/ });
      fireEvent.click(diffsTab);
      expect(screen.getByTestId('workspace-diff-viewer')).toBeInTheDocument();

      // Floating window persists across tab switch!
      expect(screen.getByTestId('floating-window')).toBeInTheDocument();

      // Close floating window via close button
      const closeBtn = screen.getByRole('button', { name: 'Close' });
      fireEvent.click(closeBtn);
      expect(screen.queryByTestId('floating-window')).not.toBeInTheDocument();
    });

    const mockStreams = (activeStreams: Record<string, { actor: string; eventId: string; isActive: boolean; messages: string[] }>) =>
      vi.spyOn(ActiveStreamsContextModule, 'useActiveStreamsSafe').mockReturnValue({ activeStreams });
    const mockAgents = (agents: Array<Record<string, unknown>>) =>
      vi.spyOn(OpsStateContext, 'useOpsControlSafe').mockReturnValue({ agents } as never);
    const activeRoles = () => screen.getByTestId('plan-active-roles').textContent;

    it('does not show the beacon (and passes no active roles) for an inactive stream that still has buffered messages', () => {
      mockStreams({
        'developer:evt-123': { actor: 'developer', eventId: 'evt-123', isActive: false, messages: ['finished output'] },
      });
      renderComponent({ selectedEventId: 'evt-123' });
      expect(screen.queryByTestId('plan-tab-activity-beacon')).not.toBeInTheDocument();
      expect(activeRoles()).toBe('');
    });

    it('does not show the beacon for an active stream that belongs to a different event', () => {
      mockStreams({
        'developer:evt-999': { actor: 'developer', eventId: 'evt-999', isActive: true, messages: ['other event'] },
      });
      renderComponent({ selectedEventId: 'evt-123' });
      expect(screen.queryByTestId('plan-tab-activity-beacon')).not.toBeInTheDocument();
      expect(activeRoles()).toBe('');
    });

    it('canonicalizes stream actors (case + hyphen) into the active roles passed to PlanProgress', () => {
      mockStreams({
        'Code-Reviewer:evt-123': { actor: 'Code-Reviewer', eventId: 'evt-123', isActive: true, messages: [] },
        'QE:evt-123': { actor: 'QE', eventId: 'evt-123', isActive: true, messages: [] },
      });
      renderComponent({ selectedEventId: 'evt-123' });
      expect(activeRoles()).toBe('code_reviewer,qe');
      expect(screen.getByTestId('plan-tab-activity-beacon')).toBeInTheDocument();
    });

    it('falls back to busy opsControl.agents bound to the selected event (current_role, then role, then agent_id)', () => {
      mockAgents([
        { agent_id: 'a1', role: 'ignored', current_role: 'Architect', busy: true, bound_event_id: 'evt-123' },
        { agent_id: 'a2', role: 'sys-admin', busy: true, bound_event_id: 'evt-123' },
        { agent_id: 'Developer', busy: true, bound_event_id: 'evt-123' },
      ]);
      renderComponent({ selectedEventId: 'evt-123' });
      expect(activeRoles()).toBe('architect,developer,sys_admin');
      expect(screen.getByTestId('plan-tab-activity-beacon')).toBeInTheDocument();
    });

    it('ignores opsControl.agents that are idle or bound to another event', () => {
      mockAgents([
        { agent_id: 'a1', role: 'developer', busy: false, bound_event_id: 'evt-123' },
        { agent_id: 'a2', role: 'qe', busy: true, bound_event_id: 'evt-999' },
        { agent_id: 'a3', role: 'architect', busy: true, bound_event_id: null },
      ]);
      renderComponent({ selectedEventId: 'evt-123' });
      expect(activeRoles()).toBe('');
      expect(screen.queryByTestId('plan-tab-activity-beacon')).not.toBeInTheDocument();
    });

    it('lights the beacon for a busy ephemeral agent (present in registeredAgents) matching current_event_id', () => {
      vi.spyOn(OpsStateContext, 'useOpsControlSafe').mockReturnValue({
        registeredAgents: [
          { agent_id: 'pod-qe', role: 'qe', current_role: 'qe', busy: true, ephemeral: true, current_event_id: 'evt-123' },
        ],
        ephemeralAgents: [
          { agent_id: 'pod-qe', role: 'qe', current_role: 'qe', busy: true, ephemeral: true, current_event_id: 'evt-123' },
        ],
      } as never);
      renderComponent({ selectedEventId: 'evt-123' });
      expect(activeRoles()).toBe('qe');
      expect(screen.getByTestId('plan-tab-activity-beacon')).toBeInTheDocument();
    });

    it('lights the beacon for a busy agent whose current_event_id matches the selected event', () => {
      mockAgents([{ agent_id: 'a1', role: 'developer', busy: true, current_event_id: 'evt-123', bound_event_id: null }]);
      renderComponent({ selectedEventId: 'evt-123' });
      expect(activeRoles()).toBe('developer');
      expect(screen.getByTestId('plan-tab-activity-beacon')).toBeInTheDocument();
    });

    it('does NOT light the beacon for a busy agent running a different event', () => {
      mockAgents([{ agent_id: 'a1', role: 'developer', busy: true, current_event_id: 'evt-999', bound_event_id: null }]);
      renderComponent({ selectedEventId: 'evt-123' });
      expect(activeRoles()).toBe('');
      expect(screen.queryByTestId('plan-tab-activity-beacon')).not.toBeInTheDocument();
    });

    it('does NOT light the beacon for an idle agent even with a stale current_role / matching event ids', () => {
      mockAgents([
        { agent_id: 'a1', role: 'developer', current_role: 'developer', busy: false, current_event_id: 'evt-123', bound_event_id: 'evt-123' },
      ]);
      renderComponent({ selectedEventId: 'evt-123' });
      expect(activeRoles()).toBe('');
      expect(screen.queryByTestId('plan-tab-activity-beacon')).not.toBeInTheDocument();
    });

    it('lights no beacon and passes no roles when no event is selected, even for busy agents with null event ids (null !== null guard)', () => {
      mockAgents([
        { agent_id: 'a1', role: 'developer', busy: true, bound_event_id: null, current_event_id: null },
        { agent_id: 'a2', role: 'qe', busy: true },
      ]);
      render(
        <QueryClientProvider client={queryClient}>
          <WorkspaceInspector isOpen onClose={vi.fn()} selectedEventId={null} />
        </QueryClientProvider>,
      );
      expect(activeRoles()).toBe('');
      expect(screen.queryByTestId('plan-tab-activity-beacon')).not.toBeInTheDocument();
    });

    it('falls back to registeredAgents when opsControl.agents is undefined (and tolerates both being absent)', () => {
      vi.spyOn(OpsStateContext, 'useOpsControlSafe').mockReturnValue({
        agents: undefined,
        registeredAgents: [{ agent_id: 'a1', role: 'qe', busy: true, current_event_id: 'evt-123' }],
      } as never);
      const first = renderComponent({ selectedEventId: 'evt-123' });
      expect(activeRoles()).toBe('qe');
      first.unmount();

      vi.spyOn(OpsStateContext, 'useOpsControlSafe').mockReturnValue({ agents: undefined, registeredAgents: undefined } as never);
      renderComponent({ selectedEventId: 'evt-123' });
      expect(activeRoles()).toBe('');
      expect(screen.queryByTestId('plan-tab-activity-beacon')).not.toBeInTheDocument();
    });

    it('does not throw when opsControl itself is null', () => {
      vi.spyOn(OpsStateContext, 'useOpsControlSafe').mockReturnValue(null as never);
      renderComponent({ selectedEventId: 'evt-123' });
      expect(activeRoles()).toBe('');
    });

    it('treats a busy agent with an empty role/agent_id as no role (no empty-string role leaks)', () => {
      mockAgents([{ agent_id: '', role: '', current_role: null, busy: true, bound_event_id: 'evt-123' }]);
      renderComponent({ selectedEventId: 'evt-123' });
      expect(activeRoles()).toBe('');
      expect(screen.queryByTestId('plan-tab-activity-beacon')).not.toBeInTheDocument();
    });

    it('streams the matching agent messages into the floating window', () => {
      mockStreams({
        'developer:evt-123': { actor: 'developer', eventId: 'evt-123', isActive: true, messages: ['Compiling typescript...', 'Tests passing'] },
        'qe:evt-123': { actor: 'qe', eventId: 'evt-123', isActive: true, messages: ['qe-only line'] },
        'developer:evt-999': { actor: 'developer', eventId: 'evt-999', isActive: true, messages: ['other-event line'] },
      });
      renderComponent({ selectedEventId: 'evt-123' });
      fireEvent.click(screen.getByTestId('mock-stream-trigger'));

      const win = screen.getByTestId('floating-window');
      expect(win.textContent).toContain('Compiling typescript...');
      expect(win.textContent).toContain('Tests passing');
      expect(win.textContent).not.toContain('qe-only line');
      expect(win.textContent).not.toContain('other-event line');
    });

    it('selects the stream matching BOTH actor and eventId even when non-matching streams are enumerated first', () => {
      mockStreams({
        'a-other-actor-same-event': { actor: 'qe', eventId: 'evt-123', isActive: true, messages: ['wrong actor'] },
        'b-same-actor-other-event': { actor: 'developer', eventId: 'evt-999', isActive: true, messages: ['wrong event'] },
        'c-match': { actor: 'developer', eventId: 'evt-123', isActive: true, messages: ['the right one'] },
      });
      renderComponent({ selectedEventId: 'evt-123' });
      fireEvent.click(screen.getByTestId('mock-stream-trigger'));
      const text = screen.getByTestId('floating-window').textContent ?? '';
      expect(text).toContain('the right one');
      expect(text).not.toContain('wrong actor');
      expect(text).not.toContain('wrong event');
    });

    it('shows Idle (no cross-agent/cross-event leak) when only non-matching streams exist', () => {
      mockStreams({
        'p': { actor: 'qe', eventId: 'evt-123', isActive: true, messages: ['wrong actor'] },
        'q': { actor: 'developer', eventId: 'evt-999', isActive: true, messages: ['wrong event'] },
      });
      renderComponent({ selectedEventId: 'evt-123' });
      fireEvent.click(screen.getByTestId('mock-stream-trigger'));
      const text = screen.getByTestId('floating-window').textContent ?? '';
      expect(text).toContain('Idle');
      expect(text).not.toContain('wrong actor');
      expect(text).not.toContain('wrong event');
    });

    it('matches the stream by actor/eventId fields (case-insensitive), not by splitting the record key', () => {
      mockStreams({
        // Arbitrary key shape (contains extra colons); only actor/eventId may be used for matching
        'x:y:z': { actor: 'Developer', eventId: 'EVT-123', isActive: false, messages: ['matched by fields'] },
      });
      renderComponent({ selectedEventId: 'evt-123' });
      fireEvent.click(screen.getByTestId('mock-stream-trigger'));
      expect(screen.getByTestId('floating-window').textContent).toContain('matched by fields');
    });

    it('still shows buffered messages in the floating window after the agent stream goes inactive', () => {
      mockStreams({
        'developer:evt-123': { actor: 'developer', eventId: 'evt-123', isActive: false, messages: ['historic log line'] },
      });
      renderComponent({ selectedEventId: 'evt-123' });
      fireEvent.click(screen.getByTestId('mock-stream-trigger'));
      expect(screen.getByTestId('floating-window').textContent).toContain('historic log line');
    });

    it('shows Idle in the floating window when no stream matches the target', () => {
      mockStreams({});
      renderComponent({ selectedEventId: 'evt-123' });
      fireEvent.click(screen.getByTestId('mock-stream-trigger'));
      expect(screen.getByTestId('floating-window').textContent).toContain('Idle');
    });

    it('auto-closes the floating window when the selected event changes', () => {
      mockStreams({
        'developer:evt-123': { actor: 'developer', eventId: 'evt-123', isActive: true, messages: ['line'] },
      });
      const { rerenderWith } = renderComponent({ selectedEventId: 'evt-123' });
      fireEvent.click(screen.getByTestId('mock-stream-trigger'));
      expect(screen.getByTestId('floating-window')).toBeInTheDocument();

      rerenderWith({ selectedEventId: 'evt-456' });
      expect(screen.queryByTestId('floating-window')).not.toBeInTheDocument();
    });

    it('keeps the floating window open when the same event is re-rendered', () => {
      mockStreams({
        'developer:evt-123': { actor: 'developer', eventId: 'evt-123', isActive: true, messages: ['line'] },
      });
      const { rerenderWith } = renderComponent({ selectedEventId: 'evt-123' });
      fireEvent.click(screen.getByTestId('mock-stream-trigger'));
      rerenderWith({ selectedEventId: 'evt-123' });
      expect(screen.getByTestId('floating-window')).toBeInTheDocument();
    });
  });

  describe('Jira issue link and rename source gating (C1-1)', () => {
    it.each(['chat', 'slack'])('shows Rename Event button for source=%s', (source) => {
      vi.spyOn(queueHook, 'useEventDocument').mockReturnValue({
        data: {
          id: 'evt-rename-1',
          service: 'auth-service',
          status: 'active',
          source,
          title: 'Editable title',
          conversation: [],
        },
        isLoading: false,
        isError: false,
      } as never);
      renderComponent({ selectedEventId: 'evt-rename-1' });
      expect(screen.getByRole('button', { name: /rename event/i })).toBeInTheDocument();
    });

    it.each(['headhunter', 'aligner', 'jenkins', 'gitlab'])(
      'hides Rename Event button for non-chat/slack source=%s',
      (source) => {
        vi.spyOn(queueHook, 'useEventDocument').mockReturnValue({
          data: {
            id: 'evt-norename-1',
            service: 'proj',
            status: 'active',
            source,
            title: 'Automated Event',
            conversation: [],
          },
          isLoading: false,
          isError: false,
        } as never);
        renderComponent({ selectedEventId: 'evt-norename-1' });
        expect(screen.queryByRole('button', { name: /rename event/i })).not.toBeInTheDocument();
      },
    );

    it('renders Jira Issue link button and hides Rename Event button for Jira headhunter events', () => {
      vi.spyOn(queueHook, 'useEventDocument').mockReturnValue({
        data: {
          id: 'evt-jira-1',
          service: 'proj',
          status: 'active',
          source: 'headhunter',
          subject_type: 'jira',
          title: 'PROJ-123: Investigate regression',
          event: {
            evidence: {
              jira_context: {
                issue_key: 'PROJ-123',
                issue_url: 'https://jira.example.com/browse/PROJ-123',
              },
            },
          },
          conversation: [],
        },
        isLoading: false,
        isError: false,
      } as never);
      renderComponent({ selectedEventId: 'evt-jira-1' });
      expect(screen.getByText('Jira Issue')).toBeInTheDocument();
      expect(screen.getByRole('button', { name: 'PROJ-123' })).toBeInTheDocument();
      expect(screen.queryByRole('button', { name: /rename event/i })).not.toBeInTheDocument();
    });
  });

  afterEach(() => {
    localStorage.clear();
  });

  describe('VMER-3332 hygiene: gutter, read-only guard, blur error persistence, Escape containment', () => {
    it('reserves a pl-1.5 gutter on the inspector root for the left w-1.5 resize handle', () => {
      const { container } = render(
        <QueryClientProvider client={queryClient}>
          <WorkspaceInspector isOpen onClose={vi.fn()} selectedEventId="evt-123" />
        </QueryClientProvider>,
      );
      const aside = container.querySelector('aside');
      expect(aside?.classList.contains('pl-1.5')).toBe(true);
    });

    it('blocks title rename when isReadOnlyGlobal is true', () => {
      vi.spyOn(queueHook, 'useEventDocument').mockReturnValue({
        data: {
          id: 'evt-123',
          service: 'order-service',
          status: 'active',
          source: 'chat',
          conversation: [],
        },
        isLoading: false,
        isError: false,
      } as never);
      vi.spyOn(WorkspaceScopeContext, 'useWorkspaceScope').mockReturnValue({
        iamEnabled: true,
        isPlatformAdmin: false,
        scope: 'global',
        teamSlug: null,
        scopeKey: 'global',
        queryScopeKey: 'global',
        isReadOnlyGlobal: true,
        availableTeams: [],
        setScopeSelection: vi.fn(),
      });
      render(
        <QueryClientProvider client={queryClient}>
          <WorkspaceInspector isOpen onClose={vi.fn()} selectedEventId="evt-123" />
        </QueryClientProvider>,
      );
      const renameBtn = screen.getByRole('button', { name: 'Rename Event' });
      expect(renameBtn).toBeDisabled();
      expect(renameBtn.getAttribute('title')).toBe('Read-Only Global Fleet view');
      fireEvent.click(screen.getByText('Untitled Event'));
      expect(screen.queryByRole('textbox', { name: 'Edit Event Title' })).not.toBeInTheDocument();
    });

    it('keeps inline rename open with alert visible on blur after a rename error', async () => {
      vi.spyOn(queueHook, 'useEventDocument').mockReturnValue({
        data: {
          id: 'evt-123',
          service: 'order-service',
          status: 'active',
          source: 'chat',
          conversation: [],
        },
        isLoading: false,
        isError: false,
      } as never);
      vi.spyOn(WorkspaceScopeContext, 'useWorkspaceScope').mockReturnValue({
        iamEnabled: false,
        isPlatformAdmin: false,
        scope: 'private',
        teamSlug: null,
        scopeKey: 'private',
        queryScopeKey: undefined,
        isReadOnlyGlobal: false,
        availableTeams: [],
        setScopeSelection: vi.fn(),
      });
      vi.spyOn(clientApi, 'updateEventTitle').mockRejectedValueOnce(new Error('network error'));
      vi.spyOn(console, 'error').mockImplementation(() => {});
      render(
        <QueryClientProvider client={queryClient}>
          <WorkspaceInspector isOpen onClose={vi.fn()} selectedEventId="evt-123" />
        </QueryClientProvider>,
      );
      fireEvent.click(screen.getByRole('button', { name: 'Rename Event' }));
      const input = screen.getByRole('textbox', { name: 'Edit Event Title' });
      fireEvent.change(input, { target: { value: 'New Title' } });
      fireEvent.keyDown(input, { key: 'Enter' });

      await waitFor(() => {
        expect(screen.getByRole('alert').textContent).toBe('Failed to rename');
      });
      fireEvent.blur(input);
      expect(screen.getByRole('textbox', { name: 'Edit Event Title' })).toBeInTheDocument();
      expect(screen.getByRole('alert').textContent).toBe('Failed to rename');
    });

    it('contains Escape inside FloatingWindow so parent window listeners do not deselect the session', () => {
      vi.spyOn(ActiveStreamsContextModule, 'useActiveStreamsSafe').mockReturnValue({
        activeStreams: {
          'developer:evt-123': { actor: 'developer', eventId: 'evt-123', isActive: true, messages: ['stream line'] },
        },
      } as never);
      const bubbleListener = vi.fn();
      window.addEventListener('keydown', bubbleListener);
      try {
        render(
          <QueryClientProvider client={queryClient}>
            <WorkspaceInspector isOpen onClose={vi.fn()} selectedEventId="evt-123" />
          </QueryClientProvider>,
        );
        fireEvent.click(screen.getByTestId('mock-stream-trigger'));
        expect(screen.getByTestId('floating-window')).toBeInTheDocument();

        fireEvent.keyDown(window, { key: 'Escape' });
        expect(screen.queryByTestId('floating-window')).not.toBeInTheDocument();
        expect(bubbleListener).not.toHaveBeenCalled();
      } finally {
        window.removeEventListener('keydown', bubbleListener);
      }
    });

    it('clears FloatingWindow across evt-1 -> evt-2 -> evt-1 so it does not resurrect', () => {
      const { rerender } = render(
        <QueryClientProvider client={queryClient}>
          <WorkspaceInspector isOpen onClose={vi.fn()} selectedEventId="evt-123" />
        </QueryClientProvider>,
      );
      fireEvent.click(screen.getByTestId('mock-stream-trigger'));
      expect(screen.getByTestId('floating-window')).toBeInTheDocument();

      rerender(
        <QueryClientProvider client={queryClient}>
          <WorkspaceInspector isOpen onClose={vi.fn()} selectedEventId="evt-456" />
        </QueryClientProvider>,
      );
      expect(screen.queryByTestId('floating-window')).not.toBeInTheDocument();

      rerender(
        <QueryClientProvider client={queryClient}>
          <WorkspaceInspector isOpen onClose={vi.fn()} selectedEventId="evt-123" />
        </QueryClientProvider>,
      );
      expect(screen.queryByTestId('floating-window')).not.toBeInTheDocument();
    });

    it('closes inline title editor immediately when isReadOnlyGlobal flips true mid-edit', () => {
      vi.spyOn(queueHook, 'useEventDocument').mockReturnValue({
        data: {
          id: 'evt-123',
          service: 'order-service',
          status: 'active',
          source: 'chat',
          conversation: [],
        },
        isLoading: false,
        isError: false,
      } as never);
      const scopeSpy = vi.spyOn(WorkspaceScopeContext, 'useWorkspaceScope').mockReturnValue({
        iamEnabled: false,
        isPlatformAdmin: false,
        scope: 'private',
        teamSlug: null,
        scopeKey: 'private',
        queryScopeKey: undefined,
        isReadOnlyGlobal: false,
        availableTeams: [],
        setScopeSelection: vi.fn(),
      });
      const { rerender } = render(
        <QueryClientProvider client={queryClient}>
          <WorkspaceInspector isOpen onClose={vi.fn()} selectedEventId="evt-123" />
        </QueryClientProvider>,
      );
      fireEvent.click(screen.getByRole('button', { name: 'Rename Event' }));
      expect(screen.getByRole('textbox', { name: 'Edit Event Title' })).toBeInTheDocument();

      scopeSpy.mockReturnValue({
        iamEnabled: true,
        isPlatformAdmin: false,
        scope: 'global',
        teamSlug: null,
        scopeKey: 'global',
        queryScopeKey: 'global',
        isReadOnlyGlobal: true,
        availableTeams: [],
        setScopeSelection: vi.fn(),
      });
      rerender(
        <QueryClientProvider client={queryClient}>
          <WorkspaceInspector isOpen onClose={vi.fn()} selectedEventId="evt-123" />
        </QueryClientProvider>,
      );
      expect(screen.queryByRole('textbox', { name: 'Edit Event Title' })).not.toBeInTheDocument();
    });

    it('resets inline rename state, draft, and error when switching selectedEventId', async () => {
      vi.spyOn(queueHook, 'useEventDocument').mockReturnValue({
        data: {
          id: 'evt-123',
          service: 'order-service',
          status: 'active',
          source: 'chat',
          conversation: [],
        },
        isLoading: false,
        isError: false,
      } as never);
      vi.spyOn(WorkspaceScopeContext, 'useWorkspaceScope').mockReturnValue({
        iamEnabled: false,
        isPlatformAdmin: false,
        scope: 'private',
        teamSlug: null,
        scopeKey: 'private',
        queryScopeKey: undefined,
        isReadOnlyGlobal: false,
        availableTeams: [],
        setScopeSelection: vi.fn(),
      });
      vi.spyOn(clientApi, 'updateEventTitle').mockRejectedValueOnce(new Error('network error'));
      vi.spyOn(console, 'error').mockImplementation(() => {});

      const { rerender } = render(
        <QueryClientProvider client={queryClient}>
          <WorkspaceInspector isOpen onClose={vi.fn()} selectedEventId="evt-123" />
        </QueryClientProvider>,
      );

      fireEvent.click(screen.getByRole('button', { name: 'Rename Event' }));
      const input = screen.getByRole('textbox', { name: 'Edit Event Title' });
      fireEvent.change(input, { target: { value: 'Stale Draft' } });
      fireEvent.keyDown(input, { key: 'Enter' });

      await waitFor(() => {
        expect(screen.getByRole('alert').textContent).toBe('Failed to rename');
      });

      rerender(
        <QueryClientProvider client={queryClient}>
          <WorkspaceInspector isOpen onClose={vi.fn()} selectedEventId="evt-456" />
        </QueryClientProvider>,
      );

      expect(screen.queryByRole('textbox', { name: 'Edit Event Title' })).not.toBeInTheDocument();
      expect(screen.queryByRole('alert')).not.toBeInTheDocument();

      // Re-opening rename must not leak the previous draft or error
      fireEvent.click(screen.getByRole('button', { name: 'Rename Event' }));
      const nextInput = screen.getByRole('textbox', { name: 'Edit Event Title' }) as HTMLInputElement;
      expect(nextInput.value).toBe('');
      expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    });
  });
});
