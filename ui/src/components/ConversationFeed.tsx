// BlackBoard/ui/src/components/ConversationFeed.tsx
// @ai-rules:
// 1. [Pattern]: Pure conversation viewer -- receives eventId as prop from EventSidebar (or Dashboard legacy).
// 2. [Pattern]: WS ownership: owns brain_thinking, brain_thinking_done, message_status, attachment.
// 3. [Pattern]: Report button fetches server-side report via getEventReport(); falls back to client-side eventToMarkdown on failure.
// 4. [Constraint]: closeEvent via REST, not WS -- ensures request completes even if WS is flaky.
// 5. [Pattern]: TurnBubble and MarkdownViewer extracted to own files (transparency compliance refactor).
// 6. [Constraint]: Feed edge fade uses the .fade-edges-y class (index.css), never an inline full-width maskImage: that would fade the scrollbar thumb.
// 7. [Pattern]: embedded={true} hides the 2-row sticky header (ConversationEventHeader), centers turns in max-w-3xl, and docks a pending-decision banner above the floating composer.
import { lazy, Suspense, useState, useEffect, useLayoutEffect, useRef, useCallback, useMemo } from 'react';
import { useEventDocument, useQueueInvalidation } from '../hooks/useQueue';
import { useWSMessage } from '../contexts/WebSocketContext';
import { useWorkspaceScope } from '../contexts/WorkspaceScopeContext';
import { closeEvent, dispatchOpsError, enforceCasualDomain, getEventReport } from '../api/client';
import { nonEmptyStr } from '../utils/eventFormat';
import { parseHttpUrl } from '../utils/safeOpen';
import type { ApprovalBinding, ConversationTurn, EventEvidence } from '../api/types';
import TurnBubble from './TurnBubble';
import ConversationEventHeader from './ConversationEventHeader';
import ConfirmDialog from './ui/ConfirmDialog';
import ErrorBoundary from './ErrorBoundary';

const MarkdownViewer = lazy(() => import('./MarkdownViewer'));

