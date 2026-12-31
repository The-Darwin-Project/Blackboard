// BlackBoard/ui/src/components/admin/AdminUserRow.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; single user row with platform-admin toggle (ConfirmDialog on revoke) and L1 cache bust.
// 2. [Pattern]: Reflects backend guardrails: is_platform_admin_source === 'idp' and self-demotion stay disabled.
import { useState } from 'react';
import type { IamUser } from '../../api/types';
import ConfirmDialog from '../ui/ConfirmDialog';
import { AdminBtn, Badge } from './AdminPrimitives';

interface AdminUserRowProps {
  user: IamUser;
  isPlatformAdmin: boolean;
  isSelf: boolean;
  busy: boolean;
  onToggleAdmin: (email: string, next: boolean) => void;
  onBustCache: (email: string) => void;
}

export default function AdminUserRow({
  user, isPlatformAdmin, isSelf, busy, onToggleAdmin, onBustCache,
}: AdminUserRowProps) {
  const [confirmRevoke, setConfirmRevoke] = useState(false);
  const isIdpAdmin = user.is_platform_admin_source === 'idp';
  const cannotToggle = !isPlatformAdmin || busy || isIdpAdmin || (isSelf && user.is_platform_admin);
  const toggleTitle = !isPlatformAdmin
    ? 'Platform Admin required'
    : isIdpAdmin ? 'Managed by IdP group'
      : isSelf && user.is_platform_admin ? 'Cannot demote yourself' : undefined;

  return (
    <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-border bg-bg-primary px-3 py-2 text-xs">
      <div className="space-y-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-medium text-text-primary">{user.email}</span>
          {user.display_name && <span className="text-text-muted">({user.display_name})</span>}
          {user.is_platform_admin && (
            <Badge tone="emerald">platform_admin{user.is_platform_admin_source ? `:${user.is_platform_admin_source}` : ''}</Badge>
          )}
        </div>
        {user.team_memberships.length > 0 && (
          <div className="flex flex-wrap gap-1">
            {user.team_memberships.map(m => (
              <Badge key={`${m.team_slug}-${m.role}`} tone="slate">{m.team_slug}: {m.role}</Badge>
            ))}
          </div>
        )}
      </div>
      {isPlatformAdmin && (
        <div className="flex items-center gap-2">
          <AdminBtn variant={user.is_platform_admin ? 'default' : 'primary'} disabled={cannotToggle} title={toggleTitle}
            onClick={() => (user.is_platform_admin ? setConfirmRevoke(true) : onToggleAdmin(user.email, true))}>
            {user.is_platform_admin ? 'Revoke Admin' : 'Grant Admin'}
          </AdminBtn>
          <AdminBtn disabled={busy} onClick={() => onBustCache(user.email)}>Bust Cache</AdminBtn>
        </div>
      )}
      <ConfirmDialog
        open={confirmRevoke} title="Revoke platform admin"
        description={`Revoke platform admin privileges from "${user.email}"?`}
        confirmLabel="Revoke Admin" tone="warning" busy={busy}
        onConfirm={() => { setConfirmRevoke(false); onToggleAdmin(user.email, false); }}
        onCancel={() => setConfirmRevoke(false)}
      />
    </div>
  );
}
