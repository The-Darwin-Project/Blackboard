// BlackBoard/ui/src/components/ops/__tests__/EventSidebar.hygiene.test.tsx
// @ai-rules:
// 1. [Pattern]: Extracted PR3 slice 2 hygiene tests from EventSidebar.test.tsx (width clamp, demo gate, dialog flows).
// 2. [Constraint]: Restores all spies and clears localStorage/env/history in afterEach.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import EventSidebar from '../EventSidebar';
import { isExplicitDemoMode } from '../mockData';
import { useOpsControl } from '../../../contexts/OpsStateContext';
import {
  useActiveEvents,
  useWaitingApprovalEvents,
  useHeadhunterPending,
  useHeadhunterStatus,
  useTriggerHeadhunterPoll,
  useResetHeadhunterBreaker,
  useHeadhunterItemAction,
  useAlignerPending,
  useJenkinsPending,
  useQueueInvalidation,
} from '../../../hooks/useQueue';
import { useSchedules } from '../../../hooks/useTimeKeeper';
import { useJiraMissions, useJiraActions } from '../../../hooks/useJira';
import * as apiClient from '../../../api/client';
import type { AgentRegistryEntry, KargoStageStatus } from '../../../api/types';

vi.mock('../../../contexts/OpsStateContext', () => ({ useOpsControl: vi.fn() }));
vi.mock('../../../hooks/useQueue', () => ({
  useActiveEvents: vi.fn(),
  useWaitingApprovalEvents: vi.fn(),
  useHeadhunterPending: vi.fn(),
  useHeadhunterStatus: vi.fn(),
  useTriggerHeadhunterPoll: vi.fn(),
  useResetHeadhunterBreaker: vi.fn(),
  useHeadhunterItemAction: vi.fn(),
  useAlignerPending: vi.fn(),
  useJenkinsPending: vi.fn(),
  useQueueInvalidation: vi.fn(),
  useEventDocument: vi.fn(() => ({ data: undefined })),
}));
vi.mock('../../../hooks/useTimeKeeper', () => ({ useSchedules: vi.fn() }));
vi.mock('../../../hooks/useJira', () => ({ useJiraMissions: vi.fn(), useJiraActions: vi.fn() }));
vi.mock('../../../api/client', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../../../api/client')>();
  return { ...actual, getClosedEvents: vi.fn().mockResolvedValue([]) };
});

const agent = (over: Partial<AgentRegistryEntry> & { agent_id: string }): AgentRegistryEntry => ({
  role: '', busy: false, current_event_id: null, current_task_id: null,
  connected_at: 100, cli: 'claude', model: 'sonnet', bound_event_id: null, ...over,
});

const renderSidebar = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <EventSidebar />
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

