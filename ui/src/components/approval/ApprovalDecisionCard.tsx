// ui/src/components/approval/ApprovalDecisionCard.tsx
// @ai-rules:
// 1. [Constraint]: Component must be <= 100 lines.
// 2. [Pattern]: Hooks MUST be strictly above early return null!

import { useState, useRef, useEffect, useMemo, useId } from 'react';
import type { ApprovalBinding, ConversationTurn, ApprovalOption, DecisionPayload } from '../../api/types';
import { ApiError, submitApprovalDecision } from '../../api/client';
import { ApprovalWriteInBox } from './ApprovalWriteInBox';
import { ApprovalBindingBanner } from './ApprovalBindingBanner';
import { ApprovalStatusAlerts, type ApprovalCardErrState } from './ApprovalStatusAlerts';

interface Props { eventId: string; turn: ConversationTurn; approvalBinding?: ApprovalBinding | null; onStatusChange?: () => void; }

export function ApprovalDecisionCard({ eventId, turn, approvalBinding, onStatusChange }: Props) {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [writeInText, setWriteInText] = useState('');
  const [writeInImage, setWriteInImage] = useState<string | null>(null);
  const [err, setErr] = useState<ApprovalCardErrState | null>(null);
  const [busy, setBusy] = useState(false);
  const inFlightRef = useRef(false);
  const reqSeqRef = useRef(0);
  const mountedRef = useRef(true);
  const radioGroup = useId();
  const binding = turn.approval_binding ?? approvalBinding;
  const isUnboundMerge = binding?.binding_status === 'unbound_merge_risk';

  useEffect(() => { mountedRef.current = true; return () => { mountedRef.current = false; }; }, []);

  useEffect(() => {
    setSelectedId(null); setWriteInText(''); setWriteInImage(null);
    setErr(null); setBusy(false);
    inFlightRef.current = false; reqSeqRef.current++;
  }, [eventId, turn.turn, turn.approval_id]);

  const options = useMemo<ApprovalOption[]>(() => {
    const base = turn.approval_options?.length ? turn.approval_options : [
      { id: 'approve', label: 'Approve plan', effect: 'approve' },
      { id: 'reject', label: 'Reject plan', effect: 'reject' }
    ] as ApprovalOption[];
    return [...base, { id: '__write_in__', label: 'Write-in custom instruction', effect: 'steer' }];
  }, [turn.approval_options]);

  const selectedOpt = options.find(o => o.id === selectedId);
  const canSubmit = Boolean(selectedOpt && !(isUnboundMerge && selectedOpt.effect === 'approve') && (selectedId !== '__write_in__' || writeInText.trim() || writeInImage));

  const handleSubmit = async (expectedSha?: string) => {
    if (!canSubmit || !selectedId || inFlightRef.current) return;
    const seq = ++reqSeqRef.current;
    setBusy(true); setErr(null); inFlightRef.current = true;
    try {
      const payload: DecisionPayload = {
        option_id: selectedId,
        ...(turn.approval_id && { approval_id: turn.approval_id }),
        ...(selectedId === '__write_in__' && { write_in_text: writeInText.trim() }),
        ...(selectedId === '__write_in__' && writeInImage && { image: writeInImage }),
        ...(expectedSha && { expected_sha: expectedSha })
      };
      await submitApprovalDecision(eventId, payload);
      if (mountedRef.current && seq === reqSeqRef.current) onStatusChange?.();
    } catch (e: unknown) {
      if (!mountedRef.current || seq !== reqSeqRef.current) return;
      const apiErr = e instanceof ApiError ? e : null;
      const body = apiErr?.body as Record<string, unknown> | undefined;
      const status = apiErr?.status ?? 0;
      const detail = apiErr?.detail || (body?.detail as string) || (e instanceof Error ? e.message : String(e));
      if (status === 409 && (body?.code === 'sha_drift' || (!body?.code && body?.live_sha))) {
        setErr({ type: 'drift', detail, liveSha: body?.live_sha as string, reqSha: body?.approval_requested_sha as string });
      } else if (status === 409 && (body?.code === 'closed' || body?.code === 'sha_unresolvable')) {
        setErr({ type: 'blocked', detail });
      } else setErr({ type: 'other', detail });
    } finally {
      if (mountedRef.current && seq === reqSeqRef.current) { setBusy(false); inFlightRef.current = false; }
    }
  };

  return (
    <fieldset data-pending-approval="true" style={{ marginTop: 12, padding: 12, borderRadius: 6, border: '1px solid #3b82f688', background: '#1e3a8a33' }} disabled={busy}>
      <legend style={{ fontSize: 12, fontWeight: 600, color: '#60a5fa', padding: '0 4px' }}>Approval Required</legend>
      <ApprovalBindingBanner binding={binding} />
      <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        {options.map(o => {
          const optDisabled = busy || (isUnboundMerge && o.effect === 'approve');
          return (
            <label key={o.id} style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: optDisabled ? 'not-allowed' : 'pointer', opacity: optDisabled ? 0.5 : 1 }}>
              <input type="radio" name={radioGroup} checked={selectedId === o.id} onChange={() => { setSelectedId(o.id); setErr(null); }} disabled={optDisabled} />
              <span style={{ fontSize: 14, color: '#e2e8f0' }}>{o.label}</span>
            </label>
          );
        })}
      </div>
      {selectedId === '__write_in__' && <ApprovalWriteInBox text={writeInText} setText={setWriteInText} image={writeInImage} setImage={setWriteInImage} disabled={busy} />}
      <div style={{ marginTop: 12, display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
        <button type="button" disabled={!canSubmit} onClick={() => handleSubmit()} style={{ padding: '6px 16px', backgroundColor: '#1d4ed8', color: '#ffffff', border: 'none', borderRadius: 4, cursor: canSubmit ? 'pointer' : 'not-allowed', opacity: canSubmit ? 1 : 0.5 }}>Submit</button>
        <ApprovalStatusAlerts err={err} onConfirmDrift={handleSubmit} onDismiss={() => setErr(null)} />
      </div>
    </fieldset>
  );
}
