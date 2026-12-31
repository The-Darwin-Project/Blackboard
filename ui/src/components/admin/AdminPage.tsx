// BlackBoard/ui/src/components/admin/AdminPage.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; root uses h-full overflow-y-auto inside Layout's overflow-hidden Outlet.
// 2. [Pattern]: 6-tab IAM console (Inbox, Teams, Bindings, Users, Health, ArgoCD) using shared WAI-ARIA Tabs synced to ?tab= search param.
import { useSearchParams } from 'react-router-dom';
import { Shield } from 'lucide-react';
import { useIamMe, useInboxCount } from '../../hooks/useIam';
import { Badge } from './AdminPrimitives';
import Tabs, { TabPanel, type TabItem } from '../ui/Tabs';
import AdminInboxTab from './AdminInboxTab';
import AdminTeamsTab from './AdminTeamsTab';
import AdminBindingsTab from './AdminBindingsTab';
import AdminUsersTab from './AdminUsersTab';
import AdminHealthTab from './AdminHealthTab';
import AdminArgoCDTab from './AdminArgoCDTab';

type AdminTab = 'inbox' | 'teams' | 'bindings' | 'users' | 'health' | 'argocd';
const VALID_TABS = new Set<AdminTab>(['inbox', 'teams', 'bindings', 'users', 'health', 'argocd']);

export default function AdminPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const rawTab = searchParams.get('tab');
  const tab: AdminTab = rawTab && VALID_TABS.has(rawTab as AdminTab) ? (rawTab as AdminTab) : 'inbox';
  const { data: me, isLoading } = useIamMe();
  const iamEnabled = Boolean(me?.iam_enabled);
  const canPollInbox = iamEnabled && Boolean(me?.is_platform_admin || (me?.managed_team_slugs?.length ?? 0) > 0);
  const { data: inboxCount } = useInboxCount(canPollInbox);
  const isPlatformAdmin = Boolean(me?.is_platform_admin);
  const canManageArgoCD = !isLoading && Boolean(me) && (isPlatformAdmin || (Boolean(me?.iam_degraded) && Boolean(me?.break_glass_eligible)));

  const tabs: ReadonlyArray<TabItem<AdminTab>> = [
    { id: 'inbox', label: 'Inbox', badge: inboxCount?.count },
    { id: 'teams', label: 'Teams' },
    { id: 'bindings', label: 'Bindings' },
    { id: 'users', label: 'Users' },
    { id: 'health', label: 'Health' },
    { id: 'argocd', label: 'ArgoCD' },
  ];

  const onTabChange = (next: AdminTab) => {
    const params = new URLSearchParams(searchParams);
    params.set('tab', next);
    setSearchParams(params, { replace: true });
  };

  return (
    <div className="h-full overflow-y-auto p-3 sm:p-6 space-y-5 bg-bg-primary text-text-primary">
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

      <Tabs tabs={tabs} activeId={tab} onChange={onTabChange} ariaLabel="IAM administration sections" idPrefix="admin">
        <TabPanel id={tab} idPrefix="admin" className="pt-4">
          {tab === 'inbox' && <AdminInboxTab isPlatformAdmin={isPlatformAdmin} enabled={iamEnabled} />}
          {tab === 'teams' && <AdminTeamsTab isPlatformAdmin={isPlatformAdmin} enabled={iamEnabled} />}
          {tab === 'bindings' && <AdminBindingsTab isPlatformAdmin={isPlatformAdmin} enabled={iamEnabled} />}
          {tab === 'users' && <AdminUsersTab isPlatformAdmin={isPlatformAdmin} currentEmail={me?.email ?? null} enabled={iamEnabled} />}
          {tab === 'health' && <AdminHealthTab isPlatformAdmin={isPlatformAdmin} />}
          {tab === 'argocd' && <AdminArgoCDTab canManage={canManageArgoCD} />}
        </TabPanel>
      </Tabs>
    </div>
  );
}
