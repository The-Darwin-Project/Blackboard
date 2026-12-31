// BlackBoard/ui/src/components/onboarding/ProfilePreferencesModal.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; built on shared Modal; ProfileSignOutBar sits outside <form> so Sign Out never submits prefs.
// 2. [Pattern]: Handles useIamMe error/retry, !iam_enabled guard, voluntary onboarding ack, "" clear, and initialFocusRef.
import { useEffect, useLayoutEffect, useRef, useState, type FormEvent } from 'react';
import { extractIamError } from '../../api/iam';
import { DEFAULT_LOGIN_DISCLAIMER } from '../../api/iamOnboarding';
import type { IamMeResponse, WorkspaceScope, WorkspaceView } from '../../api/types';
import { useAuth } from '../../contexts/AuthContext';
import { useIamMe } from '../../hooks/useIam';
import { useMyPendingRequests, usePatchPreferences, useSubmitOnboarding } from '../../hooks/useOnboarding';
import { AdminBtn, AdminInput, AdminSelect, ErrorBanner } from '../admin/AdminPrimitives';
import Modal from '../ui/Modal';
import ProfileSignOutBar from './ProfileSignOutBar';

export default function ProfilePreferencesModal({ iamMe: iamMeProp, onClose }: { iamMe?: IamMeResponse; onClose: () => void }) {
  const auth = useAuth();
  const { data: fetchedMe, isError: meError, refetch: refetchMe } = useIamMe(!iamMeProp);
  const iamMe = iamMeProp ?? fetchedMe;
  const { data: pendingReqs } = useMyPendingRequests(Boolean(iamMe?.iam_enabled && !iamMe?.iam_degraded && iamMe?.email));
  const patchMut = usePatchPreferences();
  const onboardMut = useSubmitOnboarding();
  const isSaving = patchMut.isPending || onboardMut.isPending;
  const mountedRef = useRef(true), submittingRef = useRef(false);
  const nameInputRef = useRef<HTMLInputElement>(null), focusedLoadedRef = useRef(false);
  const [displayDraft, setDisplayDraft] = useState<string | null>(null);
  const [ghDraft, setGhDraft] = useState<string | null>(null), [glDraft, setGlDraft] = useState<string | null>(null);
  const [viewDraft, setViewDraft] = useState<WorkspaceView | null>(null), [scopeDraft, setScopeDraft] = useState<WorkspaceScope | null>(null);
  const [govAck, setGovAck] = useState(false), [err, setErr] = useState<string | null>(null);
  useLayoutEffect(() => { mountedRef.current = true; return () => { mountedRef.current = false; }; }, []);
  useEffect(() => { if (iamMe && !focusedLoadedRef.current) { focusedLoadedRef.current = true; nameInputRef.current?.focus(); } }, [iamMe]);

  if (!iamMe) {
    return (
      <Modal open onClose={onClose} ariaLabel="Profile & Preferences" maxWidthClass="max-w-sm" showCloseButton={false}>
        {meError ? (
          <div className="space-y-3 text-xs">
            <ErrorBanner message="Failed to load profile preferences." />
            <div className="flex justify-end gap-2"><AdminBtn onClick={() => void refetchMe()} variant="primary">Retry</AdminBtn><AdminBtn onClick={onClose}>Close</AdminBtn></div>
          </div>
        ) : (
          <div className="flex items-center justify-between gap-3 text-xs text-text-secondary"><span>Loading profile...</span><AdminBtn onClick={onClose}>Close</AdminBtn></div>
        )}
      </Modal>
    );
  }

  const isAdmin = Boolean(iamMe.is_platform_admin), degraded = Boolean(iamMe.iam_degraded), iamDisabled = !iamMe.iam_enabled;
  const needsAck = !degraded && !iamDisabled && (!iamMe.onboarding_completed_at || !iamMe.ai_governance_ack_at);
  const displayName = displayDraft ?? (iamMe.display_name || iamMe.full_name || iamMe.email || '');
  const githubUsername = ghDraft ?? (iamMe.github_username ?? ''), gitlabUsername = glDraft ?? (iamMe.gitlab_username ?? '');
  const defaultView: WorkspaceView = viewDraft ?? iamMe.default_view ?? (isAdmin ? 'ops' : 'workspace');
  const rawScope: WorkspaceScope = scopeDraft ?? iamMe.default_scope ?? 'private';
  const defaultScope: WorkspaceScope = !isAdmin && rawScope === 'global' ? 'private' : rawScope;
  const pendingCount = (pendingReqs?.join_requests.length ?? 0) + (pendingReqs?.assistance_requests.length ?? 0);

  const onSave = async (e: FormEvent) => {
    e.preventDefault();
    if (submittingRef.current || isSaving || degraded || iamDisabled || !iamMe.email) return;
    setErr(null);
    if (needsAck && !govAck) { setErr('Policy acknowledgment is required.'); return; }
    submittingRef.current = true;
    try {
      if (needsAck) {
        await onboardMut.mutateAsync({ display_name: displayName.trim(), github_username: githubUsername.trim() || null, gitlab_username: gitlabUsername.trim() || null, default_view: defaultView, default_scope: defaultScope, join_team_slugs: [], request_assistance: false, assistance_message: '', ai_governance_ack: govAck });
      } else {
        await patchMut.mutateAsync({ display_name: displayName.trim(), github_username: githubUsername.trim(), gitlab_username: gitlabUsername.trim(), default_view: defaultView, default_scope: defaultScope });
      }
      if (mountedRef.current) onClose();
    } catch (ex) { if (mountedRef.current) setErr(extractIamError(ex)); }
    finally { submittingRef.current = false; }
  };

  return (
    <Modal open onClose={onClose} title="Profile & Preferences" closeDisabled={isSaving} maxWidthClass="max-w-md" initialFocusRef={nameInputRef}>
      <form onSubmit={onSave} className="space-y-3">
        <ErrorBanner message={err || (degraded ? 'IAM service temporarily unavailable; profile editing is disabled.' : null)} onDismiss={() => setErr(null)} />
        <label className="block space-y-1 text-xs font-medium text-text-secondary"><span>Display Name</span>
          <input ref={nameInputRef} required maxLength={120} value={displayName} onChange={(e) => setDisplayDraft(e.target.value)} className="w-full min-w-0 rounded border border-border bg-bg-primary px-2.5 py-1.5 text-xs text-text-primary focus:border-accent focus:outline-none" /></label>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <label className="block space-y-1 text-xs font-medium text-text-secondary"><span>GitHub Username</span><AdminInput maxLength={64} value={githubUsername} onChange={(e) => setGhDraft(e.target.value)} className="w-full" /></label>
          <label className="block space-y-1 text-xs font-medium text-text-secondary"><span>GitLab Username</span><AdminInput maxLength={64} value={gitlabUsername} onChange={(e) => setGlDraft(e.target.value)} className="w-full" /></label>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <label className="block space-y-1 text-xs font-medium text-text-secondary"><span>Default View</span><AdminSelect value={defaultView} onChange={(e) => setViewDraft(e.target.value as WorkspaceView)} className="w-full"><option value="workspace">Agent Workspace</option><option value="ops">Operations Center</option></AdminSelect></label>
          <label className="block space-y-1 text-xs font-medium text-text-secondary"><span>Default Scope</span><AdminSelect value={defaultScope} onChange={(e) => setScopeDraft(e.target.value as WorkspaceScope)} className="w-full"><option value="private">Private</option><option value="team">Team</option>{isAdmin && <option value="global">Global</option>}</AdminSelect></label>
        </div>
        {pendingCount > 0 && <p className="text-[11px] text-text-muted">{pendingCount} pending team/assistance request(s).</p>}
        {needsAck && <div className="rounded border border-border bg-bg-primary p-2.5 space-y-1.5 text-xs text-text-secondary"><p>{auth?.loginDisclaimer || DEFAULT_LOGIN_DISCLAIMER}</p><label className="flex items-center gap-2 font-medium text-text-primary cursor-pointer"><input type="checkbox" checked={govAck} onChange={(e) => setGovAck(e.target.checked)} /><span>I acknowledge and accept this policy</span></label></div>}
        <div className="flex justify-end gap-2 pt-1"><AdminBtn onClick={onClose} disabled={isSaving}>Cancel</AdminBtn><AdminBtn type="submit" variant="primary" disabled={isSaving || degraded || iamDisabled || !iamMe.email}>Save</AdminBtn></div>
      </form>
      <ProfileSignOutBar email={iamMe.email} />
    </Modal>
  );
}
