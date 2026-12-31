// BlackBoard/ui/src/components/ops/sidebarMenus.tsx
// @ai-rules:
// 1. [Pattern]: Context menu item builders for EventSidebar. One function per node type.
// 2. [Constraint]: Pure functions returning ContextMenuItem arrays. No hooks, no state, no native browser dialogs.
// 3. [Pattern]: Each menu item has an icon (lucide), label, color, and optional danger flag.
// 4. [Pattern]: kargoStageMenuItems invokes onRequestCreateEvent callback (opens ConfirmDialog in EventSidebar). Conditional MR link.
// 5. [Pattern]: alignerPendingMenuItems — Copy only (Create Event deferred to v2, needs full WS+Brain chain).
// 6. [Pattern]: jenkinsQueueMenuItems — Open in Jenkins (safeOpen, XSS prevention) + Copy Job Name.
// 7. [Pattern]: Exported Headhunter helpers shared with EventSidebar:
//    isGitHubTodo / isGitHubIssue (platform + PR-vs-Issue detection), formatHeadhunterLabel (label, optional
//    { truncate: false }), getHeadhunterItemKey (React key; idx only used when no todo_id and no item number).
// 8. [Constraint]: GitHub detection parses URLs (hostname === github.com). Never substring-match target_url.
//    Precedence: explicit platform > github.com host > mr_iid (GitLab) > pr_number/issue_number (GitHub).
// 9. [Pattern]: hhMenuItems + eventMenuItems open links via safeOpen (http/https only) and support GitLab MR,
//    GitHub PR and GitHub Issue. eventMenuItems labels follow the evidence field the URL came from
//    (gitlab_context > github_context.pr_url > github_issue_context.html_url > target_url host/path).
import {
  Focus, Info, Copy, MessageSquare, ListChecks,
  Square, ExternalLink, PlusCircle, FileText, RefreshCw, XCircle, CheckCircle2, RotateCcw, ArrowUpCircle,
} from 'lucide-react';
import { ACTOR_COLORS } from '../../constants/colors';
import { sanitizeClipboardText } from '../../utils/clipboard';
import { parseHttpUrl, safeHttpUrl, safeOpen } from '../../utils/safeOpen';
import type { HeadhunterTodo } from '../../api/client';
import type { AgentRegistryEntry, KargoStageStatus, JiraMission, JenkinsPendingItem, PendingApproval } from '../../api/types';
import type { ContextMenuItem } from './ContextMenu';

const GITHUB_HOSTS = new Set(['github.com', 'www.github.com']);

const copySafe = (value: string): void => {
  try {
    navigator.clipboard?.writeText?.(sanitizeClipboardText(value))?.catch(() => {});
  } catch {
    // Clipboard unavailable or blocked; copy is best-effort.
  }
};

const actorColor = (name: string): string =>
  Object.hasOwn(ACTOR_COLORS, name) ? ACTOR_COLORS[name] : '#6b7280';

/** For github.com URLs returns the third path segment kind ('issues' | 'pull' | ...); null otherwise. */
function githubPathKind(url: string | null | undefined): string | null {
  const parsed = parseHttpUrl(url);
  if (!parsed || !GITHUB_HOSTS.has(parsed.hostname.toLowerCase())) return null;
  // /{owner}/{repo}/{issues|pull}/{n}
  return parsed.pathname.split('/').filter(Boolean)[2] ?? '';
}

function isGitHubUrl(url: string | null | undefined): boolean {
  return githubPathKind(url) !== null;
}

export function isGitHubTodo(todo: HeadhunterTodo): boolean {
  if (todo.platform === 'github') return true;
  if (todo.platform === 'gitlab') return false;
  if (isGitHubUrl(todo.target_url)) return true;
  // Platform unset: an MR iid is GitLab-only, so it wins over PR/issue numbers.
  if (todo.mr_iid != null) return false;
  return todo.pr_number != null || todo.issue_number != null;
}

export function isGitHubIssue(todo: HeadhunterTodo): boolean {
  if (!isGitHubTodo(todo)) return false;
  if (todo.pr_number != null) return false;
  return todo.issue_number != null || githubPathKind(todo.target_url) === 'issues';
}

export function agentMenuItems(
  name: string,
  reg: AgentRegistryEntry | undefined,
  setHotspot: (id: string | null) => void,
  onShowInfo?: (name: string, reg: AgentRegistryEntry | undefined) => void,
): ContextMenuItem[] {
  const color = actorColor(name);
  return [
    { id: 'focus', label: 'Focus in Grid', icon: <Focus size={18} />, color, onClick: () => setHotspot(name) },
    ...(onShowInfo ? [{
      id: 'info', label: 'Agent Info', icon: <Info size={18} />, color: '#94a3b8',
      onClick: () => onShowInfo(name, reg),
    }] : []),
    { id: 'sep1', label: '', icon: null, separator: true, onClick: () => {} },
    { id: 'copy', label: 'Copy Agent ID', icon: <Copy size={18} />, color: '#64748b', onClick: () => copySafe(reg?.agent_id || name) },
  ];
}

