// BlackBoard/ui/src/components/ConversationFeed.tsx
// @ai-rules:
// 1. [Pattern]: Pure conversation viewer -- receives eventId as prop from EventSidebar (or Dashboard legacy).
// 2. [Pattern]: WS ownership: owns brain_thinking, brain_thinking_done, message_status, attachment.
// 3. [Pattern]: Report button fetches server-side report via getEventReport(); falls back to client-side eventToMarkdown on failure.
// 4. [Constraint]: closeEvent via REST, not WS -- ensures request completes even if WS is flaky.
// 5. [Pattern]: TurnBubble and MarkdownViewer extracted to own files (transparency compliance refactor).
// 6. [Constraint]: Feed edge fade uses the .fade-edges-y class (index.css), never an inline full-width maskImage: that would fade the scrollbar thumb.
import { useState, useEffect, useRef, useCallback, useMemo } from 'react';
import { useEventDocument, useQueueInvalidation } from '../hooks/useQueue';
import { useWSMessage } from '../contexts/WebSocketContext';
import { closeEvent, dispatchOpsError, enforceCasualDomain, getEventReport } from '../api/client';
import { nonEmptyStr } from '../utils/eventFormat';
import { parseHttpUrl, safeHttpUrl, safeOpen } from '../utils/safeOpen';
import type { ApprovalBinding, ConversationTurn, EventEvidence } from '../api/types';
import TurnBubble, { StatusBadge } from './TurnBubble';
import MarkdownViewer from './MarkdownViewer';
import SourceIcon from './SourceIcon';
import { DOMAIN_COLORS, SEVERITY_COLORS, PHASE_COLORS } from '../constants/colors';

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
  onInvalidateActive: () => void;
  onClose?: () => void;
  onOpenContentTile?: (title: string, content: string) => void;
}