function _escHtml(s: string): string {
  return s
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

const _VCS_SEG_RE = /^[A-Za-z0-9_.-]+$/;

function parseGithubPrTarget(url: string): { platform: string; repo: string; mrId: string; url: string } | null {
  if (/[\s@?#[\]]/.test(url)) return null;
  const parsed = parseHttpUrl(url);
  if (!parsed || parsed.protocol !== 'https:' || parsed.host.toLowerCase() !== 'github.com') return null;
  if (parsed.username || parsed.password || parsed.search || parsed.hash) return null;
  const path = parsed.pathname.endsWith('/') ? parsed.pathname.slice(0, -1) : parsed.pathname;
  const segs = path.split('/');
  if (segs.length !== 5 || segs[0] !== '' || segs[3] !== 'pull') return null;
  const [, owner, repo, , rawId] = segs;
  if (!owner || !repo || owner === '.' || owner === '..' || repo === '.' || repo === '..') return null;
  if (!_VCS_SEG_RE.test(owner) || !_VCS_SEG_RE.test(repo)) return null;
  if (!/^[0-9]{1,18}$/.test(rawId)) return null;
  const idNum = BigInt(rawId);
  if (idNum <= 0n) return null;
  const mrId = idNum.toString();
  return { platform: 'github', repo: `${owner}/${repo}`, mrId, url: `https://github.com/${owner}/${repo}/pull/${mrId}` };
}

function eventToMarkdown(event: { id: string; title?: string | null; source: string; status: string; service: string; subject_type?: string; event: { reason: string; evidence: unknown; timeDate: string }; conversation: ConversationTurn[] }): string {
  const evidence = event.event.evidence;
  const evObj = (evidence && typeof evidence === 'object') ? (evidence as EventEvidence) : undefined;
  const evidenceText = typeof evidence === 'string' ? evidence : evObj?.display_text || '';
  const jiraKey = nonEmptyStr(evObj?.jira_context?.issue_key);
  const label = event.subject_type === 'kargo_stage' ? 'Stage' : event.subject_type === 'ci_gating' ? 'CI Job' : event.subject_type === 'jira' ? 'Jira Issue' : 'Service';
  const targetValue = event.subject_type === 'jira' ? (jiraKey || event.service) : event.service;
  const lines: string[] = [
    `# Event: ${event.id}`, '',
    `- **Source:** ${event.source}`, `- **${label}:** ${_escHtml(targetValue)}`,
    `- **Status:** ${event.status}`, `- **Reason:** ${_escHtml(event.event.reason)}`,
    `- **Evidence:** ${_escHtml(evidenceText)}`, `- **Time:** ${event.event.timeDate}`,
    '', '## Conversation', '',
  ];
  let prevTs = event.conversation[0]?.timestamp || 0;
  for (const turn of event.conversation) {
    const ts = new Date(turn.timestamp * 1000).toLocaleTimeString('en-GB', { hour12: false });
    const delta = Math.round(turn.timestamp - prevTs);
    const deltaLabel = delta > 0 ? `+${Math.floor(delta / 60)}m ${delta % 60}s` : '+0s';
    lines.push(`### Turn ${turn.turn} - ${turn.actor} (${turn.action}) [${ts}] (${deltaLabel})`);
    prevTs = turn.timestamp;
    if (turn.actor === 'user') {
      const text = turn.thoughts || turn.result || '';
      if (text) lines.push(`**Message:** ${_escHtml(text)}`);
    } else if (turn.action === 'tool_result') {
      const text = turn.result || turn.thoughts || '';
      if (text) lines.push(`**Evidence:** ${_escHtml(text)}`);
    } else {
      if (turn.thoughts) lines.push(`**Thoughts:** ${_escHtml(turn.thoughts)}`);
      if (turn.result) lines.push(`**Result:** ${_escHtml(turn.result)}`);
    }
    if (turn.plan) lines.push(`**Plan:**\n${_escHtml(turn.plan)}`);
    if (turn.evidence) lines.push(`**Evidence:** ${_escHtml(turn.evidence)}`);
    if (turn.attachments?.length) {
      lines.push(`**Attachments:** ${turn.attachments.map((a) => _escHtml(a.name)).join(', ')}`);
      for (const att of turn.attachments) {
        if (att.kind === 'text' && att.text_content) {
          const escaped = _escHtml(att.text_content).replace(/\n$/, '');
          const maxTicks = (escaped.match(/`+/g) ?? []).reduce((m, r) => Math.max(m, r.length), 0);
          const fence = '`'.repeat(Math.max(4, maxTicks + 1));
          lines.push(`**Attachment (${_escHtml(att.name)}):**\n${fence}\n${escaped}\n${fence}`);
        }
      }
    }
    if (turn.selectedAgents) lines.push(`**Selected Agents:** ${turn.selectedAgents.join(', ')}`);
    if (turn.pendingApproval) lines.push('**Pending Approval:** YES');
    if (turn.waitingFor) lines.push(`**Waiting For:** ${turn.waitingFor}`);
    lines.push('');
  }
  return lines.join('\n');
}

interface ConversationFeedProps {
  eventId: string;
  embedded?: boolean;
  onInvalidateActive: () => void;
  onClose?: () => void;
  onOpenContentTile?: (title: string, content: string) => void;
}

export function ConversationFeed({ eventId, embedded = false, onInvalidateActive, onClose, onOpenContentTile }: ConversationFeedProps) {
  const [brainThinking, setBrainThinking] = useState<{ eventId: string; text: string; isThought: boolean } | null>(null);
  const [attachments, setAttachments] = useState<Array<{ eventId: string; filename: string; content: string }>>([]);
  const [recallHits, setRecallHits] = useState<Set<string>>(new Set());
  const [reportOpen, setReportOpen] = useState(false);
  const [reportContent, setReportContent] = useState<string>('');
  const [turnViewer, setTurnViewer] = useState<{ content: string; filename: string } | null>(null);
  const [userScrolled, setUserScrolled] = useState(false);
  const [enforcingCasual, setEnforcingCasual] = useState(false);
  const [closing, setClosing] = useState(false);
  const [reportLoading, setReportLoading] = useState(false);
  const [confirmAction, setConfirmAction] = useState<'close' | 'enforce_casual' | null>(null);
  const feedRef = useRef<HTMLDivElement>(null);
  const mountedRef = useRef(true);
  const eventIdRef = useRef(eventId);
  const closingRef = useRef(false);
  const enforcingRef = useRef(false);
  const reportInFlightRef = useRef(false);

  const { isReadOnlyGlobal } = useWorkspaceScope();
  const { data: selectedEvent, isError: eventError } = useEventDocument(eventId);
  const { invalidateActive, invalidateEvent, optimisticUpdateTurnStatus } = useQueueInvalidation();

  useLayoutEffect(() => {
    eventIdRef.current = eventId;
  }, [eventId]);

  useEffect(() => {
    mountedRef.current = true;
    return () => { mountedRef.current = false; };
  }, []);

  const fallbackBinding = useMemo<ApprovalBinding | null>(() => {
    if (!selectedEvent) return null;
    const pending = selectedEvent.pending_approval;
    const ev = selectedEvent.event?.evidence as unknown as Record<string, unknown> | undefined;
    const gh = ev?.github_context as Record<string, unknown> | undefined;
    const gl = ev?.gitlab_context as Record<string, unknown> | undefined;
    const kc = ev?.kargo_context as Record<string, unknown> | undefined;
    let evPlat: string | null = null;
    let evRepo: string | null = null;
    let evMr: string | null = null;
    let evUrl: string | null = null;
    if (gh && Object.keys(gh).length > 0) {
      evPlat = 'github';
      const o = nonEmptyStr(gh.owner);
      const r = nonEmptyStr(gh.repo);
      evRepo = o && r ? `${o}/${r}` : null;
      const prNum = gh.pr_number ?? gh.number;
      evMr = prNum != null && String(prNum) ? String(prNum) : null;
      evUrl = nonEmptyStr(gh.pr_url) ?? nonEmptyStr(gh.target_url) ?? null;
    } else if (gl && Object.keys(gl).length > 0 && !gl.mirrored_from_kargo) {
      evPlat = 'gitlab';
      evRepo = nonEmptyStr(gl.project_path) ?? (gl.project_id != null && String(gl.project_id) ? String(gl.project_id) : null);
      const mrIid = gl.mr_iid ?? gl.mr_id;
      evMr = mrIid != null && String(mrIid) ? String(mrIid) : null;
      evUrl = nonEmptyStr(gl.target_url) ?? nonEmptyStr(gl.mr_url) ?? null;
    } else if (kc && kc.failure_type !== 'verification' && nonEmptyStr(kc.mr_url)) {
      evPlat = 'gitlab';
      evUrl = nonEmptyStr(kc.mr_url) ?? null;
    }
    const pUrl = nonEmptyStr(pending?.target_url?.trim()) ?? null;
    const cat = pending?.category ?? selectedEvent.approved_category ?? (pUrl || evPlat ? 'git_merge' : 'general');
    if (cat !== 'git_merge' && !pUrl) return null;
    const parsedTarget = pUrl ? parseGithubPrTarget(pUrl) : null;
    const fbPlat = pUrl ? (parsedTarget?.platform ?? null) : evPlat;
    const fbRepo = pUrl ? (parsedTarget?.repo ?? null) : evRepo;
    const fbMr = pUrl ? (parsedTarget?.mrId ?? null) : evMr;
    const fbUrl = pUrl ? (parsedTarget?.url ?? pUrl) : evUrl;
    const platform = nonEmptyStr(pending?.target_platform) ?? fbPlat;
    const repo = nonEmptyStr(pending?.target_repo) ?? fbRepo;
    const mrId = nonEmptyStr(pending?.target_mr_id) ?? fbMr;
    const targetUrl = fbUrl;
    const sha = (pending?.requested_sha ?? selectedEvent.approval_requested_sha ?? selectedEvent.approved_mr_sha)?.trim() || null;
    const vcs = (platform || repo || mrId || targetUrl || sha)
      ? { platform, repo, mr_id: mrId, target_url: targetUrl, sha }
      : null;
    return {
      category: cat,
      binding_status: sha && (targetUrl || (repo && mrId)) ? 'bound' : 'unbound_merge_risk',
      vcs,
    };
  }, [selectedEvent]);

  const handleFeedScroll = useCallback(() => {
    const el = feedRef.current;
    if (!el) return;
    const atBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 40;
    setUserScrolled(!atBottom);
  }, []);

  const scrollToBottom = useCallback(() => {
    if (feedRef.current) {
      feedRef.current.scrollTop = feedRef.current.scrollHeight;
      setUserScrolled(false);
    }
  }, []);

  useWSMessage((msg) => {
    if (msg.type === 'brain_thinking') {
      if (typeof msg.event_id === 'string' && msg.event_id === eventId) {
        const isThought = Boolean(msg.is_thought);
        const text = isThought ? '' : (typeof msg.accumulated === 'string' ? msg.accumulated : '');
        setBrainThinking({ eventId: msg.event_id, text, isThought });
      }
    } else if (msg.type === 'brain_thinking_done') {
      if (typeof msg.event_id === 'string' && msg.event_id === eventId) {
        setBrainThinking(null);
      }
    } else if (msg.type === 'message_status') {
      if (msg.event_id) {
        const turns = msg.turns as number[] | 'all';
        const status = msg.status as 'delivered' | 'evaluated';
        optimisticUpdateTurnStatus(msg.event_id as string, status, turns);
      }
    } else if (msg.type === 'domain_updated' || msg.type === 'phase_updated') {
      if (msg.event_id) invalidateEvent(msg.event_id as string);
    } else if (msg.type === 'attachment') {
      setAttachments((prev) => {
        const filtered = prev.filter((a) => a.eventId !== (msg.event_id as string));
        return [...filtered.slice(-9), {
          eventId: msg.event_id as string,
          filename: msg.filename as string,
          content: msg.content as string,
        }];
      });
    } else if (msg.type === 'brain_recall_hit') {
      if (msg.event_id === eventId) {
        setRecallHits((prev) => new Set(prev).add(msg.event_id as string));
      }
    }
  });

  useEffect(() => {
    if (feedRef.current && !userScrolled) {
      feedRef.current.scrollTop = feedRef.current.scrollHeight;
    }
  }, [selectedEvent?.conversation?.length, userScrolled]);

  if (eventError) {
    return (
      <div role="alert" className="flex-1 flex items-center justify-center text-rose-400 text-[13px]">
        Failed to load event conversation.
      </div>
    );
  }
  if (!selectedEvent) {
    return (
      <div className="flex-1 flex items-center justify-center text-text-muted text-[13px]">
        Loading event...
      </div>
    );
  }

  const handleStatusChange = () => {
    invalidateActive();
    invalidateEvent(selectedEvent.id);
    onInvalidateActive();
  };

  const handleConfirmClose = () => {
    if (isReadOnlyGlobal || closingRef.current) return;
    const reqEventId = selectedEvent.id;
    closingRef.current = true;
    setClosing(true);
    closeEvent(reqEventId)
      .then(() => {
        if (!mountedRef.current || eventIdRef.current !== reqEventId) return;
        setConfirmAction(null);
        handleStatusChange();
      })
      .catch((err: unknown) => {
        if (!mountedRef.current || eventIdRef.current !== reqEventId) return;
        setConfirmAction(null);
        dispatchOpsError(err, reqEventId);
      })
      .finally(() => {
        closingRef.current = false;
        if (mountedRef.current) setClosing(false);
      });
  };

  const handleConfirmEnforceCasual = () => {
    if (isReadOnlyGlobal || enforcingRef.current) return;
    const reqEventId = selectedEvent.id;
    enforcingRef.current = true;
    setEnforcingCasual(true);
    enforceCasualDomain(reqEventId)
      .then(() => {
        if (!mountedRef.current || eventIdRef.current !== reqEventId) return;
        setConfirmAction(null);
        handleStatusChange();
      })
      .catch((err: unknown) => {
        if (!mountedRef.current || eventIdRef.current !== reqEventId) return;
        setConfirmAction(null);
        dispatchOpsError(err, reqEventId);
      })
      .finally(() => {
        enforcingRef.current = false;
        if (mountedRef.current) setEnforcingCasual(false);
      });
  };

  const handleReport = async () => {
    if (reportInFlightRef.current) return;
    const reqEventId = selectedEvent.id;
    reportInFlightRef.current = true;
    setReportLoading(true);
    try {
      let md: string;
      try { const data = await getEventReport(reqEventId); md = data.markdown; }
      catch { md = eventToMarkdown(selectedEvent); }
      if (!mountedRef.current || eventIdRef.current !== reqEventId) return;
      if (onOpenContentTile) {
        onOpenContentTile(`Report: ${reqEventId.slice(0, 12)}`, md);
      } else {
        setReportContent(md);
        setReportOpen(true);
      }
    } finally {
      reportInFlightRef.current = false;
      if (mountedRef.current) setReportLoading(false);
    }
  };

  const scrollToPendingApproval = () => {
    feedRef.current?.querySelector('[data-pending-approval="true"]')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
  };

  const feedItems = (
    <>
      {selectedEvent.conversation.map((turn: ConversationTurn, i: number) => {
        const turnAttachment = (turn.actor === 'brain' && turn.action === 'route')
          ? attachments.find((a) => a.eventId === eventId)
          : null;
        const prevTurn = i > 0 ? selectedEvent.conversation[i - 1] : null;
        const hasRecallContext = (
          (prevTurn?.action === 'reflex' && prevTurn?.actor === 'system') ||
          (turn.actor === 'brain' && (turn.action === 'response' || turn.action === 'route') && recallHits.has(eventId))
        );
        return (
          <TurnBubble key={i} turn={turn} eventId={selectedEvent.id} attachment={turnAttachment} recallApplied={hasRecallContext} approvalBinding={turn.pendingApproval ? fallbackBinding : undefined} onStatusChange={handleStatusChange} onViewReport={(content, filename) => {
            if (onOpenContentTile) {
              onOpenContentTile(filename, content);
            } else {
              setTurnViewer({ content, filename });
            }
          }} />
        );
      })}
      {brainThinking && brainThinking.eventId === eventId && (
        <div className="px-3.5 py-2.5 my-1.5 border-l-[3px] border-violet-500 bg-violet-500/5 rounded-md text-[13px] text-text-secondary">
          <span className="inline-flex items-center gap-1.5">
            <span className="friday-thinking-dots" />
            <span className="text-violet-400 font-semibold text-xs">FRIDAY is thinking</span>
          </span>
          {brainThinking.text && (
            <p className="mt-1.5 mb-0 whitespace-pre-wrap italic opacity-75">{brainThinking.text}</p>
          )}
        </div>
      )}
    </>
  );

  const renderLazyViewer = (filename: string, content: string, onCloseViewer: () => void) => (
    <ErrorBoundary
      fallback={
        <div role="alert" className="fixed inset-0 z-[1100] flex items-center justify-center bg-black/60 p-4">
          <div className="rounded-lg border border-rose-500/40 bg-bg-secondary p-4 text-xs text-rose-200 flex items-center gap-3">
            <span>Failed to load viewer. Try refreshing the page.</span>
            <button type="button" onClick={onCloseViewer} className="rounded border border-border bg-bg-tertiary px-2.5 py-1 text-text-primary cursor-pointer">Close</button>
          </div>
        </div>
      }
    >
      <Suspense fallback={null}>
        <MarkdownViewer filename={filename} content={content} onClose={onCloseViewer} />
      </Suspense>
    </ErrorBoundary>
  );

  return (
    <div className="flex flex-col flex-1 min-h-0 overflow-hidden">
      {!embedded && (
        <ConversationEventHeader
          event={selectedEvent}
          isReadOnlyGlobal={isReadOnlyGlobal}
          enforcingCasual={enforcingCasual}
          reportLoading={reportLoading}
          onClose={onClose}
          onReport={() => void handleReport()}
          onScrollToPending={scrollToPendingApproval}
          onRequestClose={() => setConfirmAction('close')}
          onRequestEnforceCasual={() => setConfirmAction('enforce_casual')}
        />
      )}

      {!embedded && !isReadOnlyGlobal && (
        <>
          <ConfirmDialog
            open={confirmAction === 'close'}
            title="Force Close Event"
            description={`Force-close event ${selectedEvent.id}? This will stop all Brain processing.`}
            confirmLabel="Force Close"
            tone="danger"
            busy={closing}
            onConfirm={handleConfirmClose}
            onCancel={() => { if (!closing) setConfirmAction(null); }}
          />
          <ConfirmDialog
            open={confirmAction === 'enforce_casual'}
            title="Enforce Casual Domain"
            description={`Enforce CASUAL domain on ${selectedEvent.id}? This restricts FRIDAY to conversational tools only.`}
            confirmLabel="Enforce Casual"
            tone="warning"
            busy={enforcingCasual}
            onConfirm={handleConfirmEnforceCasual}
            onCancel={() => { if (!enforcingCasual) setConfirmAction(null); }}
          />
        </>
      )}

      {reportOpen && renderLazyViewer(`event-${selectedEvent.id}.md`, reportContent, () => setReportOpen(false))}
      {turnViewer && renderLazyViewer(turnViewer.filename, turnViewer.content, () => setTurnViewer(null))}

      <div className="flex-1 min-h-0 relative">
        <div
          ref={feedRef}
          onScroll={handleFeedScroll}
          className={`absolute inset-0 overflow-auto ${embedded ? 'py-4' : 'p-3'} ${selectedEvent.conversation.length > 3 ? 'fade-edges-y' : ''}`.trim()}
        >
          {embedded ? (
            <div className="max-w-3xl mx-auto w-full px-4">
              {feedItems}
            </div>
          ) : (
            feedItems
          )}
        </div>
        {userScrolled && (
          <button
            type="button"
            onClick={scrollToBottom}
            className="absolute bottom-3 left-1/2 -translate-x-1/2 bg-accent-strong hover:bg-indigo-700 text-text-primary border border-accent/40 rounded-full px-3.5 py-1 text-[11px] font-semibold cursor-pointer flex items-center gap-1 shadow-lg z-[5] transition-colors"
          >
            &#x25BC; Jump to latest
          </button>
        )}
      </div>

      {embedded && selectedEvent.status === 'waiting_approval' && (
        <div className="flex-shrink-0 max-w-3xl mx-auto w-full px-4 pb-2 pt-1">
          <div
            data-testid="docked-pending-decision"
            className="rounded-xl border border-amber-500/30 bg-bg-secondary/95 shadow-xl px-4 py-2.5 flex items-center justify-between gap-3"
          >
            <div className="flex items-center gap-2 min-w-0">
              <span className="w-2 h-2 rounded-full bg-amber-400 animate-pulse flex-shrink-0" />
              <span className="text-xs font-semibold text-amber-300 truncate">Pending decision</span>
              <span className="text-[11px] text-text-muted truncate hidden sm:inline">Select an option or write-in above</span>
            </div>
            <button
              type="button"
              onClick={scrollToPendingApproval}
              className="flex-shrink-0 px-3 py-1 rounded-lg bg-amber-500/15 border border-amber-500/35 hover:bg-amber-500/25 text-amber-200 text-xs font-medium transition-colors cursor-pointer"
            >
              Jump to decision ↑
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

export default ConversationFeed;