export function eventMenuItems(
  evt: { id: string; status: string; source: string; subject_type?: string; evidence?: unknown; approval_requested_sha?: string | null; pending_approval?: PendingApproval | null },
  selectEvent: (id: string) => void,
  _onClosed?: () => void,
  _onError?: (err: unknown) => void,
  onRequestClose?: (eventId: string) => void,
  options?: { disableMutating?: boolean },
): ContextMenuItem[] {
  const ev = evt.evidence as Record<string, unknown> | undefined;
  const gc = ev?.gitlab_context as Record<string, unknown> | undefined;
  const ghc = ev?.github_context as Record<string, unknown> | undefined;
  const ghic = ev?.github_issue_context as Record<string, unknown> | undefined;
  const jc = ev?.jira_context as Record<string, unknown> | undefined;
  const nonEmpty = (v: unknown): string | null => (typeof v === 'string' && v ? v : null);
  const validJiraUrl = safeHttpUrl(nonEmpty(jc?.issue_url));
  // Label follows the evidence field the URL came from, so an empty github_context ({}) or a GitLab URL
  // can never be mislabelled as GitHub. Only the generic target_url falls back to host/path inspection.
  type MrKind = 'gitlab' | 'pr' | 'issue';
  let mrUrl: string | null = null;
  let mrKind: MrKind = 'gitlab';
  if (evt.source === 'headhunter') {
    const candidates: Array<[string | null, MrKind | null]> = [
      [nonEmpty(gc?.target_url), 'gitlab'],
      [nonEmpty(ghc?.pr_url), 'pr'],
      [nonEmpty(ghic?.html_url), 'issue'],
      [nonEmpty(ev?.target_url), null],
    ];
    const hit = candidates.find(([url]) => safeHttpUrl(url) !== null);
    if (hit) {
      mrUrl = safeHttpUrl(hit[0]);
      const pathKind = githubPathKind(mrUrl);
      mrKind = hit[1] ?? (pathKind === null ? 'gitlab' : pathKind === 'issues' ? 'issue' : 'pr');
    }
  }
  const safePendingUrl = safeHttpUrl(nonEmpty(evt.pending_approval?.target_url));
  if (!mrUrl && safePendingUrl) {
    mrUrl = safePendingUrl;
    const pathKind = githubPathKind(mrUrl);
    if (evt.pending_approval?.target_platform === 'github' || pathKind !== null) {
      mrKind = pathKind === 'issues' ? 'issue' : 'pr';
    } else {
      mrKind = 'gitlab';
    }
  }
  const mrLabel = mrKind === 'issue' ? 'Open Issue in GitHub' : mrKind === 'pr' ? 'Open PR in GitHub' : 'Open MR in GitLab';
  const disableMutating = Boolean(options?.disableMutating);

  return [
    { id: 'chat', label: 'Open Chat', icon: <MessageSquare size={18} />, color: '#3b82f6', onClick: () => selectEvent(evt.id) },
    { id: 'plan', label: 'Open Plan', icon: <ListChecks size={18} />, color: '#8b5cf6', onClick: () => selectEvent(evt.id) },
    { id: 'sep1', label: '', icon: null, separator: true, onClick: () => {} },
    ...(validJiraUrl ? [
      { id: 'open-jira', label: 'Open in Jira', icon: <ExternalLink size={18} />, color: '#2684FF', onClick: () => safeOpen(validJiraUrl) },
      { id: 'copy-jira', label: 'Copy URL', icon: <Copy size={18} />, color: '#64748b', onClick: () => copySafe(validJiraUrl) },
      { id: 'sep-jira', label: '', icon: null, separator: true, onClick: () => {} },
    ] : []),
    ...(mrUrl ? [
      { id: 'open-mr', label: mrLabel, icon: <ExternalLink size={18} />, color: '#f59e0b', onClick: () => safeOpen(mrUrl) },
      { id: 'copy-mr', label: 'Copy URL', icon: <Copy size={18} />, color: '#64748b', onClick: () => copySafe(mrUrl) },
      { id: 'sep-mr', label: '', icon: null, separator: true, onClick: () => {} },
    ] : []),
    ...(onRequestClose ? [
      { id: 'stop', label: 'Force Close', icon: <Square size={18} />, danger: true, disabled: disableMutating,
        onClick: () => { if (!disableMutating) onRequestClose(evt.id); } },
      { id: 'sep2', label: '', icon: null, separator: true, onClick: () => {} },
    ] : []),
    { id: 'copy', label: 'Copy Event ID', icon: <Copy size={18} />, color: '#64748b', onClick: () => copySafe(evt.id) },
  ];
}

