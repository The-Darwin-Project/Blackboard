// BlackBoard/ui/src/components/workspace/__tests__/workspace-header.test.tsx
// @ai-rules:
// 1. [Pattern]: Tests WorkspaceHeader breadcrumb, activeAgentCount dedup, CopyButton isolation, Cmd+K trigger, and Session actions menu.
// 2. [Constraint]: Verifies readOnly gating, closed-event gating, stale report suppression across event switches, and Escape containment.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, act, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import WorkspaceHeader from '../WorkspaceHeader';
import * as api from '../../../api/client';
import * as WorkspaceScopeContext from '../../../contexts/WorkspaceScopeContext';

const opsState: { registeredAgents: unknown[]; ephemeralAgents: unknown[]; selectedEventId: string | null } = {
  registeredAgents: [], ephemeralAgents: [], selectedEventId: 'evt-100',
};
let mockDocs: Record<string, { id: string; service: string; status: string; source?: string; title?: string }> = {};
const resetState = () => {
  opsState.registeredAgents = [{ role: 'developer', status: 'idle', bound_event_id: 'evt-100' }];
  opsState.ephemeralAgents = [];
  opsState.selectedEventId = 'evt-100';
  mockDocs = {
    'evt-100': { id: 'evt-100', service: 'payment-service', status: 'active', source: 'chat' },
    'evt-200': { id: 'evt-200', service: 'billing-service', status: 'closed', source: 'chat' },
  };
};
resetState();

vi.mock('../../../contexts/OpsStateContext', () => ({ useOpsControl: () => opsState }));
vi.mock('../../../hooks/useQueue', () => ({ useEventDocument: (id: string) => ({ data: id ? (mockDocs[id] ?? null) : null }) }));
vi.mock('../../MarkdownViewer', () => ({
  default: ({ filename, content, onClose }: { filename: string; content: string; onClose: () => void }) => (
    <div data-testid="mock-markdown-viewer">{filename}: {content}<button onClick={onClose}>Close Viewer</button></div>
  ),
}));

const renderHeader = (props: Partial<React.ComponentProps<typeof WorkspaceHeader>> = {}) => render(
  <MemoryRouter>
    <WorkspaceHeader selectedEventId="evt-100" isSessionsOpen={true} isInspectorOpen={true} onToggleSessions={vi.fn()} onToggleInspector={vi.fn()} {...props} />
  </MemoryRouter>
);

