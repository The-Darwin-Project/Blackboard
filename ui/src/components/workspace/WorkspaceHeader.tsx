// BlackBoard/ui/src/components/workspace/WorkspaceHeader.tsx
// @ai-rules:
// 1. [Constraint]: Single slim top bar (h-10); uses shared InlineTitleEditor keyed by effectiveEventId so state never leaks across sessions.
// 2. [Pattern]: Inline rename is gated to chat/slack events and disabled when isReadOnlyGlobal.
// 2. [Pattern]: Utility account/admin controls delegate to shared HeaderAccountControls (QueryClientContext-safe).
// 3. [Gotcha]: activeAgentCount dedups by agent_id || role across registered + ephemeral agents; keyless agents get a unique fallback key.
// 4. [Gotcha]: CopyButton and WorkspaceSessionActionsMenu are keyed by effectiveEventId so transient state never leaks across selection changes.
/**
 * Slim Antigravity-style top bar for Agent Workspace.
 */
import { Link } from 'react-router-dom';
import { PanelLeft, PanelRight, Radio, Search } from 'lucide-react';
import { useOpsControl } from '../../contexts/OpsStateContext';
import { useWorkspaceScope } from '../../contexts/WorkspaceScopeContext';
import { useEventDocument } from '../../hooks/useQueue';
import { updateEventTitle } from '../../api/client';
import { OPEN_COMMAND_PALETTE_EVENT } from '../ui/CommandPalette';
import HeaderAccountControls from '../ui/HeaderAccountControls';
import InlineTitleEditor from '../ui/InlineTitleEditor';
import ScopeSwitcher from '../ScopeSwitcher';
import CopyButton from './CopyButton';
import WorkspaceSessionActionsMenu from './WorkspaceSessionActionsMenu';
import type { AgentRegistryEntry } from '../../api/types';

interface WorkspaceHeaderProps {
  selectedEventId?: string | null;
  isSessionsOpen: boolean;
  onToggleSessions: () => void;
  isInspectorOpen: boolean;
  onToggleInspector: () => void;
  onDeselectEvent?: () => void;
}

