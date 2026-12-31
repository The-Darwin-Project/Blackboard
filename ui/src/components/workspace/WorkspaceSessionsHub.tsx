// BlackBoard/ui/src/components/workspace/WorkspaceSessionsHub.tsx
// @ai-rules:
// 1. [Constraint]: Only evict selectedEventId if previously OBSERVED in active/waiting_approval/closed and now absent from ALL three.
// 2. [Pattern]: Eviction calls onNewTask (WorkspaceLayout.handleDeselectEvent uses replace:true so Back is not trapped).
// 3. [Gotcha]: Eviction is skipped while ANY of the 3 sources (active, waiting_approval, closed) is loading, fetching, errored or has no data yet
//    (isLoading* / isFetching* / isError* / data === undefined). A failed poll or in-flight refetch yields stale/empty lists and must never evict.
// 4. [Pattern]: Scoping 'mine' vs 'all' (Global) is client-side only; persisted to localStorage ('darwin:workspaceScope').
//    Project filter exists ONLY in Global/Team mode and resets to 'all' when toggling to My Tasks.
//    Project is derived from evidence.project, gitlab_context.project_path, gitlab_context.project, github_context.repo, github_issue_context.repo, kargo_context.project, jira_context.project_key (trimmed).
//    A selected project that leaves availableProjects falls back to 'all' (effectiveProject).
// 5. [Pattern]: Supports SlidersHorizontal popover (Group By: Status|Project, Sort By: Newest|Most Active|Oldest, Closed Only switch).
//    An event renders in exactly one folder (closed > waiting > active/deferred); stale waiting entries are dropped deterministically.
// 6. [Constraint]: Panel root keeps `pr-1.5` to reserve the gutter under the absolute `right-0 w-1.5` resize handle.
/**
 * Collapsible left panel for conversation switching in Agent Workspace.
 */
import { useContext, useEffect, useRef, useState, useMemo } from 'react';
import { QueryClientContext } from '@tanstack/react-query';
import { Plus, ChevronDown, ChevronRight, Activity, Clock, CheckCircle2, User, Globe, Filter, AlertCircle, FolderGit2, Settings } from 'lucide-react';
import { useActiveEvents, useClosedEvents, useWaitingApprovalEvents, useQueueInvalidation } from '../../hooks/useQueue';
import { useResizablePanel } from '../../hooks/useResizablePanel';
import { useOpsControl } from '../../contexts/OpsStateContext';
import { useAuth } from '../../contexts/AuthContext';
import { useWorkspaceScope } from '../../contexts/WorkspaceScopeContext';
import { SCOPE_STORAGE_KEY } from '../../utils/workspaceScope';
import ProfilePreferencesModal from '../onboarding/ProfilePreferencesModal';
import WorkspaceHubFilterPopover, { type HubGroupBy, type HubSortBy } from './WorkspaceHubFilterPopover';
import WorkspaceTaskItem from './WorkspaceTaskItem';
import { closeEvent, dispatchOpsError } from '../../api/client';
import ConfirmDialog from '../ui/ConfirmDialog';
import ContextMenu, { type ContextMenuItem } from '../ops/ContextMenu';
import { eventMenuItems } from '../ops/sidebarMenus';
import type { ActiveEvent } from '../../api/types';

const EMPTY_EVENTS: ActiveEvent[] = [];

const createdMs = (evt: ActiveEvent): number => {
  const t = Date.parse(evt.created);
  return Number.isNaN(t) ? 0 : t;
};

const asTrimmed = (v: unknown): string => (typeof v === 'string' ? v.trim() : '');

function deriveProject(evt: ActiveEvent): string {
  if (!evt) return '';
  const ev = evt.evidence;
  return (
    asTrimmed(ev?.project)
    || asTrimmed(ev?.gitlab_context?.project_path)
    || asTrimmed(ev?.gitlab_context?.project)
    || asTrimmed(ev?.github_context?.repo)
    || asTrimmed(ev?.github_issue_context?.repo)
    || asTrimmed(ev?.kargo_context?.project)
    || asTrimmed(ev?.jira_context?.project_key)
  );
}

interface WorkspaceSessionsHubProps {
  isOpen: boolean;
  selectedEventId?: string | null;
  onSelectEvent?: (eventId: string) => void;
  onNewTask: () => void;
}

