// BlackBoard/ui/src/components/workspace/WorkspaceSessionActionsMenu.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; uses useDismissOnOutsideOrEscape, handleMenuKeyDown, ConfirmDialog, and lazy MarkdownViewer inside ErrorBoundary.
// 2. [Pattern]: Guards QueryClient via context, readOnly mutations, and async staleness via busyRef/loadingRef/eventIdRef.
import { lazy, Suspense, useContext, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { QueryClientContext } from '@tanstack/react-query';
import { Copy, FileText, MoreHorizontal, ShieldAlert, Trash2, X } from 'lucide-react';
import { closeEvent, dispatchOpsError, enforceCasualDomain, getEventReport } from '../../api/client';
import { useDismissOnOutsideOrEscape } from '../../hooks/useDismissOnOutsideOrEscape';
import { handleMenuKeyDown } from '../../utils/menuKeyboard';
import { sanitizeClipboardText } from '../../utils/clipboard';
import ErrorBoundary from '../ErrorBoundary';
import ConfirmDialog from '../ui/ConfirmDialog';

const MarkdownViewer = lazy(() => import('../MarkdownViewer'));
export interface WorkspaceSessionActionsMenuProps { eventId: string; status?: string; source?: string; readOnly?: boolean; onDeselectEvent?: () => void; }
const ITEM_CLS = 'w-full flex items-center gap-2 px-3 py-1.5 text-left text-xs text-text-secondary hover:bg-bg-tertiary hover:text-text-primary focus:bg-bg-tertiary focus:text-text-primary focus:outline-none transition-colors';

export default function WorkspaceSessionActionsMenu({ eventId, status, source, readOnly = false, onDeselectEvent }: WorkspaceSessionActionsMenuProps) {
  const queryClient = useContext(QueryClientContext);
  const [open, setOpen] = useState(false);
  const [report, setReport] = useState<string | null>(null);
  const [loadingReport, setLoadingReport] = useState(false);
  const [reportErr, setReportErr] = useState<string | null>(null);
  const [confirmKind, setConfirmKind] = useState<'close' | 'casual' | null>(null);
  const [busy, setBusy] = useState(false);
  const [actionErr, setActionErr] = useState<string | null>(null);
  const menuRef = useRef<HTMLDivElement>(null), listRef = useRef<HTMLDivElement>(null), triggerRef = useRef<HTMLButtonElement>(null);
  const mountedRef = useRef(true), busyRef = useRef(false), loadingRef = useRef(false), eventIdRef = useRef(eventId), reportSeqRef = useRef(0);
  const [prevEventId, setPrevEventId] = useState(eventId);
  if (prevEventId !== eventId) { setPrevEventId(eventId); setLoadingReport(false); setReportErr(null); setReport(null); }
  useLayoutEffect(() => { eventIdRef.current = eventId; return () => { reportSeqRef.current += 1; loadingRef.current = false; }; }, [eventId]);
  useEffect(() => { mountedRef.current = true; return () => { mountedRef.current = false; }; }, []);
  useDismissOnOutsideOrEscape(open, menuRef, () => setOpen(false));
  useEffect(() => { if (open) listRef.current?.querySelector<HTMLButtonElement>('[role="menuitem"]:not(:disabled)')?.focus(); }, [open]);

  const canClose = !readOnly && Boolean(status && status !== 'closed');
  const canEnforceCasual = !readOnly && Boolean(status && ['active', 'waiting_approval'].includes(status) && source && ['chat', 'slack'].includes(source));

  const handleViewReport = async () => {
    setOpen(false);
    if (loadingRef.current) return;
    const reqId = eventId, seq = ++reportSeqRef.current;
    loadingRef.current = true; setLoadingReport(true); setReportErr(null);
    try {
      const data = await getEventReport(reqId);
      if (mountedRef.current && eventIdRef.current === reqId && reportSeqRef.current === seq) setReport(data.markdown);
    } catch (err) {
      if (mountedRef.current && eventIdRef.current === reqId && reportSeqRef.current === seq) setReportErr(err instanceof Error ? err.message : 'Failed to load report');
    } finally {
      if (reportSeqRef.current === seq) { loadingRef.current = false; if (mountedRef.current && eventIdRef.current === reqId) setLoadingReport(false); }
    }
  };

  const handleConfirm = async () => {
    if (readOnly || !confirmKind || busyRef.current) return;
    const reqId = eventId;
    busyRef.current = true; setBusy(true); setActionErr(null);
    try {
      await (confirmKind === 'close' ? closeEvent(reqId) : enforceCasualDomain(reqId));
      if (queryClient) {
        for (const k of [['activeEvents'], ['waitingApprovalEvents'], ['closedEvents'], ['eventDocument', reqId]]) void queryClient.invalidateQueries({ queryKey: k });
      }
      if (mountedRef.current && eventIdRef.current === reqId) setConfirmKind(null);
    } catch (err) {
      dispatchOpsError(err, reqId);
      if (mountedRef.current && eventIdRef.current === reqId) setActionErr(err instanceof Error ? err.message : 'Action failed');
    } finally {
      busyRef.current = false;
      if (mountedRef.current && eventIdRef.current === reqId) setBusy(false);
    }
  };

  const openConfirm = (kind: 'close' | 'casual') => { setOpen(false); triggerRef.current?.focus(); setActionErr(null); setConfirmKind(kind); };
  const handleCopyId = () => { setOpen(false); try { void Promise.resolve(navigator.clipboard?.writeText(sanitizeClipboardText(eventId))).catch(() => {}); } catch { /* ignore */ } };
  const isClose = confirmKind === 'close';
  return (
    <div ref={menuRef} className="relative flex-shrink-0">
      <button ref={triggerRef} type="button" aria-label="Session actions" aria-haspopup="menu" aria-expanded={open} title="Session actions" onClick={() => setOpen((v) => !v)} className="p-1 rounded text-text-muted hover:text-text-primary hover:bg-bg-tertiary transition-colors"><MoreHorizontal size={14} /></button>
      {open && (
        <div ref={listRef} role="menu" onKeyDown={handleMenuKeyDown} className="absolute left-0 top-full mt-1 w-48 rounded-lg border border-border bg-bg-secondary shadow-xl py-1 z-50">
          <button type="button" role="menuitem" onClick={handleCopyId} className={ITEM_CLS}><Copy size={13} /><span>Copy Event ID</span></button>
          <button type="button" role="menuitem" disabled={loadingReport} onClick={() => void handleViewReport()} className={ITEM_CLS}><FileText size={13} /><span>{loadingReport ? 'Loading report…' : 'View Report'}</span></button>
          {canEnforceCasual && <button type="button" role="menuitem" onClick={() => openConfirm('casual')} className={ITEM_CLS}><ShieldAlert size={13} className="text-blue-400" /><span>Enforce Casual</span></button>}
          {canClose && <button type="button" role="menuitem" onClick={() => openConfirm('close')} className={`${ITEM_CLS} text-rose-300 hover:text-rose-200`}><Trash2 size={13} /><span>Force Close</span></button>}
          {onDeselectEvent && <button type="button" role="menuitem" onClick={() => { setOpen(false); onDeselectEvent(); }} className={ITEM_CLS}><X size={13} /><span>Close Session</span></button>}
        </div>
      )}
      {loadingReport && <div role="status" className="fixed top-12 right-4 z-50 flex items-center gap-2 rounded-lg border border-border bg-bg-secondary px-3 py-2 text-xs text-text-secondary shadow-lg"><span>Loading report…</span><button type="button" aria-label="Cancel report loading" onClick={() => { reportSeqRef.current += 1; loadingRef.current = false; setLoadingReport(false); }} className="p-0.5 hover:text-text-primary"><X size={12} /></button></div>}
      {reportErr && <div role="alert" className="fixed top-12 right-4 z-50 flex items-center gap-2 rounded-lg border border-rose-500/40 bg-rose-950/90 px-3 py-2 text-xs text-rose-200 shadow-lg"><span>{reportErr}</span><button type="button" aria-label="Dismiss report error" onClick={() => setReportErr(null)} className="p-0.5 hover:text-white"><X size={12} /></button></div>}
      {report !== null && (
        <ErrorBoundary resetKey={report} fallback={<div role="alert" className="fixed top-12 right-4 z-50 flex items-center gap-2 rounded-lg border border-rose-500/40 bg-rose-950/90 px-3 py-2 text-xs text-rose-200 shadow-lg"><span>Failed to load report viewer.</span><button type="button" aria-label="Dismiss viewer error" onClick={() => setReport(null)} className="p-0.5 hover:text-white"><X size={12} /></button></div>}>
          <Suspense fallback={<div role="status" className="fixed top-12 right-4 z-50 rounded-lg border border-border bg-bg-secondary px-3 py-2 text-xs text-text-secondary shadow-lg">Loading viewer…</div>}><MarkdownViewer filename={`event-${eventId}.md`} content={report} onClose={() => setReport(null)} /></Suspense>
        </ErrorBoundary>
      )}
      <ConfirmDialog open={confirmKind !== null} title={isClose ? 'Force Close Event' : 'Enforce CASUAL Domain'} description={isClose ? `Force-close event ${eventId}? This stops all Brain processing.` : `Enforce CASUAL domain on ${eventId}? This restricts FRIDAY to conversational tools only.`} confirmLabel={isClose ? 'Force Close' : 'Enforce Casual'} tone={isClose ? 'danger' : 'warning'} busy={busy} error={actionErr} onConfirm={() => void handleConfirm()} onCancel={() => { if (!busy) setConfirmKind(null); }} />
    </div>
  );
}
