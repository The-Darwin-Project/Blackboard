// BlackBoard/ui/src/components/onboarding/OnboardingWizard.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; rendered by AuthGate before WebSocketProvider when onboarding enforcement is active.
// 2. [Pattern]: Uses nullable drafts (0 useEffect setState), omits 'global' scope for non-admins, and submits exact 5.3.1 keys.
import { useRef, useState, type FormEvent } from 'react';
import { extractIamError } from '../../api/iam';
import { DEFAULT_LOGIN_DISCLAIMER } from '../../api/iamOnboarding';
import type { IamMeResponse, WorkspaceScope, WorkspaceView } from '../../api/types';
import { useAuth } from '../../contexts/AuthContext';
import { useIamTeams } from '../../hooks/useIam';
import { useSubmitOnboarding } from '../../hooks/useOnboarding';
import { AdminBtn, AdminInput, AdminSelect, ErrorBanner } from '../admin/AdminPrimitives';
import OnboardingTeamSection from './OnboardingTeamSection';

export default function OnboardingWizard({ iamMe }: { iamMe: IamMeResponse }) {
  const auth = useAuth();
  const { data: teams = [], isLoading: teamsLoading, isError: teamsError } = useIamTeams(true);
  const submitMut = useSubmitOnboarding();
  const submittingRef = useRef(false);
  const [displayDraft, setDisplayDraft] = useState<string | null>(null);
  const [ghDraft, setGhDraft] = useState<string | null>(null);
  const [glDraft, setGlDraft] = useState<string | null>(null);
  const [viewDraft, setViewDraft] = useState<WorkspaceView | null>(null);
  const [scopeDraft, setScopeDraft] = useState<WorkspaceScope | null>(null);
  const [joinSlugs, setJoinSlugs] = useState<string[]>([]);
  const [requestAssist, setRequestAssist] = useState(false);
  const [assistMsg, setAssistMsg] = useState('');
  const [govAck, setGovAck] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const isAdmin = Boolean(iamMe.is_platform_admin);
  const displayName = displayDraft ?? (iamMe.display_name || iamMe.full_name || iamMe.email || '');
  const githubUsername = ghDraft ?? (iamMe.github_username ?? '');
  const gitlabUsername = glDraft ?? (iamMe.gitlab_username ?? '');
  const defaultView: WorkspaceView = viewDraft ?? iamMe.default_view ?? (isAdmin ? 'ops' : 'workspace');
  const rawScope: WorkspaceScope = scopeDraft ?? iamMe.default_scope ?? 'private';
  const defaultScope: WorkspaceScope = !isAdmin && rawScope === 'global' ? 'private' : rawScope;
  const toggleSlug = (slug: string) => setJoinSlugs((p) => (p.includes(slug) ? p.filter((s) => s !== slug) : p.length < 10 ? [...p, slug] : p));

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (submittingRef.current) return;
    setErr(null);
    if (!govAck) { setErr('Policy acknowledgment is required.'); return; }
    submittingRef.current = true;
    try {
      await submitMut.mutateAsync({
        display_name: displayName.trim(), github_username: githubUsername.trim() || null,
        gitlab_username: gitlabUsername.trim() || null, default_view: defaultView, default_scope: defaultScope,
        join_team_slugs: joinSlugs, request_assistance: requestAssist, assistance_message: assistMsg.trim(), ai_governance_ack: govAck,
      });
    } catch (ex) { setErr(extractIamError(ex)); }
    finally { submittingRef.current = false; }
  };

  return (
    <div className="min-h-screen bg-bg-primary flex items-center justify-center p-4">
      <form onSubmit={onSubmit} className="w-full max-w-lg rounded-lg border border-border bg-bg-secondary p-6 space-y-4">
        <div>
          <h1 className="text-base font-semibold text-text-primary">Welcome to Darwin</h1>
          <p className="text-xs text-text-muted">Complete your profile and policy acknowledgment to continue.</p>
        </div>
        <ErrorBanner message={err} onDismiss={() => setErr(null)} />
        <label className="block space-y-1 text-xs font-medium text-text-secondary"><span>Display Name</span>
          <AdminInput required maxLength={120} value={displayName} onChange={(e) => setDisplayDraft(e.target.value)} className="w-full" /></label>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <label className="block space-y-1 text-xs font-medium text-text-secondary"><span>GitHub Username (optional)</span>
            <AdminInput maxLength={64} value={githubUsername} onChange={(e) => setGhDraft(e.target.value)} className="w-full" /></label>
          <label className="block space-y-1 text-xs font-medium text-text-secondary"><span>GitLab Username (optional)</span>
            <AdminInput maxLength={64} value={gitlabUsername} onChange={(e) => setGlDraft(e.target.value)} className="w-full" /></label>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <label className="block space-y-1 text-xs font-medium text-text-secondary"><span>Default View</span>
            <AdminSelect value={defaultView} onChange={(e) => setViewDraft(e.target.value as WorkspaceView)} className="w-full">
              <option value="workspace">Agent Workspace</option><option value="ops">Operations Center</option></AdminSelect></label>
          <label className="block space-y-1 text-xs font-medium text-text-secondary"><span>Default scope (applies when workspace scoping is active)</span>
            <AdminSelect value={defaultScope} onChange={(e) => setScopeDraft(e.target.value as WorkspaceScope)} className="w-full">
              <option value="private">Private</option><option value="team">Team</option>{isAdmin && <option value="global">Global</option>}</AdminSelect></label>
        </div>
        <OnboardingTeamSection teams={teams} selectedSlugs={joinSlugs} onToggleSlug={toggleSlug} requestAssistance={requestAssist}
          onToggleAssistance={setRequestAssist} assistanceMessage={assistMsg} onAssistanceMessage={setAssistMsg} teamsLoading={teamsLoading} teamsError={teamsError} />
        <div className="rounded border border-border bg-bg-primary p-3 space-y-2 text-xs text-text-secondary">
          <p>{auth?.loginDisclaimer || DEFAULT_LOGIN_DISCLAIMER}</p>
          <label className="flex items-center gap-2 font-medium text-text-primary cursor-pointer">
            <input type="checkbox" checked={govAck} onChange={(e) => setGovAck(e.target.checked)} />
            <span>I acknowledge and accept this policy</span>
          </label>
        </div>
        <div className="flex justify-end">
          <AdminBtn type="submit" variant="primary" disabled={submitMut.isPending}>{submitMut.isPending ? 'Submitting...' : 'Complete Onboarding'}</AdminBtn>
        </div>
      </form>
    </div>
  );
}
