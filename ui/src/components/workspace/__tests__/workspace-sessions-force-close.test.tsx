// BlackBoard/ui/src/components/workspace/__tests__/workspace-sessions-force-close.test.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; verifies WorkspaceSessionsHub Force Close ConfirmDialog cancel, error, double-confirm, and busy guards.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import WorkspaceSessionsHub from '../WorkspaceSessionsHub';
import * as queueHook from '../../../hooks/useQueue';
import * as OpsStateContext from '../../../contexts/OpsStateContext';
import * as AuthContext from '../../../contexts/AuthContext';
import * as WorkspaceScopeContext from '../../../contexts/WorkspaceScopeContext';
import * as client from '../../../api/client';

const activeEvent = {
  id: 'evt-fc-1',
  service: 'auth-service',
  status: 'active',
  source: 'alertmanager',
  created_by_email: 'dev@example.com',
  evidence: { domain: 'complicated', project: 'ProjectAlpha', display_text: 'Auth latency alert' },
  reason: 'Latency high',
  turns: 2,
  created: '2026-10-29T10:00:00Z',
};

describe('WorkspaceSessionsHub Force Close confirmation', () => {
  const invalidateAll = vi.fn();
  let closeEventSpy: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    closeEventSpy = vi.spyOn(client, 'closeEvent').mockResolvedValue({} as never);
    vi.spyOn(queueHook, 'useActiveEvents').mockReturnValue({ data: [activeEvent], isLoading: false, isFetching: false } as never);
    vi.spyOn(queueHook, 'useClosedEvents').mockReturnValue({ data: [], isLoading: false, isFetching: false } as never);
    vi.spyOn(queueHook, 'useWaitingApprovalEvents').mockReturnValue({ data: [], isLoading: false, isFetching: false } as never);
    vi.spyOn(queueHook, 'useQueueInvalidation').mockReturnValue({
      invalidateAll, invalidateActive: vi.fn(), invalidateEvent: vi.fn(), optimisticUpdateTurnStatus: vi.fn(),
    } as never);
    vi.spyOn(OpsStateContext, 'useOpsControl').mockReturnValue({
      selectedEventId: null, selectEvent: vi.fn(), deselectEvent: vi.fn(), send: vi.fn(), connected: true,
    } as never);
    vi.spyOn(AuthContext, 'useAuth').mockReturnValue({ user: { profile: { email: 'dev@example.com', preferred_username: 'dev' } } } as never);
    vi.spyOn(WorkspaceScopeContext, 'useWorkspaceScope').mockReturnValue({ iamEnabled: false, scope: 'private', isReadOnlyGlobal: false } as never);
  });

  afterEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  const openForceClose = () => {
    render(<WorkspaceSessionsHub isOpen onNewTask={vi.fn()} />);
    const row = screen.getByText('Auth latency alert');
    fireEvent.contextMenu(row);
    fireEvent.click(screen.getByText('Force Close'));
    return { row, dialog: screen.getByRole('dialog', { name: 'Force Close Event' }) };
  };

  it('skips closeEvent on Cancel and closes only after confirm', async () => {
    const { row, dialog } = openForceClose();
    expect(closeEventSpy).not.toHaveBeenCalled();

    fireEvent.click(within(dialog).getByRole('button', { name: 'Cancel' }));
    expect(screen.queryByRole('dialog', { name: 'Force Close Event' })).not.toBeInTheDocument();
    expect(closeEventSpy).not.toHaveBeenCalled();

    fireEvent.contextMenu(row);
    fireEvent.click(screen.getByText('Force Close'));
    fireEvent.click(within(screen.getByRole('dialog', { name: 'Force Close Event' })).getByRole('button', { name: 'Force Close' }));
    await waitFor(() => expect(closeEventSpy).toHaveBeenCalledWith('evt-fc-1'));
    expect(invalidateAll).toHaveBeenCalledTimes(1);
  });

  it('shows inline error and keeps dialog open when closeEvent rejects', async () => {
    closeEventSpy.mockRejectedValueOnce(new Error('close denied'));
    const { dialog } = openForceClose();
    fireEvent.click(within(dialog).getByRole('button', { name: 'Force Close' }));
    await waitFor(() => expect(within(dialog).getByRole('alert').textContent).toContain('close denied'));
    expect(screen.getByRole('dialog', { name: 'Force Close Event' })).toBeInTheDocument();
    expect(invalidateAll).not.toHaveBeenCalled();
  });

  it('fires a single closeEvent on double-confirm and ignores Cancel while busy', async () => {
    let resolveClose!: () => void;
    closeEventSpy.mockImplementationOnce(() => new Promise((res) => { resolveClose = () => res({} as never); }));
    const { dialog } = openForceClose();
    const confirmBtn = within(dialog).getByRole('button', { name: 'Force Close' });
    fireEvent.click(confirmBtn);
    fireEvent.click(confirmBtn);
    expect(closeEventSpy).toHaveBeenCalledTimes(1);

    fireEvent.click(within(dialog).getByRole('button', { name: 'Cancel' }));
    expect(screen.getByRole('dialog', { name: 'Force Close Event' })).toBeInTheDocument();
    resolveClose();
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Force Close Event' })).not.toBeInTheDocument());
    expect(invalidateAll).toHaveBeenCalledTimes(1);
  });
});
