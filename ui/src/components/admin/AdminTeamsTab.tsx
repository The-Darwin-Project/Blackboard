// BlackBoard/ui/src/components/admin/AdminTeamsTab.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; team list, creation form (platform_admin), and AdminTeamMembersPanel drill-down.
// 2. [Gotcha]: Keep idp_groups strings out of unselected list rows so getByText(/slug/i) never matches idp_group names.
import { useState } from 'react';
import { createIamTeam, deleteIamTeam, extractIamError } from '../../api/iam';
import { useIamInvalidation, useIamTeams } from '../../hooks/useIam';
import { AdminBtn, AdminCard, AdminInput, Badge, EmptyHint, ErrorBanner } from './AdminPrimitives';
import AdminTeamChannelCard from './AdminTeamChannelCard';
import AdminTeamMembersPanel from './AdminTeamMembersPanel';

export default function AdminTeamsTab({ isPlatformAdmin, enabled }: { isPlatformAdmin: boolean; enabled: boolean }) {
  const { data: teams = [], isLoading, error: loadErr } = useIamTeams(enabled);
  const invalidate = useIamInvalidation();
  const [selectedSlug, setSelectedSlug] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [slug, setSlug] = useState('');
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [idpGroups, setIdpGroups] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const selectedTeam = teams.find(t => t.slug === selectedSlug) ?? null;

  const onCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleanSlug = slug.trim().toLowerCase();
    if (!cleanSlug || !name.trim()) return;
    if (!/^[a-z0-9][a-z0-9_-]*$/.test(cleanSlug)) {
      setErr('Team slug must start with a lowercase letter or digit and use only a-z, 0-9, -, _.');
      return;
    }
    setBusy(true); setErr(null);
    try {
      const idp_groups = idpGroups.split(',').map(s => s.trim()).filter(Boolean);
      await createIamTeam({ slug: cleanSlug, name: name.trim(), description: description.trim(), idp_groups });
      setSlug(''); setName(''); setDescription(''); setIdpGroups(''); setShowCreate(false);
      await invalidate('teams');
    } catch (error) { setErr(extractIamError(error)); } finally { setBusy(false); }
  };

  const onDelete = async (targetSlug: string) => {
    if (!window.confirm(`Delete team ${targetSlug}?`)) return;
    setBusy(true); setErr(null);
    try {
      await deleteIamTeam(targetSlug);
      if (selectedSlug === targetSlug) setSelectedSlug(null);
      await Promise.all([invalidate('teams'), invalidate('bindings')]);
    } catch (error) { setErr(extractIamError(error)); } finally { setBusy(false); }
  };

  return (
    <div className="space-y-4">
      <ErrorBanner message={err || (loadErr ? extractIamError(loadErr) : null)} onDismiss={() => setErr(null)} />
      <AdminCard title={`Teams (${teams.length})`} action={isPlatformAdmin ? (
        <AdminBtn variant="primary" onClick={() => setShowCreate(v => !v)}>{showCreate ? 'Cancel' : '+ New Team'}</AdminBtn>
      ) : null}>
        {showCreate && isPlatformAdmin && (
          <form onSubmit={onCreate} className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-[1fr_1fr_1fr_1.3fr_auto] gap-2 rounded border border-border bg-bg-primary p-3">
            <AdminInput className="w-full" placeholder="slug (lowercase, e.g. ci-release)" value={slug} onChange={e => setSlug(e.target.value.toLowerCase())} required />
            <AdminInput className="w-full" placeholder="Display name" value={name} onChange={e => setName(e.target.value)} required />
            <AdminInput className="w-full" placeholder="Description" value={description} onChange={e => setDescription(e.target.value)} />
            <AdminInput className="w-full" placeholder="IdP groups (comma-sep)" value={idpGroups} onChange={e => setIdpGroups(e.target.value)} />
            <AdminBtn type="submit" variant="primary" disabled={busy} className="shrink-0 sm:col-span-2 sm:justify-self-end lg:col-span-1 lg:justify-self-auto">Create</AdminBtn>
          </form>
        )}
        {isLoading ? <EmptyHint text="Loading teams..." /> : teams.length === 0 ? <EmptyHint text="No teams found." /> : (
          <div className="space-y-1.5">
            {teams.map(t => (
              <div key={t.slug} className={`flex items-center justify-between gap-3 rounded border px-3 py-2 text-xs ${
                selectedSlug === t.slug ? 'border-accent/60 bg-accent/10' : 'border-border bg-bg-primary hover:bg-bg-tertiary/40'
              }`}>
                <button type="button" onClick={() => setSelectedSlug(t.slug)} className="flex-1 flex items-center gap-2 text-left cursor-pointer">
                  <span className="font-mono font-semibold text-text-primary">{t.slug}</span>
                  <span className="text-text-secondary">{t.name}</span>
                  <Badge>{t.idp_groups.length} IdP</Badge>
                </button>
                {isPlatformAdmin && <AdminBtn disabled={busy} onClick={() => onDelete(t.slug)}>Delete</AdminBtn>}
              </div>
            ))}
          </div>
        )}
      </AdminCard>
      {selectedTeam && <AdminTeamChannelCard key={selectedTeam.slug} team={selectedTeam} isPlatformAdmin={isPlatformAdmin} />}
      {selectedTeam && <AdminTeamMembersPanel team={selectedTeam} isPlatformAdmin={isPlatformAdmin} />}
    </div>
  );
}
