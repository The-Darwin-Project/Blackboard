// BlackBoard/ui/src/components/admin/AdminInboxTab.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; approves/rejects team join requests and resolves assistance requests.
// 2. [Pattern]: Join request approval ceiling is viewer | member | maintainer; assistance resolution requires platform_admin.
import { useRef, useState } from 'react';
import { decideJoinRequest, extractIamError, resolveAssistanceRequest } from '../../api/iam';
import type { TeamRole } from '../../api/types';
import { useIamInbox, useIamInvalidation, useIamTeams } from '../../hooks/useIam';
import { AdminBtn, AdminCard, AdminSelect, Badge, EmptyHint, ErrorBanner } from './AdminPrimitives';

const JOIN_ROLES: readonly TeamRole[] = ['viewer', 'member', 'maintainer'];

export default function AdminInboxTab({ isPlatformAdmin, enabled }: { isPlatformAdmin: boolean; enabled: boolean }) {
  const { data: inbox, isLoading, error: loadErr } = useIamInbox(enabled);
  const { data: teams = [] } = useIamTeams(enabled);
  const invalidate = useIamInvalidation();
  const [err, setErr] = useState<string | null>(null);
  const [busyIds, setBusyIds] = useState<ReadonlySet<string>>(() => new Set());
  const busyRef = useRef(new Set<string>());
  const [joinRoles, setJoinRoles] = useState<Record<string, TeamRole>>({});
  const [assistTeams, setAssistTeams] = useState<Record<string, string>>({});

  const runAction = async (id: string, fn: () => Promise<unknown>) => {
    if (busyRef.current.has(id)) return;
    busyRef.current.add(id); setBusyIds(new Set(busyRef.current)); setErr(null);
    try { await fn(); await Promise.all([invalidate('inbox'), invalidate('members'), invalidate('users')]); }
    catch (e) { setErr(extractIamError(e)); void invalidate('inbox'); }
    finally { busyRef.current.delete(id); setBusyIds(new Set(busyRef.current)); }
  };

  const joins = inbox?.join_requests ?? [];
  const assists = inbox?.assistance_requests ?? [];
  return (
    <div className="space-y-4">
      <ErrorBanner message={err || (loadErr ? extractIamError(loadErr) : null)} onDismiss={() => setErr(null)} />
      {isLoading && <EmptyHint text="Loading inbox..." />}
      <AdminCard title={`Pending Join Requests (${joins.length})`}>
        {joins.length === 0 ? <EmptyHint text="No pending join requests." /> : (
          <div className="space-y-2">
            {joins.map(req => {
              const role = joinRoles[req.id] ?? (req.requested_role === 'team_admin' ? 'maintainer' : req.requested_role);
              return (
                <div key={req.id} className="flex flex-wrap items-center justify-between gap-3 rounded border border-border bg-bg-primary p-3 text-xs">
                  <div className="space-y-0.5">
                    <div className="flex items-center gap-2 font-medium">
                      <span>{req.requester_email}</span>
                      <Badge tone="indigo">{req.team_slug}</Badge>
                    </div>
                    {req.message && <p className="text-text-muted">{req.message}</p>}
                  </div>
                  <div className="flex items-center gap-2">
                    <AdminSelect value={role} aria-label={`Role for ${req.requester_email}`}
                      onChange={e => setJoinRoles(p => ({ ...p, [req.id]: e.target.value as TeamRole }))}>
                      {JOIN_ROLES.map(r => <option key={r} value={r}>{r}</option>)}
                    </AdminSelect>
                    <AdminBtn variant="primary" disabled={busyIds.has(req.id)} onClick={() => runAction(req.id, () => decideJoinRequest(req.id, { approve: true, role }))}>Approve</AdminBtn>
                    <AdminBtn disabled={busyIds.has(req.id)} onClick={() => runAction(req.id, () => decideJoinRequest(req.id, { approve: false, role }))}>Reject</AdminBtn>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </AdminCard>
      <AdminCard title={`Assistance Requests (${assists.length})`}>
        {assists.length === 0 ? <EmptyHint text="No pending assistance requests." /> : (
          <div className="space-y-2">
            {assists.map(req => (
              <div key={req.id} className="flex flex-wrap items-center justify-between gap-3 rounded border border-border bg-bg-primary p-3 text-xs">
                <div className="space-y-0.5">
                  <div className="font-medium">{req.requester_email}</div>
                  {req.message && <p className="text-text-muted">{req.message}</p>}
                </div>
                {isPlatformAdmin && (
                  <div className="flex items-center gap-2">
                    <AdminSelect value={assistTeams[req.id] ?? ''}
                      onChange={e => setAssistTeams(p => ({ ...p, [req.id]: e.target.value }))}>
                      <option value="">No team</option>
                      {teams.map(t => <option key={t.slug} value={t.slug}>{t.slug}</option>)}
                    </AdminSelect>
                    <AdminBtn variant="primary" disabled={busyIds.has(req.id)}
                      onClick={() => runAction(req.id, () => resolveAssistanceRequest(req.id, { assigned_team_slug: (assistTeams[req.id] ?? '') || null, role: 'member' }))}>
                      Resolve
                    </AdminBtn>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </AdminCard>
    </div>
  );
}