export interface HeadhunterItemActionTarget {
  platform: 'gitlab' | 'github';
  project_path: string;
  project_id?: number | string;
  item_number: number;
  is_issue: boolean;
}

export interface HeadhunterMenuHandlers {
  promote?: (target: HeadhunterItemActionTarget) => void;
  dismiss?: (target: HeadhunterItemActionTarget) => void;
  requeue?: (target: HeadhunterItemActionTarget) => void;
  disabled?: boolean;
}

export function hhMenuItems(todo: HeadhunterTodo, handlers?: HeadhunterMenuHandlers): ContextMenuItem[] {
  const isGitHub = isGitHubTodo(todo);
  const isIssue = isGitHubIssue(todo);
  const openLabel = isIssue ? 'Open Issue in GitHub' : isGitHub ? 'Open PR in GitHub' : 'Open MR in GitLab';
  const copyLabel = isGitHub ? (isIssue ? 'Copy Issue URL' : 'Copy PR URL') : 'Copy MR URL';
  const itemNumber = isGitHub ? (todo.pr_number ?? todo.issue_number) : todo.mr_iid;
  const isSnapshotItem = !todo.status || todo.status === 'queued' || todo.status === 'pending';
  const hasHttpUrl = parseHttpUrl(todo.target_url) !== null;
  const target: HeadhunterItemActionTarget | null =
    itemNumber != null && (todo.project_path || todo.project_id != null)
      ? {
          platform: isGitHub ? 'github' : 'gitlab',
          project_path: todo.project_path,
          project_id: todo.project_id ?? undefined,
          item_number: itemNumber,
          is_issue: isIssue,
        }
      : null;

  const items: ContextMenuItem[] = [
    ...(hasHttpUrl ? [
      { id: 'open', label: openLabel, icon: <ExternalLink size={18} />, color: '#f59e0b', onClick: () => safeOpen(todo.target_url) },
      { id: 'sep1', label: '', icon: null, separator: true, onClick: () => {} },
    ] : []),
    { id: 'copy', label: copyLabel, icon: <Copy size={18} />, color: '#64748b', disabled: !todo.target_url, onClick: () => {
      if (todo.target_url) copySafe(todo.target_url);
    }},
  ];

  if (isSnapshotItem && handlers && target && (handlers.promote || handlers.requeue || handlers.dismiss)) {
    const disabled = Boolean(handlers.disabled);
    items.push({ id: 'sep2', label: '', icon: null, separator: true, onClick: () => {} });
    if (handlers.promote) {
      const fn = handlers.promote;
      items.push({ id: 'promote', label: 'Promote', icon: <ArrowUpCircle size={18} />, color: '#22c55e', disabled, onClick: () => fn(target) });
    }
    if (handlers.requeue) {
      const fn = handlers.requeue;
      items.push({ id: 'requeue', label: 'Requeue', icon: <RotateCcw size={18} />, color: '#6366f1', disabled, onClick: () => fn(target) });
    }
    if (handlers.dismiss) {
      const fn = handlers.dismiss;
      items.push({ id: 'dismiss', label: 'Dismiss', icon: <XCircle size={18} />, danger: true, disabled, onClick: () => fn(target) });
    }
  }

  return items;
}

export function formatHeadhunterLabel(todo: HeadhunterTodo, opts: { truncate?: boolean } = {}): string {
  const { truncate = true } = opts;
  const isGitHub = isGitHubTodo(todo);
  const num = isGitHub ? (todo.pr_number ?? todo.issue_number) : todo.mr_iid;
  const title = isGitHub ? (todo.pr_title ?? todo.issue_title ?? '') : (todo.mr_title ?? '');
  const pfx = isGitHub ? '#' : '!';
  // Code-point safe truncation (Array.from) so emoji surrogate pairs are never split.
  const safeTitle = truncate ? Array.from(title).slice(0, 30).join('') : title;
  if (num != null) return `${pfx}${num}${safeTitle ? ' ' + safeTitle : ''}`;
  return safeTitle || 'Queued Item';
}

export function getHeadhunterItemKey(todo: HeadhunterTodo, idx: number): string | number {
  if (todo.todo_id != null) return todo.todo_id;
  const pfx = isGitHubTodo(todo) ? 'gh' : 'gl';
  const num = todo.pr_number ?? todo.issue_number ?? todo.mr_iid;
  // Stable identity when we have one; list index only as a last resort (it shifts as the queue drains).
  if (num != null) return `${pfx}-${num}-${todo.project_path ?? ''}`;
  return `${pfx}-${todo.project_path ?? ''}-${idx}`;
}

