// BlackBoard/ui/src/components/admin/AdminTeamChannelCard.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; team_admin (for selected team) or platform_admin edits/clears teams.slack_channel_id (G-1).
// 2. [Pattern]: Displays #darwin-infra as default fallback when slack_channel_id is unset.
import { useId, useState, type FormEvent } from 'react';
import { extractIamError, updateIamTeam } from '../../api/iam';
import type { IamTeam } from '../../api/types';
import { useIamInvalidation, useIamMe } from '../../hooks/useIam';
import { AdminBtn, AdminCard, AdminInput, ErrorBanner } from './AdminPrimitives';

export default function AdminTeamChannelCard({ team, isPlatformAdmin }: { team: IamTeam; isPlatformAdmin: boolean }) {
  const inputId = useId();
  const { data: me } = useIamMe();
  const invalidate = useIamInvalidation();
  const [draftState, setDraftState] = useState<{ slug: string; value: string } | null>(null);
  const [busySlug, setBusySlug] = useState<string | null>(null);
  const [errState, setErrState] = useState<{ slug: string; message: string } | null>(null);

  const canEdit = isPlatformAdmin || Boolean(me?.managed_team_slugs?.includes(team.slug));
  const draft = draftState?.slug === team.slug ? draftState.value : null;
  const err = errState?.slug === team.slug ? errState.message : null;
  const busy = busySlug === team.slug;
  const value = draft ?? (team.slack_channel_id ?? '');

  const saveChannel = async (targetSlug: string, nextChannel: string | null) => {
    setBusySlug(targetSlug);
    setErrState(prev => (prev?.slug === targetSlug ? null : prev));
    try {
      await updateIamTeam(targetSlug, { slack_channel_id: nextChannel });
      setDraftState(prev => (prev?.slug === targetSlug ? null : prev));
      await invalidate('teams');
    } catch (e) {
      setErrState({ slug: targetSlug, message: extractIamError(e) });
    } finally {
      setBusySlug(prev => (prev === targetSlug ? null : prev));
    }
  };

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!canEdit || busy) return;
    void saveChannel(team.slug, value.trim() || null);
  };

  return (
    <AdminCard title={`Slack Channel: ${team.name}`}>
      <ErrorBanner message={err} onDismiss={() => setErrState(prev => (prev?.slug === team.slug ? null : prev))} />
      <p className="text-xs text-text-muted">
        {team.slack_channel_id
          ? `Automated team threads post to ${team.slack_channel_id} (fallback: #darwin-infra).`
          : 'No dedicated channel set. Automated team threads fall back to #darwin-infra.'}
      </p>
      <form onSubmit={onSubmit} className="flex flex-wrap items-center gap-2 text-xs">
        <label htmlFor={inputId} className="text-text-secondary font-medium">Slack Channel ID</label>
        <AdminInput
          id={inputId}
          placeholder="C01234ABCDE"
          value={value}
          disabled={!canEdit || busy}
          onChange={e => setDraftState({ slug: team.slug, value: e.target.value })}
          className="flex-1 min-w-[160px]"
        />
        <AdminBtn type="submit" variant="primary" disabled={!canEdit || busy}>Save</AdminBtn>
        <AdminBtn disabled={!canEdit || busy} onClick={() => void saveChannel(team.slug, null)}>Clear</AdminBtn>
      </form>
    </AdminCard>
  );
}