export function ConversationFeed({ eventId, onInvalidateActive, onClose, onOpenContentTile }: ConversationFeedProps) {
  const [brainThinking, setBrainThinking] = useState<{ eventId: string; text: string; isThought: boolean } | null>(null);
  const [attachments, setAttachments] = useState<Array<{ eventId: string; filename: string; content: string }>>([]);
  const [recallHits, setRecallHits] = useState<Set<string>>(new Set());
  const [reportOpen, setReportOpen] = useState(false);
  const [reportContent, setReportContent] = useState<string>('');
  const [turnViewer, setTurnViewer] = useState<{ content: string; filename: string } | null>(null);
  const [userScrolled, setUserScrolled] = useState(false);
  const [enforcingCasual, setEnforcingCasual] = useState(false);
  const feedRef = useRef<HTMLDivElement>(null);

  const { data: selectedEvent, isError: eventError } = useEventDocument(eventId);
  const { invalidateActive, invalidateEvent, optimisticUpdateTurnStatus } = useQueueInvalidation();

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
      <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#ef4444', fontSize: 13 }}>
        Failed to load event conversation.
      </div>
    );
  }
  if (!selectedEvent) {
    return (
      <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#64748b', fontSize: 13 }}>
        Loading event...
      </div>
    );
  }

  const handleStatusChange = () => {
    invalidateActive();
    invalidateEvent(selectedEvent.id);
    onInvalidateActive();
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0, overflow: 'hidden' }}>
      {/* Sticky event header -- two rows */}
      <div style={{ padding: '8px 12px', borderBottom: '1px solid #333', background: '#1e293b', flexShrink: 0 }}>
        {/* Row 1: identity */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
            {onClose && (
              <button onClick={onClose}
                style={{ background: 'none', border: 'none', color: '#94a3b8', cursor: 'pointer', padding: '2px 4px', fontSize: 16, lineHeight: 1, display: 'flex', alignItems: 'center' }}
                title="Back to Activity">←</button>
            )}
            {(() => {
              const ev = selectedEvent.event?.evidence as EventEvidence | undefined;
              const jiraKey = nonEmptyStr(ev?.jira_context?.issue_key);
              const safeJiraUrl = safeHttpUrl(ev?.jira_context?.issue_url);
              const heading = selectedEvent.title || jiraKey || selectedEvent.service;
              const showJiraLink = selectedEvent.subject_type === 'jira' && Boolean(jiraKey) && Boolean(safeJiraUrl);
              return showJiraLink && heading === jiraKey ? (
                <button
                  type="button"
                  onClick={() => safeOpen(safeJiraUrl)}
                  style={{ background: 'none', border: 'none', padding: 0, cursor: 'pointer', fontSize: 13, color: '#60a5fa', fontWeight: 600, fontFamily: 'monospace' }}
                  title="Open in Jira"
                >
                  {heading}
                </button>
              ) : (
                <>
                  <span style={{ fontSize: 13, color: '#e2e8f0', fontWeight: 600 }}>{heading}</span>
                  {showJiraLink && (
                    <button
                      type="button"
                      onClick={() => safeOpen(safeJiraUrl)}
                      style={{ background: 'none', border: 'none', padding: 0, cursor: 'pointer', fontSize: 11, color: '#60a5fa', fontFamily: 'monospace' }}
                      title="Open in Jira"
                    >
                      {jiraKey}
                    </button>
                  )}
                </>
              );
            })()}
            <StatusBadge status={selectedEvent.status} />
            <span style={{ fontSize: 11, color: '#64748b', fontFamily: 'monospace' }}>{selectedEvent.id}</span>
            {selectedEvent.event?.evidence?.triggered_by && (
              <span style={{ fontSize: 11, color: '#93c5fd', fontWeight: 500 }}>{selectedEvent.event.evidence.triggered_by}</span>
            )}
          </div>
          <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
            <SourceIcon source={selectedEvent.source} subjectType={selectedEvent.subject_type} evidence={selectedEvent.event?.evidence as unknown as Record<string, unknown> | undefined} size={14} />
            <span style={{ fontSize: 11, color: '#64748b' }}>{selectedEvent.source} | {selectedEvent.conversation.length} turns</span>
          </div>
        </div>
        {/* Row 2: actions + metadata pills */}
        <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
          <button
            onClick={async () => {
              let md: string;
              try { const data = await getEventReport(selectedEvent.id); md = data.markdown; }
              catch { md = eventToMarkdown(selectedEvent); }
              if (onOpenContentTile) {
                onOpenContentTile(`Report: ${selectedEvent.id.slice(0, 12)}`, md);
              } else {
                setReportContent(md);
                setReportOpen(true);
              }
            }}
            style={{ background: '#1e3a5f', border: '1px solid #2563eb44', borderRadius: 4, color: '#93c5fd', fontSize: 12, padding: '3px 10px', cursor: 'pointer', fontWeight: 600 }}
            title="View event report"
          >Report</button>
          {selectedEvent.status === 'waiting_approval' && (
            <button
              type="button"
              onClick={() => document.querySelector('[data-pending-approval="true"]')?.scrollIntoView({ behavior: 'smooth', block: 'center' })}
              style={{ background: '#1e3a8a', border: '1px solid #3b82f644', borderRadius: 4, color: '#93c5fd', fontSize: 12, padding: '3px 10px', cursor: 'pointer', fontWeight: 600 }}
              title="Scroll to pending decision"
            >Pending Decision ↑</button>
          )}
          {selectedEvent.status !== 'closed' && (
            <button
              onClick={() => {
                if (window.confirm(`Force-close event ${selectedEvent.id}?\nThis will stop all Brain processing.`)) {
                  closeEvent(selectedEvent.id)
                    .then(() => handleStatusChange())
                    .catch((err: unknown) => dispatchOpsError(err, selectedEvent.id));
                }
              }}
              style={{ background: '#7f1d1d', border: '1px solid #dc262644', borderRadius: 4, color: '#fca5a5', fontSize: 12, padding: '3px 10px', cursor: 'pointer', fontWeight: 600 }}
              title="Force close"
            >Force Close</button>
          )}
          {['active', 'waiting_approval'].includes(selectedEvent.status) && selectedEvent.source && ['chat', 'slack'].includes(selectedEvent.source) && (
            <button
              disabled={enforcingCasual}
              onClick={() => {
                if (enforcingCasual) return;
                if (window.confirm(`Enforce CASUAL domain on ${selectedEvent.id}?\nThis restricts FRIDAY to conversational tools only.`)) {
                  setEnforcingCasual(true);
                  enforceCasualDomain(selectedEvent.id)
                    .then(() => handleStatusChange())
                    .catch((err: unknown) => dispatchOpsError(err, selectedEvent.id))
                    .finally(() => setEnforcingCasual(false));
                }
              }}
              style={{ background: '#1e3a5f', border: '1px solid #3b82f644', borderRadius: 4, color: '#93c5fd', fontSize: 12, padding: '3px 10px', cursor: enforcingCasual ? 'default' : 'pointer', fontWeight: 600, opacity: enforcingCasual ? 0.6 : 1 }}
              title="Force domain to CASUAL — restricts FRIDAY to conversational tools only"
            >{enforcingCasual ? 'Enforcing…' : 'Enforce Casual'}</button>
          )}
          <div style={{ flex: 1 }} />
          {(() => {
            const ev = selectedEvent.event?.evidence;
            if (!ev || typeof ev === 'string') return null;
            const domain = ev.brain_domain || ev.domain || 'disorder';
            const dc = Object.hasOwn(DOMAIN_COLORS, domain) ? DOMAIN_COLORS[domain as keyof typeof DOMAIN_COLORS] : DOMAIN_COLORS.disorder;
            const severity = ev.brain_severity || ev.severity || 'info';
            const sc = Object.hasOwn(SEVERITY_COLORS, severity) ? SEVERITY_COLORS[severity] : SEVERITY_COLORS.info;
            const phase = selectedEvent.brain_phase || null;
            const pc = phase ? (Object.hasOwn(PHASE_COLORS, phase) ? PHASE_COLORS[phase] : PHASE_COLORS.triage) : null;
            return (
              <>
                <span style={{ fontSize: 11, padding: '2px 8px', borderRadius: 8, fontWeight: 600, background: dc.bg, color: dc.text, border: `1px solid ${dc.border}30` }}>{domain}</span>
                <span style={{ fontSize: 11, padding: '2px 8px', borderRadius: 8, fontWeight: 600, background: sc.bg, color: sc.text }}>{severity}</span>
                {pc && <span style={{ fontSize: 11, padding: '2px 8px', borderRadius: 8, fontWeight: 600, background: pc.bg, color: pc.text, border: `1px solid ${pc.border}30` }}>{pc.label}</span>}
              </>
            );
          })()}
        </div>
      </div>

      {reportOpen && <MarkdownViewer filename={`event-${selectedEvent.id}.md`} content={reportContent} onClose={() => setReportOpen(false)} />}
      {turnViewer && <MarkdownViewer filename={turnViewer.filename} content={turnViewer.content} onClose={() => setTurnViewer(null)} />}

      <div style={{ flex: 1, minHeight: 0, position: 'relative' }}>
        <div ref={feedRef} onScroll={handleFeedScroll} className={selectedEvent.conversation.length > 3 ? 'fade-edges-y' : undefined} style={{ position: 'absolute', inset: 0, overflow: 'auto', padding: 12 }}>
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
            <div style={{ padding: '10px 14px', margin: '6px 0', borderLeft: '3px solid #8b5cf6', background: '#7c3aed08', borderRadius: 6, fontSize: 13, color: '#94a3b8' }}>
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                <span className="friday-thinking-dots" />
                <span style={{ color: '#a78bfa', fontWeight: 600, fontSize: 12 }}>FRIDAY is thinking</span>
              </span>
              {brainThinking.text && (
                <p style={{ margin: '6px 0 0', whiteSpace: 'pre-wrap', fontStyle: 'italic', opacity: 0.7 }}>{brainThinking.text}</p>
              )}
            </div>
          )}
        </div>
        {userScrolled && (
          <button onClick={scrollToBottom}
            style={{
              position: 'absolute', bottom: 12, left: '50%', transform: 'translateX(-50%)',
              background: '#1e40af', color: '#93c5fd', border: '1px solid #3b82f633',
              borderRadius: 20, padding: '4px 14px', fontSize: 11, fontWeight: 600,
              cursor: 'pointer', display: 'flex', alignItems: 'center', gap: 4,
              boxShadow: '0 4px 12px rgba(0,0,0,0.4)', zIndex: 5,
            }}>
            &#x25BC; Jump to latest
          </button>
        )}
      </div>
    </div>
  );
}

export default ConversationFeed;
