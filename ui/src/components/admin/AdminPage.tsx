// BlackBoard/ui/src/components/admin/AdminPage.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; root uses h-full overflow-y-auto inside Layout's overflow-hidden Outlet.
// 2. [Pattern]: 6-tab IAM console (Inbox, Teams, Bindings, Users, Health, ArgoCD) gated on useIamMe().
import { useState } from 'react';
import { Shield } from 'lucide-react';
import { useIamMe, useInboxCount } from '../../hooks/useIam';
import { Badge } from './AdminPrimitives';
import AdminInboxTab from './AdminInboxTab';
import AdminTeamsTab from './AdminTeamsTab';
import AdminBindingsTab from './AdminBindingsTab';
import AdminUsersTab from './AdminUsersTab';
import AdminHealthTab from './AdminHealthTab';
import AdminArgoCDTab from './AdminArgoCDTab';

type AdminTab = 'inbox' | 'teams' | 'bindings' | 'users' | 'health' | 'argocd';

const TABS: ReadonlyArray<{ id: AdminTab; label: string }> = [
  { id: 'inbox', label: 'Inbox' },
  { id: 'teams', label: 'Teams' },
  { id: 'bindings', label: 'Bindings' },
  { id: 'users', label: 'Users' },
  { id: 'health', label: 'Health' },
  { id: 'argocd', label: 'ArgoCD' },
];

export default function AdminPage() {
  const [tab, setTab] = useState<AdminTab>('inbox');
  const { data: me, isLoading } = useIamMe();
  const iamEnabled = Boolean(me?.iam_enabled);
  const canPollInbox = iamEnabled && Boolean(me?.is_platform_admin || (me?.managed_team_slugs?.length ?? 0) > 0);
  const { data: inboxCount } = useInboxCount(canPollInbox);
  const isPlatformAdmin = Boolean(me?.is_platform_admin);
  const canManageArgoCD = !isLoading && Boolean(me) && (isPlatformAdmin || (Boolean(me?.iam_degraded) && Boolean(me?.break_glass_eligible)));

  return (
    <div className="h-full overflow-y-auto p-6 space-y-5 bg-bg-primary text-text-primary">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3">
        <div className="flex items-center gap-2.5">
          <Shield size={18} className="text-accent" />
          <h1 className="text-base font-semibold">IAM &amp; Access Administration</h1>
          {me && (
            <Badge tone={me.iam_degraded ? 'amber' : iamEnabled ? 'emerald' : 'slate'}>
              {me.iam_degraded ? 'Degraded' : iamEnabled ? `Active (${me.resolution})` : 'IAM Disabled'}
            </Badge>
          )}
        </div>
        {me?.email && <span className="text-xs text-text-muted">{me.email}</span>}
      </div>

      {me?.iam_degraded && (
        <div role="status" className="rounded border border-amber-500/40 bg-amber-950/40 px-3 py-2 text-xs text-amber-200">
          IAM database is degraded. Mutations are unavailable; inspect Health diagnostics or use break-glass controls.
        </div>
      )}

      {!isLoading && me && !iamEnabled && (
        <div role="status" className="rounded border border-border bg-bg-secondary px-3 py-2 text-xs text-text-secondary">
          IAM enforcement is currently disabled (`iam_enabled=false`). Enable IAM to manage teams, bindings, and approvals.
        </div>
      )}

      <div className="flex items-center gap-1 border-b border-border pb-2">
        {TABS.map(t => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTab(t.id)}
            className={`px-3 py-1.5 rounded text-xs font-medium transition-colors ${
              tab === t.id
                ? 'bg-accent/20 text-accent'
                : 'text-text-muted hover:text-text-secondary hover:bg-bg-tertiary'
            }`}
          >
            {t.label}
            {t.id === 'inbox' && (inboxCount?.count ?? 0) > 0 ? ` (${inboxCount?.count})` : ''}
          </button>
        ))}
      </div>

      {tab === 'inbox' && <AdminInboxTab isPlatformAdmin={isPlatformAdmin} enabled={iamEnabled} />}
      {tab === 'teams' && <AdminTeamsTab isPlatformAdmin={isPlatformAdmin} enabled={iamEnabled} />}
      {tab === 'bindings' && <AdminBindingsTab isPlatformAdmin={isPlatformAdmin} enabled={iamEnabled} />}
      {tab === 'users' && <AdminUsersTab isPlatformAdmin={isPlatformAdmin} currentEmail={me?.email ?? null} enabled={iamEnabled} />}
      {tab === 'health' && <AdminHealthTab isPlatformAdmin={isPlatformAdmin} />}
      {tab === 'argocd' && <AdminArgoCDTab canManage={canManageArgoCD} />}
    </div>
  );
}