export default function WorkspaceHeader({
  selectedEventId, isSessionsOpen, onToggleSessions, isInspectorOpen, onToggleInspector, onDeselectEvent,
}: WorkspaceHeaderProps) {
  const { isReadOnlyGlobal, scope, teamSlug } = useWorkspaceScope();
  const opsControl = useOpsControl();
  const effectiveEventId = selectedEventId !== undefined ? selectedEventId : opsControl.selectedEventId;
  const { data: eventDoc } = useEventDocument(effectiveEventId || '');

  const agents: AgentRegistryEntry[] = [
    ...(opsControl.agents || opsControl.registeredAgents || []),
    ...(opsControl.ephemeralAgents || []),
  ];
  const activeAgentCount = effectiveEventId
    ? new Set(
        agents
          .filter((a) => a.bound_event_id === effectiveEventId || a.current_event_id === effectiveEventId)
          .map((a, i) => a.agent_id || a.role || `__keyless:${i}`),
      ).size
    : 0;
  const scopeLabel = scope === 'team' && teamSlug ? teamSlug : scope === 'global' ? 'Global' : null;
  const contextCrumb = eventDoc?.title ? (eventDoc.service || scopeLabel) : scopeLabel;
  const jiraKey = eventDoc?.event?.evidence?.jira_context?.issue_key || null;
  const sessionLabel = jiraKey || eventDoc?.service || effectiveEventId || 'New Task';
  const isRenameableSource = Boolean(effectiveEventId) && (eventDoc?.source === 'chat' || eventDoc?.source === 'slack');

  const handleRename = async (clean: string) => {
    if (!effectiveEventId || isReadOnlyGlobal || !isRenameableSource) return;
    try {
      await updateEventTitle(effectiveEventId, clean);
    } catch (err) {
      console.error('Failed to update event title:', err);
      throw new Error('Failed to rename event');
    }
  };

  const navBtnCls = 'flex items-center gap-1.5 px-2.5 py-1 rounded bg-bg-tertiary border border-border hover:border-accent/40 text-text-secondary hover:text-text-primary text-xs font-medium transition-colors whitespace-nowrap';

  return (
    <header className="flex-shrink-0 h-10 bg-bg-secondary border-b border-border px-3 py-1.5 flex items-center justify-between gap-3">
      <div className="flex items-center gap-2 min-w-0">
        <button
          type="button"
          onClick={onToggleSessions}
          aria-label="Toggle Tasks Panel"
          aria-expanded={isSessionsOpen}
          className={`p-1.5 rounded transition-colors ${
            isSessionsOpen ? 'text-accent-text bg-accent/15' : 'text-text-muted hover:text-text-secondary hover:bg-bg-tertiary'
          }`}
          title="Toggle Tasks Panel (Cmd+B)"
        >
          <PanelLeft size={16} />
        </button>

        <button
          type="button"
          onClick={() => window.dispatchEvent(new CustomEvent(OPEN_COMMAND_PALETTE_EVENT))}
          aria-label="Quick jump (Cmd+K)"
          title="Quick jump (Cmd+K)"
          className="p-1.5 rounded text-text-muted hover:text-text-primary hover:bg-bg-tertiary transition-colors"
        >
          <Search size={15} />
        </button>

        <Link to="/workspace" className="flex items-center gap-2 flex-shrink-0">
          <img src="/darwin.svg" alt="Darwin" className="w-6 h-6 rounded shadow-sm" />
          <span className="text-sm font-semibold text-text-primary tracking-tight hidden lg:inline">Darwin Workspace</span>
        </Link>

        {contextCrumb && (
          <>
            <span className="text-text-muted text-xs flex-shrink-0 hidden md:inline">/</span>
            <span className="text-xs text-text-muted truncate max-w-[120px] hidden md:inline" title={contextCrumb}>
              {contextCrumb}
            </span>
          </>
        )}

        <span className="text-text-muted text-xs flex-shrink-0">/</span>

        <InlineTitleEditor
          key={effectiveEventId ?? 'new'}
          value={eventDoc?.title ?? ''}
          fallbackLabel={sessionLabel}
          onSave={handleRename}
          disabled={isReadOnlyGlobal || !isRenameableSource}
          disabledTitle={isReadOnlyGlobal && isRenameableSource ? 'Read-Only Global Fleet view' : (eventDoc?.title || '')}
          ariaLabel="Event Title"
          editButtonLabel="Rename Event"
          showEditButton={isRenameableSource}
        />

        {effectiveEventId && (
          <>
            <CopyButton key={`copy:${effectiveEventId}`} text={effectiveEventId} label="Copy Event ID" iconSize={12} className="flex-shrink-0" />
            <WorkspaceSessionActionsMenu
              key={`actions:${effectiveEventId}`}
              eventId={effectiveEventId}
              status={eventDoc?.status}
              source={eventDoc?.source}
              readOnly={isReadOnlyGlobal}
              onDeselectEvent={onDeselectEvent}
            />
          </>
        )}

        {activeAgentCount > 0 && (
          <span className="hidden sm:inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-emerald-950/40 border border-emerald-800/40 text-emerald-400 whitespace-nowrap flex-shrink-0">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
            {activeAgentCount} {activeAgentCount === 1 ? 'agent' : 'agents'}
          </span>
        )}
      </div>

      <div className="flex items-center gap-2 flex-shrink-0">
        <ScopeSwitcher />
        <HeaderAccountControls />
        <Link to="/" className={navBtnCls} title="Switch to Operations Center (Streams & Dashboards)">
          <Radio size={13} className="text-blue-400" />
          <span className="hidden md:inline">Operations Center</span>
          <span className="md:hidden">Ops Center</span>
        </Link>
        <button
          type="button"
          onClick={onToggleInspector}
          aria-label="Toggle Inspector"
          aria-expanded={isInspectorOpen}
          className={`p-1.5 rounded transition-colors ${
            isInspectorOpen ? 'text-accent-text bg-accent/15' : 'text-text-muted hover:text-text-secondary hover:bg-bg-tertiary'
          }`}
          title="Toggle Inspector (Cmd+J)"
        >
          <PanelRight size={16} />
        </button>
      </div>
    </header>
  );
}
