// BlackBoard/ui/src/components/admin/AdminArgoCDTab.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; uses AdminPrimitives only and gates query on canManage (C-4 zero-403 guarantee).
// 2. [Pattern]: Shows runtime status/access_mode badges, enabled/alerting toggles, Test Connection feedback, CRUD.
import { useState, useRef, useEffect } from 'react';
import { extractIamError } from '../../api/iam';
import type { ArgoCDInstance, ArgoCDInstanceCreateInput, ArgoCDInstanceUpdateInput, ArgoCDTestResult } from '../../api/types';
import { useArgoCDInstances, useCreateArgoCDInstance, useDeleteArgoCDInstance, useTestArgoCDInstance, useUpdateArgoCDInstance } from '../../hooks/useArgoCDInstances';
import AdminArgoCDForm from './AdminArgoCDForm';
import { AdminBtn, AdminCard, Badge, EmptyHint, ErrorBanner } from './AdminPrimitives';

const statusTone = (s: string) => s === 'connected' ? 'emerald' : s === 'degraded' ? 'amber' : s === 'starting' ? 'indigo' : 'slate';

export default function AdminArgoCDTab({ canManage }: { canManage: boolean }) {
  const { data: instances = [], isLoading, error: loadErr } = useArgoCDInstances(canManage);
  const createMut = useCreateArgoCDInstance();
  const updateMut = useUpdateArgoCDInstance();
  const deleteMut = useDeleteArgoCDInstance();
  const testMut = useTestArgoCDInstance();
  const [showCreate, setShowCreate] = useState(false);
  const [editing, setEditing] = useState<ArgoCDInstance | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [testFeedback, setTestFeedback] = useState<{ slug: string; result: ArgoCDTestResult } | null>(null);
  const [dismissedLoadErr, setDismissedLoadErr] = useState<unknown>(null);
  const mounted = useRef(true);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  const formBusy = createMut.isPending || updateMut.isPending;
  const rowBusy = (slug: string) => (updateMut.isPending && updateMut.variables?.slug === slug) || (deleteMut.isPending && deleteMut.variables === slug) || (testMut.isPending && testMut.variables === slug);

  const run = async (fn: () => Promise<unknown>) => {
    setErr(null);
    try { await fn(); } catch (e) { if (mounted.current) setErr(extractIamError(e)); }
  };

  const onSave = async (payload: ArgoCDInstanceCreateInput | ArgoCDInstanceUpdateInput, slug?: string) => {
    if (!canManage) return;
    await run(async () => {
      if (slug) { await updateMut.mutateAsync({ slug, body: payload }); if (mounted.current) setEditing(prev => prev?.slug === slug ? null : prev); }
      else { await createMut.mutateAsync(payload as ArgoCDInstanceCreateInput); if (mounted.current) setShowCreate(false); }
    });
  };

  const onDelete = (slug: string) => {
    if (!canManage) return;
    if (!window.confirm(`Delete ArgoCD instance ${slug}?`)) return;
    void run(async () => { await deleteMut.mutateAsync(slug); if (mounted.current) setEditing(prev => prev?.slug === slug ? null : prev); });
  };

  if (!canManage) {
    return (
      <AdminCard title="ArgoCD Instances">
        <EmptyHint text="Platform administrator access is required to manage ArgoCD instances." />
      </AdminCard>
    );
  }

  return (
    <div className="space-y-4">
      <ErrorBanner message={err || (loadErr && loadErr !== dismissedLoadErr ? extractIamError(loadErr) : null)} onDismiss={() => { setErr(null); if (loadErr) setDismissedLoadErr(loadErr); }} />
      {testFeedback && (
        <div role={testFeedback.result.ok ? 'status' : 'alert'} className={`rounded border px-3 py-2 text-xs ${testFeedback.result.ok ? 'border-emerald-500/40 bg-emerald-950/40 text-emerald-200' : 'border-rose-500/40 bg-rose-950/50 text-rose-200'}`}>
          {testFeedback.result.ok
            ? `${testFeedback.slug}: OK (${testFeedback.result.app_count} apps, ${testFeedback.result.latency_ms}ms${testFeedback.result.server_version ? `, ${testFeedback.result.server_version}` : ''})`
            : `${testFeedback.slug}: failed (${testFeedback.result.error || 'error'})`}
        </div>
      )}
      <AdminCard title={`ArgoCD Instances (${instances.length})`} action={<AdminBtn variant="primary" onClick={() => { setEditing(null); setShowCreate(v => !v); }}>{showCreate ? 'Cancel' : '+ New Instance'}</AdminBtn>}>
        {showCreate && <AdminArgoCDForm busy={formBusy} onSubmit={onSave} onCancel={() => setShowCreate(false)} />}
        {editing && <AdminArgoCDForm key={editing.slug} initial={editing} busy={formBusy} onSubmit={onSave} onCancel={() => setEditing(null)} />}
        {isLoading ? <EmptyHint text="Loading ArgoCD instances..." /> : instances.length === 0 ? <EmptyHint text="No ArgoCD instances registered." /> : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border text-text-muted">
                <tr><th className="py-1.5 pr-3">Instance</th><th className="py-1.5 pr-3">Status</th><th className="py-1.5 pr-3">Mode</th><th className="py-1.5 pr-3">Toggles</th><th className="py-1.5 text-right">Actions</th></tr>
              </thead>
              <tbody className="divide-y divide-border/60">
                {instances.map(inst => (
                  <tr key={inst.slug}>
                    <td className="py-2 pr-3"><div className="font-mono font-semibold text-text-primary">{inst.slug}</div><div className="text-[11px] text-text-muted">{inst.display_name || inst.server_url} · {inst.secret_name}</div></td>
                    <td className="py-2 pr-3"><Badge tone={statusTone(inst.runtime.status)} title={inst.runtime.last_error ?? undefined}>{inst.runtime.status}</Badge><div className="text-[11px] text-text-muted mt-0.5">{inst.runtime.app_count} apps · {inst.runtime.service_count} svc</div></td>
                    <td className="py-2 pr-3"><Badge tone={inst.access_mode === 'readwrite' ? 'amber' : 'indigo'}>{inst.access_mode}</Badge></td>
                    <td className="py-2 pr-3"><div className="flex flex-col gap-1">
                      <label className="inline-flex items-center gap-1.5"><input type="checkbox" checked={inst.enabled} disabled={rowBusy(inst.slug)} aria-label={`Enable ${inst.slug}`} onChange={e => { if (canManage) void run(() => updateMut.mutateAsync({ slug: inst.slug, body: { enabled: e.target.checked } })); }} />Enabled</label>
                      <label className="inline-flex items-center gap-1.5"><input type="checkbox" checked={inst.alerting_enabled} disabled={rowBusy(inst.slug)} aria-label={`Alerting ${inst.slug}`} onChange={e => { if (canManage) void run(() => updateMut.mutateAsync({ slug: inst.slug, body: { alerting_enabled: e.target.checked } })); }} />Alerting</label>
                    </div></td>
                    <td className="py-2 text-right space-x-1.5 whitespace-nowrap">
                      <AdminBtn disabled={rowBusy(inst.slug)} aria-label={`Test connection for ${inst.slug}`} onClick={() => { if (canManage) void run(async () => { const result = await testMut.mutateAsync(inst.slug); if (mounted.current) setTestFeedback({ slug: inst.slug, result }); }); }}>Test Connection</AdminBtn>
                      <AdminBtn disabled={rowBusy(inst.slug)} aria-label={`Edit ${inst.slug}`} onClick={() => { setShowCreate(false); setEditing(inst); }}>Edit</AdminBtn>
                      <AdminBtn disabled={rowBusy(inst.slug)} aria-label={`Delete ${inst.slug}`} onClick={() => onDelete(inst.slug)}>Delete</AdminBtn>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </AdminCard>
    </div>
  );
}
