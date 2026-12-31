// BlackBoard/ui/src/components/admin/AdminBindingsTab.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; platform_admin-only resource bindings management with ConfirmDialog delete & busy/mounted guards.
// 2. [Pattern]: Non-platform admins see read-only bindings list without mutation controls.
import { useEffect, useRef, useState } from 'react';
import { createIamBinding, deleteIamBinding, extractIamError, RESOURCE_TYPES, updateIamBinding } from '../../api/iam';
import type { IamResourceBinding, ResourceType } from '../../api/types';
import { useIamBindings, useIamInvalidation, useIamTeams } from '../../hooks/useIam';
import ConfirmDialog from '../ui/ConfirmDialog';
import { AdminBtn, AdminCard, AdminInput, AdminSelect, Badge, EmptyHint, ErrorBanner } from './AdminPrimitives';

export default function AdminBindingsTab({ isPlatformAdmin, enabled }: { isPlatformAdmin: boolean; enabled: boolean }) {
  const { data: bindings = [], isLoading, error: loadErr } = useIamBindings(enabled);
  const { data: teams = [] } = useIamTeams(enabled);
  const invalidate = useIamInvalidation();
  const [teamSlug, setTeamSlug] = useState('');
  const [resourceType, setResourceType] = useState<ResourceType>('gitlab_repo');
  const [resourceKey, setResourceKey] = useState('');
  const [pendingDelete, setPendingDelete] = useState<IamResourceBinding | null>(null);
  const [deleteErr, setDeleteErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const busyRef = useRef(false);
  const mountedRef = useRef(true);
  useEffect(() => { mountedRef.current = true; return () => { mountedRef.current = false; }; }, []);
  const effectiveTeam = teams.some(t => t.slug === teamSlug) ? teamSlug : (teams[0]?.slug || '');

  const runMut = async (fn: () => Promise<unknown>, onError?: (msg: string) => void) => {
    if (busyRef.current) return false;
    busyRef.current = true; setBusy(true); setErr(null);
    try { await fn(); await invalidate('bindings'); return true; }
    catch (error) {
      const msg = extractIamError(error);
      if (mountedRef.current) { if (onError) onError(msg); else setErr(msg); }
      return false;
    } finally { busyRef.current = false; if (mountedRef.current) setBusy(false); }
  };

  const confirmDelete = async () => {
    if (!pendingDelete) return;
    setDeleteErr(null);
    const ok = await runMut(() => deleteIamBinding(pendingDelete.id), setDeleteErr);
    if (ok && mountedRef.current) setPendingDelete(null);
  };

  return (
    <div className="space-y-4">
      <ErrorBanner message={err || (loadErr ? extractIamError(loadErr) : null)} onDismiss={() => setErr(null)} />
      {!isPlatformAdmin && (
        <div className="rounded border border-border bg-bg-secondary px-3 py-2 text-xs text-text-muted">
          Resource bindings are read-only for Team Admins; Platform Admin privileges are required to create or modify bindings.
        </div>
      )}
      {isPlatformAdmin && (
        <AdminCard title="Bind Resource to Team">
          <form onSubmit={e => { e.preventDefault(); if (effectiveTeam && resourceKey.trim()) void runMut(async () => { await createIamBinding({ team_slug: effectiveTeam, resource_type: resourceType, resource_key: resourceKey.trim() }); if (mountedRef.current) setResourceKey(''); }); }}
            className="grid grid-cols-1 md:grid-cols-4 gap-2 text-xs">
            <AdminSelect value={effectiveTeam} onChange={e => setTeamSlug(e.target.value)} aria-label="Target team">
              {teams.map(t => <option key={t.slug} value={t.slug}>{t.slug}</option>)}
            </AdminSelect>
            <AdminSelect value={resourceType} onChange={e => setResourceType(e.target.value as ResourceType)} aria-label="Resource type">
              {RESOURCE_TYPES.map(rt => <option key={rt} value={rt}>{rt}</option>)}
            </AdminSelect>
            <AdminInput placeholder="resource key (e.g. org/repo)" value={resourceKey} onChange={e => setResourceKey(e.target.value)} required />
            <AdminBtn type="submit" variant="primary" disabled={busy || !effectiveTeam}>Bind Resource</AdminBtn>
          </form>
        </AdminCard>
      )}
      <AdminCard title={`Resource Bindings (${bindings.length})`}>
        {isLoading ? <EmptyHint text="Loading bindings..." /> : bindings.length === 0 ? <EmptyHint text="No resource bindings configured." /> : (
          <div className="space-y-1.5">
            {bindings.map(b => (
              <div key={b.id} className="flex flex-wrap items-center justify-between gap-2 rounded border border-border bg-bg-primary px-3 py-2 text-xs">
                <div className="flex items-center gap-2"><Badge tone="amber">{b.resource_type}</Badge><span className="font-mono text-text-primary">{b.resource_key}</span></div>
                <div className="flex items-center gap-2">
                  {isPlatformAdmin ? (
                    <>
                      <AdminSelect value={b.team_slug} disabled={busy} aria-label={`Team for ${b.resource_key}`}
                        onChange={e => void runMut(() => updateIamBinding(b.id, { team_slug: e.target.value }))}>
                        {teams.map(t => <option key={t.slug} value={t.slug}>{t.slug}</option>)}
                      </AdminSelect>
                      <AdminBtn disabled={busy} onClick={() => { setDeleteErr(null); setPendingDelete(b); }}>Delete</AdminBtn>
                    </>
                  ) : <Badge tone="indigo">{b.team_slug}</Badge>}
                </div>
              </div>
            ))}
          </div>
        )}
      </AdminCard>
      <ConfirmDialog
        open={pendingDelete !== null} title="Delete resource binding"
        description={`Remove binding for ${pendingDelete?.resource_type ?? ''} "${pendingDelete?.resource_key ?? ''}"?`}
        confirmLabel="Confirm Delete" tone="danger" busy={busy} error={deleteErr}
        onConfirm={() => void confirmDelete()} onCancel={() => { if (!busyRef.current) { setDeleteErr(null); setPendingDelete(null); } }}
      />
    </div>
  );
}
