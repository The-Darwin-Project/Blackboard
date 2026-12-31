// BlackBoard/ui/src/components/workspace/__tests__/workspace-sessions-hub-filters.test.tsx
// @ai-rules:
// 1. [Pattern]: Tests WorkspaceSessionsHub filter/sort popover DOM ordering, closedOnly lock, error banners, and Settings modal.
// 2. [Constraint]: Clears localStorage in beforeEach/afterEach to isolate persisted scope/width state.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import WorkspaceSessionsHub from '../WorkspaceSessionsHub';
import * as queueHook from '../../../hooks/useQueue';
import * as OpsStateContext from '../../../contexts/OpsStateContext';
import * as AuthContext from '../../../contexts/AuthContext';
import * as WorkspaceScopeContext from '../../../contexts/WorkspaceScopeContext';
import * as iamHook from '../../../hooks/useIam';

const ACTIVE = [
  {
    id: 'evt-old-hot',
    service: 'svc-old-hot',
    status: 'active',
    source: 'chat',
    created_by_email: 'dev@example.com',
    evidence: { domain: 'casual', project: 'ProjB', display_text: 'Oldest but most active' },
    reason: '',
    turns: 12,
    created: '2026-10-01T10:00:00Z',
  },
  {
    id: 'evt-new-quiet',
    service: 'svc-new-quiet',
    status: 'active',
    source: 'chat',
    created_by_email: 'dev@example.com',
    evidence: { domain: 'casual', project: 'ProjA', display_text: 'Newest but quiet' },
    reason: '',
    turns: 2,
    created: '2026-10-20T10:00:00Z',
  },
];

const CLOSED = [
  {
    id: 'evt-done',
    service: 'svc-closed',
    status: 'closed',
    source: 'chat',
    created_by_email: 'dev@example.com',
    evidence: { domain: 'clear', project: 'ProjA', display_text: 'Done' },
    reason: '',
    turns: 4,
    created: '2026-10-10T10:00:00Z',
  },
];

const renderHub = (qc?: QueryClient) => {
  const node = <WorkspaceSessionsHub isOpen onNewTask={vi.fn()} />;
  return render(qc ? <QueryClientProvider client={qc}>{node}</QueryClientProvider> : node);
};

describe('WorkspaceSessionsHub filters, sorting, errors & settings', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    vi.spyOn(queueHook, 'useActiveEvents').mockReturnValue({ data: ACTIVE, isLoading: false, isFetching: false, isError: false } as never);
    vi.spyOn(queueHook, 'useClosedEvents').mockReturnValue({ data: CLOSED, isLoading: false, isFetching: false, isError: false } as never);
    vi.spyOn(queueHook, 'useWaitingApprovalEvents').mockReturnValue({ data: [], isLoading: false, isFetching: false, isError: false } as never);
    vi.spyOn(queueHook, 'useQueueInvalidation').mockReturnValue({ invalidateAll: vi.fn(), invalidateActive: vi.fn(), invalidateEvent: vi.fn(), invalidateClosed: vi.fn(), optimisticUpdateTurnStatus: vi.fn() } as never);
    vi.spyOn(OpsStateContext, 'useOpsControl').mockReturnValue({ selectedEventId: null, selectEvent: vi.fn(), deselectEvent: vi.fn() } as never);
    vi.spyOn(AuthContext, 'useAuth').mockReturnValue({ user: { profile: { email: 'dev@example.com' } }, isAuthenticated: true, iamEnabled: true } as never);
    vi.spyOn(WorkspaceScopeContext, 'useWorkspaceScope').mockReturnValue({
      iamEnabled: true, isPlatformAdmin: false, scope: 'private', teamSlug: null,
      scopeKey: 'private', queryScopeKey: 'private', isReadOnlyGlobal: false, availableTeams: [], setScopeSelection: vi.fn(),
    });
    vi.spyOn(iamHook, 'useIamMe').mockReturnValue({
      data: { iam_enabled: true, email: 'dev@example.com', display_name: 'Dev User', onboarding_completed_at: '2026-01-01', ai_governance_ack_at: '2026-01-01' },
      isLoading: false, isError: false, refetch: vi.fn(),
    } as never);
  });

  afterEach(() => {
    vi.restoreAllMocks();
    localStorage.clear();
  });

  it('reorders DOM rows across Newest, Most Active, and Oldest in dialog popover', () => {
    renderHub();
    const order = () => screen.getAllByTitle(/^evt-(old-hot|new-quiet)$/).map((el) => el.getAttribute('title'));
    expect(order()).toEqual(['evt-new-quiet', 'evt-old-hot']);

    fireEvent.click(screen.getByRole('button', { name: 'Filter and sort conversations' }));
    expect(screen.getByRole('dialog', { name: 'Filter and sort conversations' })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Most Active' }));
    expect(screen.getByRole('button', { name: 'Most Active' }).getAttribute('aria-pressed')).toBe('true');
    expect(order()).toEqual(['evt-old-hot', 'evt-new-quiet']);

    fireEvent.click(screen.getByRole('button', { name: 'Oldest' }));
    const oldestBtn = screen.getByRole('button', { name: 'Oldest' });
    expect(oldestBtn.getAttribute('aria-pressed')).toBe('true');
    expect(oldestBtn.className).toContain('bg-bg-primary');
    expect(order()).toEqual(['evt-old-hot', 'evt-new-quiet']);

    fireEvent.click(screen.getByRole('button', { name: 'Newest' }));
    expect(order()).toEqual(['evt-new-quiet', 'evt-old-hot']);
  });

  it('groups by project and locks Closed & Failed expanded/disabled when Closed Only is on', () => {
    renderHub();
    fireEvent.click(screen.getByRole('button', { name: 'Filter and sort conversations' }));
    fireEvent.click(screen.getByRole('button', { name: 'Project' }));
    expect(screen.getByRole('button', { name: /ProjA/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /ProjB/i })).toBeInTheDocument();

    const closedSwitch = screen.getByRole('switch', { name: 'Closed Only' });
    fireEvent.click(closedSwitch);
    expect(closedSwitch.getAttribute('aria-checked')).toBe('true');
    expect(screen.queryByRole('button', { name: /ProjA/i })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Closed & Failed/i })).toBeDisabled();
    expect(screen.getByText('svc-closed')).toBeInTheDocument();
  });

  it('renders error banner and suppresses misleading empty states on query errors', () => {
    vi.spyOn(queueHook, 'useActiveEvents').mockReturnValue({ data: [], isLoading: false, isFetching: false, isError: true } as never);
    vi.spyOn(queueHook, 'useClosedEvents').mockReturnValue({ data: [], isLoading: false, isFetching: false, isError: true } as never);
    renderHub();

    expect(screen.getByRole('alert').textContent).toMatch(/Failed to load some conversations/i);
    expect(screen.queryByText(/No active tasks/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/No deferred tasks/i)).not.toBeInTheDocument();
  });

  it('opens ProfilePreferencesModal from Settings button when QueryClientProvider and IAM are active', () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    renderHub(qc);

    fireEvent.click(screen.getByRole('button', { name: /^Settings$/ }));
    expect(screen.getByRole('dialog', { name: 'Profile & Preferences' })).toBeInTheDocument();
  });

  it('hides Settings button when QueryClientProvider is absent', () => {
    renderHub();
    expect(screen.queryByRole('button', { name: /^Settings$/ })).not.toBeInTheDocument();
  });
});