describe('WorkspaceHeader (T-7, T-8, T-10)', () => {
  beforeEach(() => resetState());
  afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

  it('renders session breadcrumb and swarm pill when event is selected', () => {
    renderHeader();
    expect(screen.getByText(/Darwin/i)).toBeInTheDocument();
    expect(screen.getByText(/payment-service|evt-100/i)).toBeInTheDocument();
    expect(screen.getByText(/1 agent/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Copy Event ID' })).toBeInTheDocument();
  });

  it('T-7: hides swarm pill when selectedEventId is null (New Task)', () => {
    renderHeader({ selectedEventId: null });
    expect(screen.getByText(/Darwin/i)).toBeInTheDocument();
    expect(screen.getByText(/New Task/i)).toBeInTheDocument();
    expect(screen.queryByText(/agent/i)).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Copy Event ID' })).not.toBeInTheDocument();
  });

  it('T-10: contains perspective switcher link to Operations Center (/)', () => {
    renderHeader();
    expect(screen.getByRole('link', { name: /ops center|operations/i })).toBeInTheDocument();
  });

  it('provides toggle buttons for left Sessions panel and right Inspector panel', () => {
    renderHeader();
    expect(screen.getAllByRole('button').length).toBeGreaterThanOrEqual(2);
  });

  describe('activeAgentCount', () => {
    it('dedups duplicate keyed agents across registered and ephemeral lists', () => {
      opsState.registeredAgents = [{ agent_id: 'dev-1', role: 'developer', bound_event_id: 'evt-100' }];
      opsState.ephemeralAgents = [{ agent_id: 'dev-1', role: 'developer', current_event_id: 'evt-100' }];
      renderHeader();
      expect(screen.getByText(/^1 agent$/)).toBeInTheDocument();
    });
    it('counts distinct agents separately', () => {
      opsState.registeredAgents = [
        { agent_id: 'dev-1', role: 'developer', bound_event_id: 'evt-100' },
        { agent_id: 'qe-1', role: 'qe', bound_event_id: 'evt-100' },
      ];
      renderHeader();
      expect(screen.getByText(/^2 agents$/)).toBeInTheDocument();
    });
    it('keeps keyless active agents instead of dropping them', () => {
      opsState.registeredAgents = [{ bound_event_id: 'evt-100' }, { bound_event_id: 'evt-100' }, { agent_id: 'dev-1', bound_event_id: 'evt-100' }];
      renderHeader();
      expect(screen.getByText(/^3 agents$/)).toBeInTheDocument();
    });
    it('dedups role-only agents by role across lists', () => {
      opsState.registeredAgents = [{ role: 'qe', bound_event_id: 'evt-100' }];
      opsState.ephemeralAgents = [{ role: 'qe', current_event_id: 'evt-100' }];
      renderHeader();
      expect(screen.getByText(/^1 agent$/)).toBeInTheDocument();
    });
    it('counts a single keyless agent', () => {
      opsState.registeredAgents = [{ current_event_id: 'evt-100' }];
      renderHeader();
      expect(screen.getByText(/^1 agent$/)).toBeInTheDocument();
    });
    it('counts bound and unbound agents only when matching selected event', () => {
      opsState.registeredAgents = [
        { agent_id: 'dev-1', bound_event_id: 'evt-100' },
        { agent_id: 'qe-1', bound_event_id: null },
        { agent_id: 'sre-1', bound_event_id: 'evt-other' },
      ];
      opsState.ephemeralAgents = [{ agent_id: 'eph-1', current_event_id: 'evt-100' }];
      renderHeader();
      expect(screen.getByText(/^2 agents$/)).toBeInTheDocument();
    });
    it('hides pill when no agent is attached to selected event', () => {
      opsState.registeredAgents = [{ agent_id: 'qe-1', bound_event_id: null }];
      renderHeader();
      expect(screen.queryByText(/agents?$/)).not.toBeInTheDocument();
    });
  });

  it('does not leak the "Copied" state when the selected event changes', async () => {
    vi.stubGlobal('navigator', { ...navigator, clipboard: { writeText: vi.fn().mockResolvedValue(undefined) } });
    const { rerender } = renderHeader();
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Copy Event ID' })); await Promise.resolve(); });
    expect(screen.getByRole('button', { name: 'Copied Event ID' })).toBeInTheDocument();
    rerender(<MemoryRouter><WorkspaceHeader selectedEventId="evt-200" isSessionsOpen={true} isInspectorOpen={true} onToggleSessions={vi.fn()} onToggleInspector={vi.fn()} /></MemoryRouter>);
    expect(screen.getByRole('button', { name: 'Copy Event ID' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Copied Event ID' })).not.toBeInTheDocument();
  });

  it('dispatches darwin:openCommandPalette when clicking Quick jump (Cmd+K)', () => {
    const listener = vi.fn();
    window.addEventListener('darwin:openCommandPalette', listener);
    try {
      renderHeader();
      fireEvent.click(screen.getByRole('button', { name: 'Quick jump (Cmd+K)' }));
      expect(listener).toHaveBeenCalledTimes(1);
    } finally { window.removeEventListener('darwin:openCommandPalette', listener); }
  });

  describe('Session actions menu', () => {
    it('handles Force Close confirm + rejection alert and Escape menu containment', async () => {
      const closeSpy = vi.spyOn(api, 'closeEvent').mockRejectedValueOnce(new Error('close failed'));
      const errSpy = vi.spyOn(api, 'dispatchOpsError').mockImplementation(() => {});
      const onDeselectEvent = vi.fn();
      const bubbleListener = vi.fn();
      window.addEventListener('keydown', bubbleListener);
      try {
        renderHeader({ onDeselectEvent });
        const trigger = screen.getByRole('button', { name: 'Session actions' });
        trigger.focus();
        fireEvent.click(trigger);
        fireEvent.keyDown(window, { key: 'Escape' });
        expect(screen.queryByRole('menu')).not.toBeInTheDocument();
        expect(bubbleListener).not.toHaveBeenCalled();
        expect(document.activeElement).toBe(trigger);

        fireEvent.click(screen.getByRole('button', { name: 'Session actions' }));
        fireEvent.click(screen.getByRole('menuitem', { name: 'Force Close' }));
        fireEvent.click(screen.getByRole('button', { name: 'Force Close' }));
        await waitFor(() => expect(closeSpy).toHaveBeenCalledWith('evt-100'));
        await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('close failed'));
        expect(errSpy).toHaveBeenCalled();
        fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));

        fireEvent.click(screen.getByRole('button', { name: 'Session actions' }));
        fireEvent.click(screen.getByRole('menuitem', { name: 'Close Session' }));
        expect(onDeselectEvent).toHaveBeenCalledTimes(1);
      } finally { window.removeEventListener('keydown', bubbleListener); }
    });

    it('supports Enforce Casual cancel & confirm and hides mutating actions on closed or readOnly events', async () => {
      const casualSpy = vi.spyOn(api, 'enforceCasualDomain').mockResolvedValue({});
      const { rerender } = renderHeader();
      fireEvent.click(screen.getByRole('button', { name: 'Session actions' }));
      fireEvent.click(screen.getByRole('menuitem', { name: 'Enforce Casual' }));
      fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
      expect(casualSpy).not.toHaveBeenCalled();

      fireEvent.click(screen.getByRole('button', { name: 'Session actions' }));
      fireEvent.click(screen.getByRole('menuitem', { name: 'Enforce Casual' }));
      fireEvent.click(screen.getByRole('button', { name: 'Enforce Casual' }));
      await waitFor(() => expect(casualSpy).toHaveBeenCalledWith('evt-100'));

      rerender(<MemoryRouter><WorkspaceHeader selectedEventId="evt-200" isSessionsOpen={true} isInspectorOpen={true} onToggleSessions={vi.fn()} onToggleInspector={vi.fn()} /></MemoryRouter>);
      fireEvent.click(screen.getByRole('button', { name: 'Session actions' }));
      expect(screen.queryByRole('menuitem', { name: 'Force Close' })).not.toBeInTheDocument();
      expect(screen.queryByRole('menuitem', { name: 'Enforce Casual' })).not.toBeInTheDocument();

      vi.spyOn(WorkspaceScopeContext, 'useWorkspaceScope').mockReturnValue({
        iamEnabled: true, isPlatformAdmin: false, scope: 'global', teamSlug: null,
        scopeKey: 'global', queryScopeKey: 'global', isReadOnlyGlobal: true, availableTeams: [], setScopeSelection: vi.fn(),
      });
      rerender(<MemoryRouter><WorkspaceHeader selectedEventId="evt-100" isSessionsOpen={true} isInspectorOpen={true} onToggleSessions={vi.fn()} onToggleInspector={vi.fn()} /></MemoryRouter>);
      expect(screen.queryByRole('menuitem', { name: 'Force Close' })).not.toBeInTheDocument();
      expect(screen.queryByRole('menuitem', { name: 'Enforce Casual' })).not.toBeInTheDocument();
    });

    it('loads View Report and drops stale report responses / resets open confirm on event switch', async () => {
      let resolveReport!: (v: { event_id: string; markdown: string }) => void;
      vi.spyOn(api, 'getEventReport').mockImplementation(() => new Promise((r) => { resolveReport = r; }));
      const { rerender } = renderHeader();

      fireEvent.click(screen.getByRole('button', { name: 'Session actions' }));
      fireEvent.click(screen.getByRole('menuitem', { name: 'Force Close' }));
      expect(screen.getByRole('dialog')).toBeInTheDocument();

      rerender(<MemoryRouter><WorkspaceHeader selectedEventId="evt-200" isSessionsOpen={true} isInspectorOpen={true} onToggleSessions={vi.fn()} onToggleInspector={vi.fn()} /></MemoryRouter>);
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();

      rerender(<MemoryRouter><WorkspaceHeader selectedEventId="evt-100" isSessionsOpen={true} isInspectorOpen={true} onToggleSessions={vi.fn()} onToggleInspector={vi.fn()} /></MemoryRouter>);
      fireEvent.click(screen.getByRole('button', { name: 'Session actions' }));
      fireEvent.click(screen.getByRole('menuitem', { name: 'View Report' }));
      rerender(<MemoryRouter><WorkspaceHeader selectedEventId="evt-200" isSessionsOpen={true} isInspectorOpen={true} onToggleSessions={vi.fn()} onToggleInspector={vi.fn()} /></MemoryRouter>);
      await act(async () => { resolveReport({ event_id: 'evt-100', markdown: '# Stale' }); await Promise.resolve(); });
      expect(screen.queryByTestId('mock-markdown-viewer')).not.toBeInTheDocument();
    });

    it('shows visible loading pill with Cancel button for pending View Report without consuming Escape', async () => {
      let resolveReport!: (v: { event_id: string; markdown: string }) => void;
      vi.spyOn(api, 'getEventReport').mockImplementation(() => new Promise((r) => { resolveReport = r; }));
      renderHeader();

      const trigger = screen.getByRole('button', { name: 'Session actions' });
      trigger.focus();
      fireEvent.click(trigger);
      fireEvent.click(screen.getByRole('menuitem', { name: 'View Report' }));
      expect(screen.getByRole('status').textContent).toContain('Loading report');

      // Escape closes the open menu without cancelling the pending report request
      fireEvent.click(trigger);
      expect(screen.getByRole('menuitem', { name: /Loading report/i })).toBeDisabled();
      fireEvent.keyDown(window, { key: 'Escape' });
      expect(screen.queryByRole('menu')).not.toBeInTheDocument();
      expect(screen.getByRole('status').textContent).toContain('Loading report');

      // Clicking Cancel clears loading, re-enables View Report, and discards late resolution
      fireEvent.click(screen.getByRole('button', { name: 'Cancel report loading' }));
      expect(screen.queryByRole('status')).not.toBeInTheDocument();
      fireEvent.click(trigger);
      expect(screen.getByRole('menuitem', { name: 'View Report' })).not.toBeDisabled();

      await act(async () => { resolveReport({ event_id: 'evt-100', markdown: '# Cancelled' }); await Promise.resolve(); });
      expect(screen.queryByTestId('mock-markdown-viewer')).not.toBeInTheDocument();
    });

    it('keeps View Report errors local in reportErr alert without calling dispatchOpsError', async () => {
      vi.spyOn(api, 'getEventReport').mockRejectedValueOnce(new Error('report boom'));
      const errSpy = vi.spyOn(api, 'dispatchOpsError').mockImplementation(() => {});
      renderHeader();

      fireEvent.click(screen.getByRole('button', { name: 'Session actions' }));
      fireEvent.click(screen.getByRole('menuitem', { name: 'View Report' }));
      await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('report boom'));
      expect(errSpy).not.toHaveBeenCalled();
    });

    it('restores focus to Session actions button when Force Close ConfirmDialog closes', async () => {
      renderHeader();
      const trigger = screen.getByRole('button', { name: 'Session actions' });
      fireEvent.click(trigger);
      fireEvent.click(screen.getByRole('menuitem', { name: 'Force Close' }));
      expect(screen.getByRole('dialog')).toBeInTheDocument();

      fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
      await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
      expect(document.activeElement).toBe(trigger);
    });
  });
});