export default function WorkspaceSessionsHub({
  isOpen, selectedEventId: propSelectedEventId, onSelectEvent: propOnSelectEvent, onNewTask,
}: WorkspaceSessionsHubProps) {
  const queryClient = useContext(QueryClientContext);
  const { data: activeData, isLoading: isLoadingActive, isFetching: isFetchingActive, isError: isErrorActive } = useActiveEvents();
  const { data: closedData, isLoading: isLoadingClosed, isFetching: isFetchingClosed, isError: isErrorClosed } = useClosedEvents(50);
  const { data: waitingData, isLoading: isLoadingWaiting, isFetching: isFetchingWaiting, isError: isErrorWaiting } = useWaitingApprovalEvents();
  const rawActiveEvents = activeData ?? EMPTY_EVENTS;
  const rawClosedEvents = closedData ?? EMPTY_EVENTS;
  const rawWaitingApprovalEvents = waitingData ?? EMPTY_EVENTS;
  const opsControl = useOpsControl();
  const { invalidateAll } = useQueueInvalidation();
  const { user } = useAuth();
  const { iamEnabled, scope: iamScope } = useWorkspaceScope();

  const selectedEventId = propSelectedEventId !== undefined ? propSelectedEventId : opsControl.selectedEventId;
  const profileEmail = asTrimmed(user?.profile?.email).toLowerCase();
  const profileUsername = asTrimmed(user?.profile?.preferred_username).toLowerCase();

  const [scope, setScope] = useState<'mine' | 'all'>(() => {
    try {
      const stored = localStorage.getItem(SCOPE_STORAGE_KEY);
      return stored === 'all' || stored === 'mine' ? stored : 'mine';
    } catch { return 'mine'; }
  });
  const [selectedProject, setSelectedProject] = useState<string>('all');
  const [groupBy, setGroupBy] = useState<HubGroupBy>('status');
  const [sortBy, setSortBy] = useState<HubSortBy>('newest');
  const [closedOnly, setClosedOnly] = useState(false);
  const [showSettings, setShowSettings] = useState(false);
  const [waitingApprovalOpen, setWaitingApprovalOpen] = useState(true);
  const [activeOpen, setActiveOpen] = useState(true);
  const [deferredOpen, setDeferredOpen] = useState(true);
  const [closedOpen, setClosedOpen] = useState(false);
  const [collapsedProjects, setCollapsedProjects] = useState<Set<string>>(() => new Set());
  const [ctxMenu, setCtxMenu] = useState<{ x: number; y: number; items: ContextMenuItem[] } | null>(null);
  const [closeEventId, setCloseEventId] = useState<string | null>(null);
  const [closeBusy, setCloseBusy] = useState(false);
  const [closeError, setCloseError] = useState<string | null>(null);
  const closeBusyRef = useRef(false);
  const mountedRef = useRef(true);
  useEffect(() => {
    mountedRef.current = true;
    return () => { mountedRef.current = false; };
  }, []);
  const [prevIsOpen, setPrevIsOpen] = useState(isOpen);
  if (prevIsOpen !== isOpen) {
    setPrevIsOpen(isOpen);
    if (!isOpen) {
      if (showSettings) setShowSettings(false);
      if (ctxMenu) setCtxMenu(null);
      if (!closeBusy && closeEventId !== null) {
        setCloseEventId(null);
        setCloseError(null);
      }
    }
  }

  const handleScopeChange = (nextScope: 'mine' | 'all') => {
    setScope(nextScope);
    if (nextScope === 'mine') setSelectedProject('all');
    try { localStorage.setItem(SCOPE_STORAGE_KEY, nextScope); } catch { /* ignore */ }
  };

  const toggleProjectCollapsed = (project: string) => {
    setCollapsedProjects((prev) => {
      const next = new Set(prev);
      if (next.has(project)) next.delete(project);
      else next.add(project);
      return next;
    });
  };

  const availableProjects = useMemo(() => {
    const set = new Set<string>();
    [...rawActiveEvents, ...rawClosedEvents, ...rawWaitingApprovalEvents].forEach((evt) => {
      const proj = deriveProject(evt);
      if (proj) set.add(proj);
    });
    return Array.from(set).sort();
  }, [rawActiveEvents, rawClosedEvents, rawWaitingApprovalEvents]);

  const effectiveProject = selectedProject === 'all' || availableProjects.includes(selectedProject) ? selectedProject : 'all';
  const showGlobalProjectFilter = iamEnabled ? iamScope !== 'private' : scope === 'all';
  const hasLoadError = Boolean(isErrorActive || isErrorClosed || isErrorWaiting);
  const canOpenSettings = Boolean(queryClient && iamEnabled);

  const { waitingApprovalTasks, activeTasks, deferredTasks, closedTasks, projectGroups } = useMemo(() => {
    const matchesUser = (evt: ActiveEvent): boolean => {
      if (!profileEmail && !profileUsername) return true;
      const owners = [evt.created_by_email, evt.evidence?.triggered_by].map((o) => asTrimmed(o).toLowerCase());
      return owners.some((o) => o !== '' && (o === profileEmail || o === profileUsername));
    };
    const matchesProject = (evt: ActiveEvent): boolean =>
      !showGlobalProjectFilter || effectiveProject === 'all' || deriveProject(evt) === effectiveProject;
    const filterFn = (evt: ActiveEvent) => (iamEnabled || scope !== 'mine' || matchesUser(evt)) && matchesProject(evt);
    const compareEvts = (a: ActiveEvent, b: ActiveEvent) => {
      const delta = sortBy === 'most_active'
        ? ((b.turns || 0) - (a.turns || 0)) || (createdMs(b) - createdMs(a))
        : sortBy === 'oldest'
          ? (createdMs(a) - createdMs(b))
          : (createdMs(b) - createdMs(a));
      return delta || a.id.localeCompare(b.id);
    };

    // Single-folder event membership: closed > waiting > active/deferred (drops stale waiting cache entries).
    const closedIds = new Set(rawClosedEvents.map((e) => e.id));
    const activeNonWaitingIds = new Set(rawActiveEvents.filter((e) => e.status !== 'waiting_approval').map((e) => e.id));
    const isSupersededWaiting = (id: string) => closedIds.has(id) || activeNonWaitingIds.has(id);

    const waitingById = new Map<string, ActiveEvent>();
    [...rawWaitingApprovalEvents, ...rawActiveEvents.filter((e) => e.status === 'waiting_approval')].forEach((evt) => {
      if (!filterFn(evt) || isSupersededWaiting(evt.id) || waitingById.has(evt.id)) return;
      waitingById.set(evt.id, evt);
    });
    const waiting = Array.from(waitingById.values()).sort(compareEvts);

    const active: ActiveEvent[] = [];
    const deferred: ActiveEvent[] = [];
    rawActiveEvents.forEach((evt) => {
      if (!filterFn(evt) || evt.status === 'waiting_approval') return;
      if (evt.status === 'deferred') deferred.push(evt);
      else active.push(evt);
    });
    active.sort(compareEvts);
    deferred.sort(compareEvts);
    const closed = rawClosedEvents.filter(filterFn).sort(compareEvts);

    const byProject = new Map<string, ActiveEvent[]>();
    [...waiting, ...active, ...deferred].forEach((evt) => {
      const key = deriveProject(evt) || 'Unassigned';
      const list = byProject.get(key) ?? [];
      list.push(evt);
      byProject.set(key, list);
    });
    const groups = Array.from(byProject.entries())
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([project, items]) => ({ project, items: [...items].sort(compareEvts) }));

    return { waitingApprovalTasks: waiting, activeTasks: active, deferredTasks: deferred, closedTasks: closed, projectGroups: groups };
  }, [rawActiveEvents, rawClosedEvents, rawWaitingApprovalEvents, iamEnabled, scope, showGlobalProjectFilter, effectiveProject, profileEmail, profileUsername, sortBy]);

  const seenIdsRef = useRef<Set<string>>(new Set());
  useEffect(() => {
    if (isLoadingActive || isLoadingClosed || isLoadingWaiting) return;
    if (isFetchingClosed || isFetchingWaiting) return;
    if (isErrorActive || isErrorClosed || isErrorWaiting) return;
    if (activeData === undefined || closedData === undefined || waitingData === undefined) return;
    const seen = seenIdsRef.current;
    const allCurrentRawIds = new Set([...rawActiveEvents.map((e) => e.id), ...rawClosedEvents.map((e) => e.id), ...rawWaitingApprovalEvents.map((e) => e.id)]);
    if (selectedEventId && seen.has(selectedEventId) && !allCurrentRawIds.has(selectedEventId)) {
      if (isFetchingActive) return;
      seen.delete(selectedEventId);
      onNewTask();
      return;
    }
    allCurrentRawIds.forEach((id) => seen.add(id));
  }, [rawActiveEvents, rawClosedEvents, rawWaitingApprovalEvents, isLoadingActive, isLoadingClosed, isLoadingWaiting, isFetchingActive, isFetchingClosed, isFetchingWaiting, isErrorActive, isErrorClosed, isErrorWaiting, activeData, closedData, waitingData, selectedEventId, onNewTask]);

  const handleSelect = (id: string) => {
    if (propOnSelectEvent) propOnSelectEvent(id);
    else opsControl.selectEvent(id);
  };

  const handleContextMenu = (e: React.MouseEvent<HTMLDivElement>, evt: ActiveEvent) => {
    e.preventDefault();
    setCtxMenu({
      x: e.clientX,
      y: e.clientY,
      items: eventMenuItems(evt, handleSelect, invalidateAll, undefined, (id) => {
        setCloseError(null);
        setCloseEventId(id);
      }),
    });
  };

  const confirmCloseEvent = () => {
    if (!closeEventId || closeBusyRef.current) return;
    const reqId = closeEventId;
    closeBusyRef.current = true;
    setCloseBusy(true);
    setCloseError(null);
    closeEvent(reqId)
      .then(() => {
        invalidateAll();
        if (!mountedRef.current) return;
        setCloseEventId(null);
      })
      .catch((err: unknown) => {
        dispatchOpsError(err, reqId);
        if (!mountedRef.current) return;
        setCloseError(err instanceof Error ? err.message : 'Failed to close event');
      })
      .finally(() => {
        closeBusyRef.current = false;
        if (mountedRef.current) setCloseBusy(false);
      });
  };

  const { size: width, isResizing, startResize, panelRef } = useResizablePanel({
    direction: 'horizontal', min: 240, max: 480, defaultSize: 300,
    storageKey: 'darwin:workspaceSessionsWidth', enabled: isOpen,
  });

  if (!isOpen) return null;

  const renderRows = (items: ActiveEvent[]) => items.map((evt) => (
    <WorkspaceTaskItem key={evt.id} evt={evt} isSelected={evt.id === selectedEventId} onSelect={handleSelect} onContextMenu={handleContextMenu} />
  ));

  const isClosedExpanded = closedOnly || closedOpen;

  return (
    <aside ref={panelRef} className="flex-shrink-0 bg-bg-secondary border-r border-border h-full flex flex-col relative pr-1.5" style={{ width }}>
      <div className="p-2.5 space-y-2 border-b border-border/60">
        <button
          type="button"
          onClick={onNewTask}
          aria-label="New Conversation"
          className="w-full flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-lg bg-bg-tertiary/60 hover:bg-bg-tertiary border border-border/60 text-text-primary text-xs font-medium transition-colors"
          title="Create New Conversation"
        >
          <Plus size={14} className="text-accent-text" />
          <span>New Conversation</span>
        </button>

        <div className="flex items-center justify-between px-1">
          <span className="text-[11px] font-semibold text-text-muted tracking-wider uppercase">Conversations</span>
          <WorkspaceHubFilterPopover
            groupBy={groupBy} onChangeGroupBy={setGroupBy}
            sortBy={sortBy} onChangeSortBy={setSortBy}
            closedOnly={closedOnly} onChangeClosedOnly={setClosedOnly}
          />
        </div>
      </div>

      {(!iamEnabled || (showGlobalProjectFilter && availableProjects.length > 0)) && (
        <div className="p-2 border-b border-border/60 bg-bg-tertiary/20 flex flex-col gap-2">
          {!iamEnabled && (
            <div className="grid grid-cols-2 p-0.5 rounded-md bg-bg-tertiary/60 border border-border/40 text-xs">
              <button type="button" onClick={() => handleScopeChange('mine')} className={`flex items-center justify-center gap-1.5 py-1 px-2 rounded font-medium transition-colors ${scope === 'mine' ? 'bg-bg-primary text-text-primary shadow-xs' : 'text-text-muted hover:text-text-secondary'}`} title="Show tasks triggered by you">
                <User size={12} /><span>My Tasks</span>
              </button>
              <button type="button" onClick={() => handleScopeChange('all')} className={`flex items-center justify-center gap-1.5 py-1 px-2 rounded font-medium transition-colors ${scope === 'all' ? 'bg-bg-primary text-text-primary shadow-xs' : 'text-text-muted hover:text-text-secondary'}`} title="Show all cluster and automated tasks">
                <Globe size={12} /><span>Global</span>
              </button>
            </div>
          )}
          {showGlobalProjectFilter && availableProjects.length > 0 && (
            <div className="flex items-center gap-1.5 px-1 text-xs text-text-muted">
              <Filter size={11} className="flex-shrink-0" />
              <select value={effectiveProject} onChange={(e) => setSelectedProject(e.target.value)} className="w-full bg-bg-primary border border-border/50 rounded px-1.5 py-0.5 text-xs text-text-secondary focus:outline-none focus:border-accent" aria-label="Filter by project">
                <option value="all">All Repositories / Projects</option>
                {availableProjects.map((proj) => <option key={proj} value={proj}>{proj}</option>)}
              </select>
            </div>
          )}
        </div>
      )}

      <div className="flex-1 overflow-y-auto p-2 space-y-2.5">
        {hasLoadError && (
          <div role="alert" className="rounded-md border border-rose-500/40 bg-rose-950/40 px-2.5 py-1.5 text-xs text-rose-200 flex items-center gap-1.5">
            <AlertCircle size={13} className="flex-shrink-0 text-rose-400" />
            <span>Failed to load some conversations.</span>
          </div>
        )}

        {(isLoadingActive || isLoadingClosed || isLoadingWaiting) && (
          <div className="p-4 text-center text-xs text-text-muted animate-pulse">Loading tasks...</div>
        )}

        {!closedOnly && groupBy === 'status' && (
          <>
            {(showGlobalProjectFilter || waitingApprovalTasks.length > 0) && (
              <div className="space-y-0.5">
                <button type="button" onClick={() => setWaitingApprovalOpen((v) => !v)} aria-expanded={waitingApprovalOpen} className="w-full flex items-center justify-between px-1.5 py-1 text-xs font-semibold text-text-secondary hover:bg-bg-tertiary/50 rounded transition-colors">
                  <div className="flex items-center gap-1.5">
                    {waitingApprovalOpen ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
                    <AlertCircle size={13} className="text-amber-400" /><span>Waiting for Approval</span>
                  </div>
                  <span className="text-[11px] font-mono px-1.5 py-0.5 rounded-full bg-amber-500/10 text-amber-400 font-normal">{waitingApprovalTasks.length}</span>
                </button>
                {waitingApprovalOpen && (
                  <div className="pl-1 space-y-0.5">
                    {waitingApprovalTasks.length === 0 ? (isLoadingActive || isLoadingWaiting || isErrorActive || isErrorWaiting ? null : <div className="py-2 px-3 text-[11px] text-text-muted/70 italic">No tasks waiting for approval</div>) : renderRows(waitingApprovalTasks)}
                  </div>
                )}
              </div>
            )}

            <div className="space-y-0.5">
              <button type="button" onClick={() => setActiveOpen((v) => !v)} aria-expanded={activeOpen} className="w-full flex items-center justify-between px-1.5 py-1 text-xs font-semibold text-text-secondary hover:bg-bg-tertiary/50 rounded transition-colors">
                <div className="flex items-center gap-1.5">
                  {activeOpen ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
                  <Activity size={13} className="text-emerald-400" /><span>Active</span>
                </div>
                <span className="text-[11px] font-mono px-1.5 py-0.5 rounded-full bg-emerald-500/10 text-emerald-400 font-normal">{activeTasks.length}</span>
              </button>
              {activeOpen && (
                <div className="pl-1 space-y-0.5">
                  {activeTasks.length === 0 ? (isLoadingActive || isErrorActive ? null : <div className="py-2 px-3 text-[11px] text-text-muted/70 italic">No active tasks</div>) : renderRows(activeTasks)}
                </div>
              )}
            </div>

            <div className="space-y-0.5">
              <button type="button" onClick={() => setDeferredOpen((v) => !v)} aria-expanded={deferredOpen} className="w-full flex items-center justify-between px-1.5 py-1 text-xs font-semibold text-text-secondary hover:bg-bg-tertiary/50 rounded transition-colors">
                <div className="flex items-center gap-1.5">
                  {deferredOpen ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
                  <Clock size={13} className="text-violet-400" /><span>Deferred</span>
                </div>
                <span className="text-[11px] font-mono px-1.5 py-0.5 rounded-full bg-violet-500/10 text-violet-400 font-normal">{deferredTasks.length}</span>
              </button>
              {deferredOpen && (
                <div className="pl-1 space-y-0.5">
                  {deferredTasks.length === 0 ? (isLoadingActive || isErrorActive ? null : <div className="py-2 px-3 text-[11px] text-text-muted/70 italic">No deferred tasks</div>) : renderRows(deferredTasks)}
                </div>
              )}
            </div>
          </>
        )}

        {!closedOnly && groupBy === 'project' && (
          projectGroups.length === 0 ? (
            isLoadingActive || isErrorActive ? null : <div className="py-2 px-3 text-[11px] text-text-muted/70 italic">No active tasks</div>
          ) : (
            projectGroups.map(({ project, items }) => {
              const isOpenGroup = !collapsedProjects.has(project);
              return (
                <div key={project} className="space-y-0.5">
                  <button
                    type="button"
                    aria-expanded={isOpenGroup}
                    onClick={() => toggleProjectCollapsed(project)}
                    className="w-full flex items-center justify-between px-1.5 py-1 text-xs font-semibold text-text-secondary hover:bg-bg-tertiary/50 rounded transition-colors"
                  >
                    <div className="flex items-center gap-1.5 min-w-0">
                      {isOpenGroup ? <ChevronDown size={13} className="flex-shrink-0" /> : <ChevronRight size={13} className="flex-shrink-0" />}
                      <FolderGit2 size={13} className="text-accent-text flex-shrink-0" />
                      <span className="truncate">{project}</span>
                    </div>
                    <span className="text-[11px] font-mono px-1.5 py-0.5 rounded-full bg-bg-tertiary text-text-muted font-normal">{items.length}</span>
                  </button>
                  {isOpenGroup && <div className="pl-1 space-y-0.5">{renderRows(items)}</div>}
                </div>
              );
            })
          )
        )}

        <div className="space-y-0.5">
          <button
            type="button"
            disabled={closedOnly}
            onClick={() => { if (!closedOnly) setClosedOpen((v) => !v); }}
            aria-expanded={isClosedExpanded}
            className="w-full flex items-center justify-between px-1.5 py-1 text-xs font-semibold text-text-secondary hover:bg-bg-tertiary/50 rounded transition-colors disabled:cursor-default disabled:hover:bg-transparent"
          >
            <div className="flex items-center gap-1.5">
              {isClosedExpanded ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
              <CheckCircle2 size={13} className="text-text-muted" /><span>Closed &amp; Failed</span>
            </div>
            <span className="text-[11px] font-mono px-1.5 py-0.5 rounded-full bg-bg-tertiary text-text-muted font-normal">{closedTasks.length}</span>
          </button>
          {isClosedExpanded && (
            <div className="pl-1 space-y-0.5">
              {closedTasks.length === 0 ? (isLoadingClosed || isErrorClosed ? null : <div className="py-2 px-3 text-[11px] text-text-muted/70 italic">No closed tasks</div>) : renderRows(closedTasks)}
            </div>
          )}
        </div>
      </div>

      {canOpenSettings && (
        <div className="flex-shrink-0 p-2 border-t border-border/60">
          <button
            type="button"
            onClick={() => setShowSettings(true)}
            className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded-md text-xs font-medium text-text-muted hover:text-text-primary hover:bg-bg-tertiary/60 transition-colors"
          >
            <Settings size={14} />
            <span>Settings</span>
          </button>
        </div>
      )}

      <div className={`absolute top-0 right-0 w-1.5 h-full cursor-col-resize group ${isResizing ? 'bg-accent/40' : ''}`} onMouseDown={startResize}>
        <div className={`w-px h-full mx-auto transition-colors ${isResizing ? 'bg-accent' : 'bg-transparent group-hover:bg-accent/40'}`} />
      </div>

      {ctxMenu && <ContextMenu x={ctxMenu.x} y={ctxMenu.y} items={ctxMenu.items} onClose={() => setCtxMenu(null)} />}
      <ConfirmDialog
        open={closeEventId !== null}
        title="Force Close Event"
        description={closeEventId ? `Force close ${closeEventId}?` : undefined}
        confirmLabel="Force Close"
        tone="danger"
        busy={closeBusy}
        error={closeError}
        onConfirm={confirmCloseEvent}
        onCancel={() => { if (!closeBusy) { setCloseEventId(null); setCloseError(null); } }}
      />
      {showSettings && canOpenSettings && <ProfilePreferencesModal onClose={() => setShowSettings(false)} />}
    </aside>
  );
}