describe('EventSidebar PR3 slice 2 hygiene', () => {
  const invalidateAllMock = vi.fn();
  const sendMock = vi.fn();

  const setupOps = (overrides: { connected?: boolean; agents?: AgentRegistryEntry[]; kargoStages?: KargoStageStatus[] } = {}) => {
    vi.mocked(useOpsControl).mockReturnValue({
      selectedEventId: null, selectEvent: vi.fn(), setHotspot: vi.fn(),
      connected: overrides.connected ?? true, send: sendMock, openContentTile: vi.fn(),
      registeredAgents: overrides.agents ?? [], kargoStages: overrides.kargoStages ?? [],
    } as never);
  };

  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    window.history.pushState({}, '', '/');
    vi.mocked(apiClient.getClosedEvents).mockResolvedValue([]);
    vi.mocked(useActiveEvents).mockReturnValue({
      data: [{ id: 'evt-close-1', status: 'active', source: 'chat', service: 'svc-close', created: new Date().toISOString() }],
    } as never);
    vi.mocked(useWaitingApprovalEvents).mockReturnValue({ data: [] } as never);
    vi.mocked(useHeadhunterPending).mockReturnValue({ data: [] } as never);
    vi.mocked(useHeadhunterStatus).mockReturnValue({ data: undefined } as never);
    vi.mocked(useTriggerHeadhunterPoll).mockReturnValue({ mutate: vi.fn(), isPending: false } as never);
    vi.mocked(useResetHeadhunterBreaker).mockReturnValue({ mutate: vi.fn(), isPending: false } as never);
    vi.mocked(useHeadhunterItemAction).mockReturnValue({ mutate: vi.fn(), isPending: false } as never);
    vi.mocked(useAlignerPending).mockReturnValue({ data: [] } as never);
    vi.mocked(useJenkinsPending).mockReturnValue({ data: [] } as never);
    vi.mocked(useQueueInvalidation).mockReturnValue({ invalidateAll: invalidateAllMock, invalidateActive: vi.fn() } as never);
    vi.mocked(useSchedules).mockReturnValue({ data: [] } as never);
    vi.mocked(useJiraMissions).mockReturnValue({ data: [] } as never);
    vi.mocked(useJiraActions).mockReturnValue({
      runAction: vi.fn(), approve: vi.fn(), reanalyze: vi.fn(), dismiss: vi.fn(),
      retry: vi.fn(), isPending: false, error: null, reset: vi.fn(),
    } as never);
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllEnvs();
    localStorage.clear();
    window.history.pushState({}, '', '/');
    cleanup();
  });

  it('defaults to 300px and clamps stale localStorage widths to 40% of viewport width', () => {
    const origWidth = window.innerWidth;
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1024 });
    try {
      setupOps();
      const { container, unmount } = renderSidebar();
      expect((container.firstElementChild as HTMLElement).style.width).toBe('300px');
      unmount();

      localStorage.setItem('darwin:sidebarWidth', '800');
      const res = renderSidebar();
      expect(parseInt((res.container.firstElementChild as HTMLElement).style.width, 10)).toBe(Math.floor(1024 * 0.4));
    } finally {
      Object.defineProperty(window, 'innerWidth', { configurable: true, value: origWidth });
    }
  });

  it('gates MOCK_* demo data behind ?demo=1 in dev and rejects ?demo=1 when not DEV', () => {
    vi.mocked(useActiveEvents).mockReturnValue({ data: [] } as never);
    setupOps();
    const { unmount } = renderSidebar();
    expect(screen.queryByText('Demo')).toBeNull();
    expect(screen.queryByText('inventory-api')).toBeNull();
    unmount();

    window.history.pushState({}, '', '/?demo=1');
    const demoRender = renderSidebar();
    expect(screen.getByText('Demo')).toBeInTheDocument();
    expect(screen.getByText('inventory-api')).toBeInTheDocument();
    demoRender.unmount();

    vi.stubEnv('DEV', false);
    vi.stubEnv('VITE_DEMO_MODE', 'false');
    expect(isExplicitDemoMode()).toBe(false);
    renderSidebar();
    expect(screen.queryByText('Demo')).toBeNull();
    expect(screen.queryByText('inventory-api')).toBeNull();
  });

  it('disables Force Close, Kargo Create Event, and Headhunter mutating actions in demo mode', () => {
    const closeSpy = vi.spyOn(apiClient, 'closeEvent');
    const hhMutate = vi.fn();
    const hhReset = vi.fn();
    const hhPoll = vi.fn();
    vi.mocked(useActiveEvents).mockReturnValue({ data: [] } as never);
    vi.mocked(useHeadhunterStatus).mockReturnValue({
      data: { platforms: { gitlab: { breaker: { state: 'open' } }, github: { breaker: { state: 'closed' } } } },
    } as never);
    vi.mocked(useHeadhunterItemAction).mockReturnValue({ mutate: hhMutate, isPending: false } as never);
    vi.mocked(useResetHeadhunterBreaker).mockReturnValue({ mutate: hhReset, isPending: false } as never);
    vi.mocked(useTriggerHeadhunterPoll).mockReturnValue({ mutate: hhPoll, isPending: false } as never);
    const stage: KargoStageStatus = {
      project: 'cnv', stage: 'stage-1', promotion: 'p1', phase: 'Failed',
      message: '', failed_step: 'verify', service: 'svc', mr_url: '',
    };
    window.history.pushState({}, '', '/?demo=1');
    setupOps({ kargoStages: [stage] });
    renderSidebar();

    // Force Close disabled on demo event
    fireEvent.contextMenu(screen.getByText('inventory-api'));
    const forceCloseBtn = screen.getByRole('menuitem', { name: 'Force Close' }) as HTMLButtonElement;
    expect(forceCloseBtn.disabled).toBe(true);
    fireEvent.click(forceCloseBtn);
    expect(closeSpy).not.toHaveBeenCalled();
    expect(screen.queryByRole('dialog', { name: 'Force Close Event' })).toBeNull();

    // Kargo Create Event disabled in demo mode
    fireEvent.contextMenu(screen.getByText('stage-1'));
    const createEvtBtn = screen.getByRole('menuitem', { name: 'Create Event' }) as HTMLButtonElement;
    expect(createEvtBtn.disabled).toBe(true);
    fireEvent.click(createEvtBtn);
    expect(sendMock).not.toHaveBeenCalled();

    // Headhunter inline breaker Reset & Poll Now disabled
    const resetBtn = screen.getByRole('button', { name: 'Reset' }) as HTMLButtonElement;
    const pollBtn = screen.getByRole('button', { name: 'Poll Now' }) as HTMLButtonElement;
    expect(resetBtn.disabled).toBe(true);
    expect(pollBtn.disabled).toBe(true);
    fireEvent.click(resetBtn);
    fireEvent.click(pollBtn);
    expect(hhReset).not.toHaveBeenCalled();
    expect(hhPoll).not.toHaveBeenCalled();

    // Headhunter context menu mutating items disabled
    fireEvent.contextMenu(screen.getByText('!297 Submodule Update: cnv-operator'));
    for (const label of ['Promote', 'Requeue', 'Dismiss']) {
      const btn = screen.getByRole('menuitem', { name: label }) as HTMLButtonElement;
      expect(btn.disabled).toBe(true);
      fireEvent.click(btn);
    }
    expect(hhMutate).not.toHaveBeenCalled();
  });

  it('handles Force Close Cancel, Confirm, reject, and busy Cancel guard without native dialogs', async () => {
    const alertSpy = vi.spyOn(window, 'alert');
    const confirmSpy = vi.spyOn(window, 'confirm');
    const promptSpy = vi.spyOn(window, 'prompt');
    const closeSpy = vi.spyOn(apiClient, 'closeEvent');
    const opsSpy = vi.spyOn(apiClient, 'dispatchOpsError');
    setupOps({ agents: [agent({ agent_id: 'dev-1', role: 'developer', model: 'sonnet-test' })] });
    renderSidebar();

    // Agent info modal
    fireEvent.contextMenu(screen.getByText('developer'));
    fireEvent.click(screen.getByText('Agent Info'));
    expect(screen.getByRole('dialog', { name: 'Agent: developer' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Close dialog' }));

    // Cancel -> 0 closeEvent calls
    fireEvent.contextMenu(screen.getByText('svc-close'));
    fireEvent.click(screen.getByText('Force Close'));
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(closeSpy).not.toHaveBeenCalled();

    // Reject -> keeps dialog open and calls dispatchOpsError
    closeSpy.mockRejectedValueOnce(new Error('close denied'));
    fireEvent.contextMenu(screen.getByText('svc-close'));
    fireEvent.click(screen.getByText('Force Close'));
    const rejectDialog = screen.getByRole('dialog', { name: 'Force Close Event' });
    fireEvent.click(within(rejectDialog).getByRole('button', { name: 'Force Close' }));
    await waitFor(() => expect(within(rejectDialog).getByRole('alert').textContent).toContain('close denied'));
    expect(opsSpy).toHaveBeenCalledTimes(1);

    // Confirm while in-flight -> Cancel ignored; resolve closes & invalidates
    let resolveClose!: () => void;
    closeSpy.mockImplementationOnce(() => new Promise((resolve) => { resolveClose = () => resolve({} as never); }));
    fireEvent.click(within(rejectDialog).getByRole('button', { name: 'Force Close' }));
    fireEvent.click(within(rejectDialog).getByRole('button', { name: 'Cancel' }));
    expect(screen.getByRole('dialog', { name: 'Force Close Event' })).toBeInTheDocument();
    resolveClose();
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Force Close Event' })).toBeNull());
    expect(invalidateAllMock).toHaveBeenCalledTimes(1);

    expect(alertSpy).not.toHaveBeenCalled();
    expect(confirmSpy).not.toHaveBeenCalled();
    expect(promptSpy).not.toHaveBeenCalled();
  });

  it('handles Kargo Create Event Cancel, blank directive, and disconnected guard', () => {
    const stage: KargoStageStatus = {
      project: 'cnv', stage: 'stage-1', promotion: 'p1', phase: 'Failed',
      message: '', failed_step: 'verify', service: 'svc', mr_url: '',
    };
    setupOps({ kargoStages: [stage] });
    const { rerender } = renderSidebar();

    // Cancel
    fireEvent.contextMenu(screen.getByText('stage-1'));
    fireEvent.click(screen.getByText('Create Event'));
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(sendMock).not.toHaveBeenCalled();

    // Blank directive -> directive: undefined
    fireEvent.contextMenu(screen.getByText('stage-1'));
    fireEvent.click(screen.getByText('Create Event'));
    fireEvent.change(screen.getByLabelText('Directive'), { target: { value: '   ' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create Event' }));
    expect(sendMock).toHaveBeenCalledWith({
      type: 'create_kargo_event', project: 'cnv', stage: 'stage-1', directive: undefined,
    });

    // Disconnect while dialog is open -> keeps dialog open with inline error
    sendMock.mockClear();
    fireEvent.contextMenu(screen.getByText('stage-1'));
    fireEvent.click(screen.getByText('Create Event'));
    setupOps({ connected: false, kargoStages: [stage] });
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    rerender(
      <QueryClientProvider client={qc}>
        <MemoryRouter><EventSidebar /></MemoryRouter>
      </QueryClientProvider>,
    );
    const dlg = screen.getByRole('dialog', { name: 'Create Event: stage-1@cnv' });
    fireEvent.click(within(dlg).getByRole('button', { name: 'Create Event' }));
    expect(within(dlg).getByRole('alert').textContent).toMatch(/disconnected/i);
    expect(sendMock).not.toHaveBeenCalled();
  });
});
