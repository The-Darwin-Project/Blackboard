// BlackBoard/ui/src/components/admin/AdminUsersTab.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; searchable IAM user directory delegating row actions to AdminUserRow.
// 2. [Pattern]: Platform-admin toggle & cache bust invalidate users + me caches after commit.
import { useMemo, useState } from 'react';
import { bustUserCache, extractIamError, setPlatformAdmin } from '../../api/iam';
import { useIamInvalidation, useIamUsers } from '../../hooks/useIam';
import { AdminCard, AdminInput, EmptyHint, ErrorBanner } from './AdminPrimitives';
import AdminUserRow from './AdminUserRow';

interface AdminUsersTabProps {
  isPlatformAdmin: boolean;
  currentEmail: string | null;
  enabled: boolean;
}

export default function AdminUsersTab({ isPlatformAdmin, currentEmail, enabled }: AdminUsersTabProps) {
  const { data: users = [], isLoading, error: loadErr } = useIamUsers(enabled);
  const invalidate = useIamInvalidation();
  const [query, setQuery] = useState('');
  const [busyEmail, setBusyEmail] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return users;
    return users.filter(u =>
      u.email.toLowerCase().includes(q)
      || u.display_name.toLowerCase().includes(q)
      || u.full_name.toLowerCase().includes(q),
    );
  }, [users, query]);

  const onToggleAdmin = async (email: string, nextAdmin: boolean) => {
    setBusyEmail(email); setErr(null);
    try {
      await setPlatformAdmin(email, nextAdmin);
      await Promise.all([invalidate('users'), invalidate('me')]);
    } catch (e) { setErr(extractIamError(e)); } finally { setBusyEmail(null); }
  };

  const onBustCache = async (email: string) => {
    setBusyEmail(email); setErr(null);
    try { await bustUserCache(email); }
    catch (e) { setErr(extractIamError(e)); } finally { setBusyEmail(null); }
  };

  return (
    <div className="space-y-4">
      <ErrorBanner message={err || (loadErr ? extractIamError(loadErr) : null)} onDismiss={() => setErr(null)} />
      <AdminCard title={`Users (${filtered.length})`} action={
        <AdminInput placeholder="Filter by email or name..." value={query} onChange={e => setQuery(e.target.value)} />
      }>
        {isLoading ? <EmptyHint text="Loading users..." /> : filtered.length === 0 ? <EmptyHint text="No matching users." /> : (
          <div className="space-y-1.5">
            {filtered.map(u => (
              <AdminUserRow
                key={u.email}
                user={u}
                isPlatformAdmin={isPlatformAdmin}
                isSelf={Boolean(currentEmail && u.email.toLowerCase() === currentEmail.toLowerCase())}
                busy={busyEmail === u.email}
                onToggleAdmin={onToggleAdmin}
                onBustCache={onBustCache}
              />
            ))}
          </div>
        )}
      </AdminCard>
    </div>
  );
}
