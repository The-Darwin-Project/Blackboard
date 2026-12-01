// BlackBoard/ui/src/components/admin/AdminHealthTab.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; renders IAM PG/Redis/OCP health diagnostics and immutable IAM audit log.
// 2. [Pattern]: Health remains reachable in degraded mode for break-glass/platform admins.
import { extractIamError } from '../../api/iam';
import { useIamAudit, useIamHealth } from '../../hooks/useIam';
import { AdminBtn, AdminCard, Badge, EmptyHint, ErrorBanner } from './AdminPrimitives';

export default function AdminHealthTab({ isPlatformAdmin }: { isPlatformAdmin: boolean }) {
  const { data: health, isLoading: healthLoading, error: healthErr, refetch } = useIamHealth(true);
  const { data: audit = [], isLoading: auditLoading, error: auditErr } = useIamAudit(isPlatformAdmin && Boolean(health?.healthy));

  return (
    <div className="space-y-4">
      <ErrorBanner message={healthErr ? extractIamError(healthErr) : auditErr ? extractIamError(auditErr) : null} />
      <AdminCard title="IAM Subsystem Diagnostics" action={<AdminBtn onClick={() => void refetch()}>Refresh</AdminBtn>}>
        {healthLoading ? <EmptyHint text="Checking IAM health..." /> : !health ? <EmptyHint text="No diagnostics available." /> : (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
            <div className="rounded border border-border bg-bg-primary p-3 space-y-1">
              <div className="text-text-muted">Overall Status</div>
              <Badge tone={health.healthy ? 'emerald' : 'rose'}>{health.healthy ? 'Healthy' : 'Degraded'}</Badge>
            </div>
            <div className="rounded border border-border bg-bg-primary p-3 space-y-1">
              <div className="text-text-muted">Postgres Pool</div>
              <Badge tone={health.pool?.healthy ? 'emerald' : 'rose'}>
                {health.pool?.healthy ? `Up (size ${health.pool.size ?? 0})` : (health.pool?.last_error || 'Unavailable')}
              </Badge>
            </div>
            <div className="rounded border border-border bg-bg-primary p-3 space-y-1">
              <div className="text-text-muted">Redis L1 Cache</div>
              <Badge tone={health.redis?.healthy ? 'emerald' : 'amber'}>{health.redis?.healthy ? 'Connected' : 'Degraded'}</Badge>
            </div>
          </div>
        )}
      </AdminCard>
      {isPlatformAdmin && (
        <AdminCard title={`Recent IAM Audit Log (${audit.length})`}>
          {auditLoading ? <EmptyHint text="Loading audit entries..." /> : audit.length === 0 ? <EmptyHint text="No audit entries." /> : (
            <div className="space-y-1.5 max-h-80 overflow-y-auto">
              {audit.map((entry, idx) => (
                <div key={String(entry.id ?? idx)} className="flex flex-wrap items-center justify-between gap-2 rounded border border-border bg-bg-primary px-3 py-1.5 text-xs">
                  <div className="flex items-center gap-2">
                    <Badge tone="indigo">{entry.action}</Badge>
                    <span className="font-mono text-text-primary">{entry.target_type}:{entry.target_id}</span>
                  </div>
                  <div className="text-text-muted">{entry.actor_email}</div>
                </div>
              ))}
            </div>
          )}
        </AdminCard>
      )}
    </div>
  );
}
