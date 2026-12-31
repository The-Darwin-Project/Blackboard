// BlackBoard/ui/src/components/admin/AdminArgoCDTab.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; uses AdminPrimitives + ConfirmDialog and gates query on canManage (C-4 zero-403 guarantee).
// 2. [Pattern]: Per-slug Set pending tracking + synchronous busyRef prevent double-submit and cross-row locking.
import { useState, useRef, useEffect } from 'react';
import { extractIamError } from '../../api/iam';
import type { ArgoCDInstance, ArgoCDInstanceCreateInput, ArgoCDInstanceUpdateInput, ArgoCDTestResult } from '../../api/types';
import { useArgoCDInstances, useCreateArgoCDInstance, useDeleteArgoCDInstance, useTestArgoCDInstance, useUpdateArgoCDInstance } from '../../hooks/useArgoCDInstances';
import ConfirmDialog from '../ui/ConfirmDialog';
import AdminArgoCDForm from './AdminArgoCDForm';
import { ArgoCDInstanceTable } from './ArgoCDInstanceRow';
import { AdminBtn, AdminCard, EmptyHint, ErrorBanner } from './AdminPrimitives';

export default function AdminArgoCDTab({ canManage }: { canManage: boolean }) {
  const { data: instances = [], isLoading, error: loadErr } = useArgoCDInstances(canManage);
  const createMut = useCreateArgoCDInstance();
  const updateMut = useUpdateArgoCDInstance();
  const deleteMut = useDeleteArgoCDInstance();
  const testMut = useTestArgoCDInstance();
  const [showCreate, setShowCreate] = useState(false);
  const [editing, setEditing] = useState<ArgoCDInstance | null>(null);
  const [pendingDelete, setPendingDelete] = useState<string | null>(null);
  const [deleteErr, setDeleteErr] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [dismissedLoadErr, setDismissedLoadErr] = useState<unknown>(null);
  const [testFeedback, setTestFeedback] = useState<{ slug: string; result: ArgoCDTestResult } | null>(null);
  const [pendingSlugs, setPendingSlugs] = useState<ReadonlySet<string>>(() => new Set());
  const pendingRef = useRef<Set<string>>(new Set());
  const deletedRef = useRef<Set<string>>(new Set());
  const busyRef = useRef(false);
  const mounted = useRef(true);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);

  const markSlug = (slug: string, active: boolean) => {
    if (active) pendingRef.current.add(slug); else pendingRef.current.delete(slug);
    if (mounted.current) setPendingSlugs(new Set(pendingRef.current));
  };
  const runSlug = async (slug: string, fn: () => Promise<void>) => {
    if (!canManage || pendingRef.current.has(slug)) return;
    setErr(null); markSlug(slug, true);
    try { await fn(); } catch (e) { if (mounted.current) setErr(extractIamError(e)); }
    finally { markSlug(slug, false); }
  };
  const onSave = async (payload: ArgoCDInstanceCreateInput | ArgoCDInstanceUpdateInput, slug?: string) => {
    if (!canManage || busyRef.current || (slug && pendingRef.current.has(slug))) return;
    busyRef.current = true; setErr(null);
    if (slug) markSlug(slug, true);
    try {
      if (slug) {
        await updateMut.mutateAsync({ slug, body: payload });
        if (mounted.current) setEditing(prev => prev?.slug === slug ? null : prev);
      } else {
        const created = await createMut.mutateAsync(payload as ArgoCDInstanceCreateInput);
        deletedRef.current.delete(created.slug ?? (payload as ArgoCDInstanceCreateInput).slug);
        if (mounted.current) setShowCreate(false);
      }
    } catch (e) { if (mounted.current) setErr(extractIamError(e)); }
    finally { busyRef.current = false; if (slug) markSlug(slug, false); }
  };
  const confirmDelete = async () => {
    if (!canManage || !pendingDelete || busyRef.current || pendingRef.current.has(pendingDelete)) return;
    const slug = pendingDelete;
    busyRef.current = true; setDeleteErr(null); markSlug(slug, true);
    try {
      await deleteMut.mutateAsync(slug);
      deletedRef.current.add(slug);
      if (!mounted.current) return;
      setTestFeedback(prev => prev?.slug === slug ? null : prev);
      setEditing(prev => prev?.slug === slug ? null : prev);
      setPendingDelete(prev => prev === slug ? null : prev);
    } catch (e) { if (mounted.current) setDeleteErr(extractIamError(e)); }
    finally { busyRef.current = false; markSlug(slug, false); }
  };
  const onTest = (slug: string) => void runSlug(slug, async () => {
    const result = await testMut.mutateAsync(slug);
    if (mounted.current && !deletedRef.current.has(slug)) setTestFeedback({ slug, result });
  });
  const onToggle = (slug: string, body: ArgoCDInstanceUpdateInput) =>
    void runSlug(slug, async () => { await updateMut.mutateAsync({ slug, body }); });
  const formBusy = createMut.isPending || updateMut.isPending;
  const deleteBusy = Boolean(pendingDelete && pendingSlugs.has(pendingDelete));
  if (!canManage) return <AdminCard title="ArgoCD Instances"><EmptyHint text="Platform administrator access is required to manage ArgoCD instances." /></AdminCard>;
  const fb = testFeedback;
  const fbTone = fb?.result.ok ? 'border-emerald-500/40 bg-emerald-950/40 text-emerald-200' : 'border-rose-500/40 bg-rose-950/50 text-rose-200';
  const fbText = fb ? (fb.result.ok ? `${fb.slug}: OK (${fb.result.app_count} apps, ${fb.result.latency_ms}ms${fb.result.server_version ? `, ${fb.result.server_version}` : ''})` : `${fb.slug}: failed (${fb.result.error || 'error'})`) : '';
  return (
    <div className="space-y-4">
      <ErrorBanner message={err || (loadErr && loadErr !== dismissedLoadErr ? extractIamError(loadErr) : null)} onDismiss={() => { setErr(null); if (loadErr) setDismissedLoadErr(loadErr); }} />
      {fb && <div role={fb.result.ok ? 'status' : 'alert'} className={`rounded border px-3 py-2 text-xs ${fbTone}`}>{fbText}</div>}
      <AdminCard title={`ArgoCD Instances (${instances.length})`} action={<AdminBtn variant="primary" onClick={() => { setEditing(null); setShowCreate(v => !v); }}>{showCreate ? 'Cancel' : '+ New Instance'}</AdminBtn>}>
        {showCreate && <AdminArgoCDForm busy={formBusy} onSubmit={onSave} onCancel={() => setShowCreate(false)} />}
        {editing && <AdminArgoCDForm key={editing.slug} initial={editing} busy={formBusy} onSubmit={onSave} onCancel={() => setEditing(null)} />}
        {isLoading ? <EmptyHint text="Loading ArgoCD instances..." /> : instances.length === 0 ? <EmptyHint text="No ArgoCD instances registered." /> : (
          <ArgoCDInstanceTable instances={instances} pendingSlugs={pendingSlugs} onToggleEnabled={(s, v) => onToggle(s, { enabled: v })} onToggleAlerting={(s, v) => onToggle(s, { alerting_enabled: v })} onTest={onTest} onEdit={i => { setShowCreate(false); setEditing(i); }} onDelete={s => { if (canManage && !pendingRef.current.has(s)) { setDeleteErr(null); setPendingDelete(s); } }} />
        )}
      </AdminCard>
      <ConfirmDialog open={pendingDelete !== null} title="Delete ArgoCD instance" description={`Delete ArgoCD instance "${pendingDelete ?? ''}"?`} confirmLabel="Confirm Delete" tone="danger" busy={deleteBusy} error={deleteErr} onConfirm={() => void confirmDelete()} onCancel={() => { if (!deleteBusy && !busyRef.current) { setDeleteErr(null); setPendingDelete(null); } }} />
    </div>
  );
}
