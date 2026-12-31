// BlackBoard/ui/src/components/admin/AdminTeamMembersPanel.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; source='idp' with idp_groups disables Remove and 'viewer' ("Managed by IdP") while enabling >= member promotion.
// 2. [Gotcha]: Keep Add Member form collapsed by default so member row <select> role options remain unambiguous.
import { useId, useState } from 'react';
import { extractIamError, removeTeamMember, TEAM_ROLES, updateIamTeam, upsertTeamMember } from '../../api/iam';
import type { IamTeam, TeamRole } from '../../api/types';
import { useIamInvalidation, useIamUsers, useTeamMembers } from '../../hooks/useIam';
import ConfirmDialog from '../ui/ConfirmDialog';
import { AdminBtn, AdminCard, AdminInput, AdminSelect, Badge, EmptyHint, ErrorBanner } from './AdminPrimitives';

export default function AdminTeamMembersPanel({ team, isPlatformAdmin }: { team: IamTeam; isPlatformAdmin: boolean }) {
  const { data: members = [], isLoading, error: loadErr } = useTeamMembers(team.slug);
  const invalidate = useIamInvalidation();
  const listId = useId();
  const [showAdd, setShowAdd] = useState(false), [newEmail, setNewEmail] = useState('');
  const [newRole, setNewRole] = useState<TeamRole>('member'), [busy, setBusy] = useState(false);
  const [groupsDraft, setGroupsDraft] = useState(team.idp_groups.join(', ')), [editingGroups, setEditingGroups] = useState(false);
  const [pendingRemove, setPendingRemove] = useState<string | null>(null), [removeErr, setRemoveErr] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const { data: allUsers = [] } = useIamUsers(isPlatformAdmin && showAdd);
  const available = allUsers.filter(u => !members.some(m => m.user_email === u.email));

  const runMut = async (fn: () => Promise<unknown>, scopes: Array<'members' | 'teams'> = ['members'], onError?: (msg: string) => void) => {
    setBusy(true); setErr(null);
    try { await fn(); await Promise.all([...scopes.map(s => invalidate(s)), invalidate('users')]); return true; }
    catch (e) { const msg = extractIamError(e); if (onError) onError(msg); else setErr(msg); return false; }
    finally { setBusy(false); }
  };

  const confirmRemove = async () => {
    if (!pendingRemove) return;
    setRemoveErr(null);
    const ok = await runMut(() => removeTeamMember(team.slug, pendingRemove), ['members'], setRemoveErr);
    if (ok) setPendingRemove(null);
  };

  return (
    <AdminCard title={`Members: ${team.name}`} action={<AdminBtn variant="primary" onClick={() => setShowAdd(v => !v)}>{showAdd ? 'Cancel' : '+ Add Member'}</AdminBtn>}>
      <ErrorBanner message={err || (loadErr ? extractIamError(loadErr) : null)} onDismiss={() => setErr(null)} />
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-text-muted">
        {editingGroups ? (
          <div className="flex flex-1 items-center gap-2">
            <AdminInput className="flex-1" value={groupsDraft} onChange={e => setGroupsDraft(e.target.value)} />
            <AdminBtn variant="primary" disabled={busy} onClick={() => void runMut(async () => {
              await updateIamTeam(team.slug, { idp_groups: groupsDraft.split(',').map(s => s.trim()).filter(Boolean) });
              setEditingGroups(false);
            }, ['teams', 'members'])}>Save</AdminBtn>
            <AdminBtn onClick={() => setEditingGroups(false)}>Cancel</AdminBtn>
          </div>
        ) : (
          <>
            <span>IdP groups: {team.idp_groups.length ? team.idp_groups.join(', ') : 'none'}</span>
            {isPlatformAdmin && <AdminBtn onClick={() => { setGroupsDraft(team.idp_groups.join(', ')); setEditingGroups(true); }}>Edit Groups</AdminBtn>}
          </>
        )}
      </div>
      {showAdd && (
        <form onSubmit={e => { e.preventDefault(); if (newEmail.trim()) void runMut(async () => { await upsertTeamMember(team.slug, newEmail.trim(), newRole); setNewEmail(''); setShowAdd(false); }); }}
          className="flex flex-wrap items-center gap-2 rounded border border-border bg-bg-primary p-2.5 text-xs">
          {isPlatformAdmin && available.length > 0 && (
            <AdminSelect aria-label="Existing users" value="" className="max-w-[240px]" onChange={e => { if (e.target.value) setNewEmail(e.target.value); }}>
              <option value="">Pick existing user ({available.length})…</option>
              {available.map(u => <option key={u.email} value={u.email}>{u.display_name ? `${u.display_name} (${u.email})` : u.email}</option>)}
            </AdminSelect>
          )}
          <AdminInput type="email" list={listId} className="min-w-[200px] flex-1" placeholder="user@redhat.com (existing or new)" value={newEmail} onChange={e => setNewEmail(e.target.value)} required />
          <datalist id={listId}>{available.map(u => <option key={u.email} value={u.email}>{u.display_name || u.email}</option>)}</datalist>
          <AdminSelect value={newRole} onChange={e => setNewRole(e.target.value as TeamRole)}>
            {TEAM_ROLES.map(r => <option key={r} value={r} disabled={!isPlatformAdmin && r === 'team_admin'}>{r}</option>)}
          </AdminSelect>
          <AdminBtn type="submit" variant="primary" disabled={busy}>Add</AdminBtn>
        </form>
      )}
      {isLoading ? <EmptyHint text="Loading members..." /> : members.length === 0 ? <EmptyHint text="No members yet." /> : (
        <div className="space-y-1.5">
          {members.map(m => {
            const isIdp = m.source === 'idp' && team.idp_groups.length > 0;
            return (
              <div key={m.user_email} className="flex flex-wrap items-center justify-between gap-2 rounded border border-border bg-bg-primary px-3 py-2 text-xs">
                <div className="flex items-center gap-2"><span className="font-medium text-text-primary">{m.user_email}</span><Badge tone={isIdp ? 'indigo' : 'slate'} title={isIdp ? 'Managed by IdP' : undefined}>{m.source}</Badge></div>
                <div className="flex items-center gap-2">
                  <AdminSelect value={m.role} disabled={busy} aria-label={`Role for ${m.user_email}`} onChange={e => void runMut(() => upsertTeamMember(team.slug, m.user_email, e.target.value as TeamRole))}>
                    {TEAM_ROLES.map(r => <option key={r} value={r} disabled={(isIdp && r === 'viewer') || (!isPlatformAdmin && r === 'team_admin')}>{r}</option>)}
                  </AdminSelect>
                  <AdminBtn disabled={isIdp || busy} title={isIdp ? 'Managed by IdP' : 'Remove member'} onClick={() => { setRemoveErr(null); setPendingRemove(m.user_email); }}>Remove</AdminBtn>
                </div>
              </div>
            );
          })}
        </div>
      )}
      <ConfirmDialog open={pendingRemove !== null} title="Remove team member"
        description={`Remove "${pendingRemove ?? ''}" from team "${team.slug}"?`}
        confirmLabel="Confirm Remove" tone="danger" busy={busy} error={removeErr}
        onConfirm={() => void confirmRemove()} onCancel={() => { if (!busy) { setRemoveErr(null); setPendingRemove(null); } }} />
    </AdminCard>
  );
}
