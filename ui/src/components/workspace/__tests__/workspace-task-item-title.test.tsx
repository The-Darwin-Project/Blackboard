// BlackBoard/ui/src/components/workspace/__tests__/workspace-task-item-title.test.tsx
// @ai-rules:
// 1. [Constraint]: Component unit tests for WorkspaceTaskItem title fallback hierarchy.
// 2. [Pattern]: RTL render with partial ActiveEvent fixture.
// 3. [Contract]: Priority order: evt.title || evt.service || evt.id.slice(4, 12).
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, cleanup } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import WorkspaceTaskItem from '../WorkspaceTaskItem';
import WorkspaceHeader from '../WorkspaceHeader';
import type { ActiveEvent } from '../../../api/types';

let mockHeaderEventDoc: Record<string, unknown> | null = null;

vi.mock('../../../contexts/OpsStateContext', () => ({
  useOpsControl: () => ({
    registeredAgents: [],
    ephemeralAgents: [],
    selectedEventId: 'evt-hdr-1',
  }),
}));

vi.mock('../../../contexts/AuthContext', () => ({
  useAuth: () => ({ iamEnabled: false }),
}));

vi.mock('../../../contexts/WorkspaceScopeContext', () => ({
  useWorkspaceScope: () => ({ iamEnabled: false, isReadOnlyGlobal: false }),
}));

vi.mock('../../../hooks/useQueue', () => ({
  useEventDocument: () => ({ data: mockHeaderEventDoc }),
}));

beforeEach(() => {
  localStorage.clear();
  mockHeaderEventDoc = null;
});

afterEach(() => {
  localStorage.clear();
  cleanup();
});

const makeEvent = (over: Partial<ActiveEvent> = {}): ActiveEvent =>
  ({
    id: 'evt-12345678abcdef',
    source: 'chat',
    service: 'auth-service',
    status: 'active',
    reason: 'test reason',
    turns: 0,
    created: '2026-10-29T10:00:00Z',
    ...over,
  }) as unknown as ActiveEvent;

describe('WorkspaceTaskItem Title Fallback Hierarchy (Step 10)', () => {
  it('renders evt.title when present', () => {
    render(<WorkspaceTaskItem evt={makeEvent({ title: 'Diagnose Redis Memory Leak' })} isSelected={false} onSelect={vi.fn()} />);
    expect(screen.getByText('Diagnose Redis Memory Leak')).toBeInTheDocument();
  });

  it('falls back to evt.service when title is absent', () => {
    render(<WorkspaceTaskItem evt={makeEvent({ title: null, service: 'auth-service' })} isSelected={false} onSelect={vi.fn()} />);
    expect(screen.getByText('auth-service')).toBeInTheDocument();
  });

  it('falls back to evt.id.slice(4, 12) when title and service are absent', () => {
    render(<WorkspaceTaskItem evt={makeEvent({ title: null, service: '' })} isSelected={false} onSelect={vi.fn()} />);
    // id is 'evt-12345678abcdef', slice(4, 12) is '12345678'
    expect(screen.getByText('12345678')).toBeInTheDocument();
  });

  it('prefers evt.title over jira_context.issue_key and service for Jira mission events (T-15)', () => {
    render(
      <WorkspaceTaskItem
        evt={makeEvent({
          source: 'headhunter',
          subject_type: 'jira',
          service: 'proj',
          title: 'PROJ-123: Fix retry loop',
          evidence: { jira_context: { issue_key: 'PROJ-123', issue_url: 'https://jira.example.com/browse/PROJ-123' } },
        } as Partial<ActiveEvent>)}
        isSelected={false}
        onSelect={vi.fn()}
      />,
    );
    expect(screen.getByText('PROJ-123: Fix retry loop')).toBeInTheDocument();
  });

  it('falls back to jira_context.issue_key over evt.service when title is absent on Jira events (T-15)', () => {
    render(
      <WorkspaceTaskItem
        evt={makeEvent({
          source: 'headhunter',
          subject_type: 'jira',
          service: 'proj',
          title: null,
          evidence: { jira_context: { issue_key: 'PROJ-456', issue_url: 'https://jira.example.com/browse/PROJ-456' } },
        } as Partial<ActiveEvent>)}
        isSelected={false}
        onSelect={vi.fn()}
      />,
    );
    expect(screen.getByText('PROJ-456')).toBeInTheDocument();
  });

  it('falls back to evt.service when both title and jira_context.issue_key are absent (T-15)', () => {
    render(
      <WorkspaceTaskItem
        evt={makeEvent({
          source: 'headhunter',
          subject_type: 'jira',
          service: 'proj',
          title: null,
          evidence: { jira_context: { issue_key: null } },
        } as Partial<ActiveEvent>)}
        isSelected={false}
        onSelect={vi.fn()}
      />,
    );
    expect(screen.getByText('proj')).toBeInTheDocument();
  });
});

describe('WorkspaceHeader inline rename source gating (T-15)', () => {
  const renderHeader = () =>
    render(
      <MemoryRouter>
        <WorkspaceHeader
          selectedEventId="evt-hdr-1"
          isSessionsOpen={true}
          isInspectorOpen={true}
          onToggleSessions={vi.fn()}
          onToggleInspector={vi.fn()}
        />
      </MemoryRouter>,
    );

  it.each(['chat', 'slack'])('shows inline rename button for source=%s', (source) => {
    mockHeaderEventDoc = {
      id: 'evt-hdr-1',
      source,
      service: 'auth-service',
      status: 'active',
      title: 'User Chat Title',
    };
    renderHeader();
    expect(screen.getByRole('button', { name: /rename event/i })).toBeInTheDocument();
  });

  it('hides inline rename button for Jira headhunter events (source=headhunter)', () => {
    mockHeaderEventDoc = {
      id: 'evt-hdr-1',
      source: 'headhunter',
      subject_type: 'jira',
      service: 'proj',
      status: 'active',
      title: 'PROJ-123: Automated mission',
      evidence: { jira_context: { issue_key: 'PROJ-123', issue_url: 'https://jira.example.com/browse/PROJ-123' } },
    };
    renderHeader();
    expect(screen.queryByRole('button', { name: /rename event/i })).toBeNull();
  });

  it.each(['aligner', 'jenkins'])('hides inline rename button for non-chat/slack source=%s', (source) => {
    mockHeaderEventDoc = {
      id: 'evt-hdr-1',
      source,
      service: 'auth-service',
      status: 'active',
      title: 'Automated Event',
    };
    renderHeader();
    expect(screen.queryByRole('button', { name: /rename event/i })).toBeNull();
  });
});