export function alignerPendingMenuItems(item: { target: string; key: string }): ContextMenuItem[] {
  return [
    { id: 'copy-target', label: 'Copy Service Name', icon: <Copy size={18} />, color: '#64748b', onClick: () => copySafe(item.target) },
  ];
}

export function jenkinsQueueMenuItems(item: JenkinsPendingItem): ContextMenuItem[] {
  const safeUrl = safeHttpUrl(item.url);
  return [
    ...(safeUrl ? [
      { id: 'open-jenkins', label: 'Open in Jenkins', icon: <ExternalLink size={18} />, color: '#D33833', onClick: () => safeOpen(safeUrl) },
      { id: 'sep1', label: '', icon: null, separator: true, onClick: () => {} },
    ] : []),
    { id: 'copy-job', label: 'Copy Job Name', icon: <Copy size={18} />, color: '#64748b', onClick: () => copySafe(item.job_name || item.target) },
  ];
}

export function kargoStageMenuItems(
  stage: KargoStageStatus,
  connected: boolean,
  onRequestCreateEvent?: (stage: KargoStageStatus) => void,
): ContextMenuItem[] {
  const safeMrUrl = safeHttpUrl(stage.mr_url);
  return [
    ...(onRequestCreateEvent ? [
      {
        id: 'create-event', label: 'Create Event', icon: <PlusCircle size={18} />, color: '#3b82f6',
        disabled: !connected,
        onClick: () => onRequestCreateEvent(stage),
      },
      { id: 'sep1', label: '', icon: null, separator: true, onClick: () => {} },
    ] : []),
    { id: 'copy-stage', label: 'Copy Stage Name', icon: <Copy size={18} />, color: '#64748b',
      onClick: () => copySafe(`${stage.stage}@${stage.project}`) },
    ...(safeMrUrl ? [
      { id: 'open-mr', label: 'Open MR in GitLab', icon: <ExternalLink size={18} />, color: '#f59e0b',
        onClick: () => safeOpen(safeMrUrl) },
    ] : []),
  ];
}

export function jiraMissionMenuItems(
  mission: JiraMission,
  openContentTile: (title: string, content: string) => void,
  actions: {
    approve: (key: string) => void;
    reanalyze: (key: string) => void;
    dismiss: (key: string) => void;
    retry: (key: string) => void;
    isPending?: boolean;
  },
  selectEvent?: (eventId: string) => void,
): ContextMenuItem[] {
  const pending = Boolean(actions.isPending);
  const phase = mission.phase;
  const isActiveExec = phase === 'executing' || phase === 'waiting_approval';
  const canApprove = !pending && phase === 'analyzed';
  const canReanalyze = !pending && (phase === 'pending_analysis' || phase === 'analyzed');
  const canRetry = !pending && phase === 'stalled';
  const canDismiss = !pending && !isActiveExec;
  const eventId = mission.event_id;
  const isEventNavigable = Boolean(
    eventId && !(phase === 'stalled' && mission.close_reason === 'event_missing'),
  );

  return [
    ...(selectEvent ? [
      { id: 'open-event', label: 'Open Event', icon: <MessageSquare size={18} />, color: '#3b82f6',
        disabled: !isEventNavigable,
        onClick: () => { if (isEventNavigable && eventId) selectEvent(eventId); } },
    ] : []),
    { id: 'view-plan', label: 'View Plan', icon: <FileText size={18} />, color: '#8b5cf6',
      disabled: !mission.analysis,
      onClick: () => mission.analysis && openContentTile(`${mission.key}: Analysis`, mission.analysis),
    },
    { id: 'open-jira', label: 'Open in Jira', icon: <ExternalLink size={18} />, color: '#2684FF',
      onClick: () => safeOpen(mission.issue_url) },
    { id: 'sep1', label: '', icon: null, separator: true, onClick: () => {} },
    { id: 'approve', label: 'Approve (→ To Do)', icon: <CheckCircle2 size={18} />, color: '#22c55e',
      disabled: !canApprove,
      onClick: () => actions.approve(mission.key) },
    { id: 'reanalyze', label: 'Re-analyze', icon: <RefreshCw size={18} />, color: '#f59e0b',
      disabled: !canReanalyze,
      onClick: () => actions.reanalyze(mission.key) },
    { id: 'retry', label: 'Retry (Reset & Re-trigger)', icon: <RotateCcw size={18} />, color: '#6366f1',
      disabled: !canRetry,
      onClick: () => actions.retry(mission.key) },
    { id: 'dismiss', label: 'Dismiss', icon: <XCircle size={18} />, color: '#ef4444',
      disabled: !canDismiss,
      onClick: () => actions.dismiss(mission.key) },
  ];
}
