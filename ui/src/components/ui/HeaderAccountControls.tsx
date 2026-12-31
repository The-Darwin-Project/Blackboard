// BlackBoard/ui/src/components/ui/HeaderAccountControls.tsx
// @ai-rules:
// 1. [Constraint]: <= 95L; shared QueryClient-safe account utility controls (Profile, Admin badge, standalone Sign Out).
// 2. [Pattern]: Guards useIamMe/useInboxCount behind QueryClientContext so isolated header tests render cleanly.
import { QueryClientContext } from '@tanstack/react-query';
import { useContext, useState } from 'react';
import { Link } from 'react-router-dom';
import { LogOut, Shield, User } from 'lucide-react';
import { useAuth } from '../../contexts/AuthContext';
import { deriveAdminAccess } from '../../constants/navigation';
import { useIamMe, useInboxCount } from '../../hooks/useIam';
import ProfilePreferencesModal from '../onboarding/ProfilePreferencesModal';
import ConfirmDialog from './ConfirmDialog';

const CTRL_BASE = 'flex items-center gap-1.5 px-2.5 py-1 rounded border text-xs font-medium transition-colors whitespace-nowrap';
const btnCls = (active: boolean) =>
  `${CTRL_BASE} ${active ? 'bg-accent/20 border-accent/50 text-accent-text' : 'bg-bg-tertiary border-border hover:border-accent/40 text-text-secondary hover:text-text-primary'}`;

function QueryBackedAccountControls({ activeTab }: { activeTab?: string }) {
  const auth = useAuth();
  const { data: iamMe } = useIamMe();
  const { iamEnabled, canPollInbox, showAdminLink } = deriveAdminAccess(iamMe);
  const { data: inboxCount } = useInboxCount(canPollInbox);
  const pendingCount = inboxCount?.count ?? 0;
  const [showProfile, setShowProfile] = useState(false);
  const [confirmLogout, setConfirmLogout] = useState(false);

  return (
    <>
      {iamEnabled && (
        <button type="button" onClick={() => setShowProfile(true)} className={btnCls(false)} title="Profile & Preferences">
          <User size={13} className="text-accent-text" />
          <span className="hidden xl:inline">Profile</span>
        </button>
      )}
      {showAdminLink && (
        <Link to="/admin" aria-current={activeTab === '/admin' ? 'page' : undefined} className={btnCls(activeTab === '/admin')} title="IAM & Access Administration">
          <Shield size={13} className="text-accent-text" />
          <span className="hidden xl:inline">Admin{pendingCount > 0 ? ` (${pendingCount})` : ''}</span>
          {pendingCount > 0 && <span className="xl:hidden">({pendingCount})</span>}
        </Link>
      )}
      {auth?.isAuthenticated && !iamEnabled && (
        <button type="button" onClick={() => setConfirmLogout(true)} className={btnCls(false)} title="Sign Out">
          <LogOut size={13} className="text-accent-text" />
          <span className="hidden xl:inline">Sign Out</span>
        </button>
      )}
      {showProfile && iamMe && <ProfilePreferencesModal iamMe={iamMe} onClose={() => setShowProfile(false)} />}
      <ConfirmDialog
        open={confirmLogout} title="Sign out"
        description="End your current Darwin session and redirect to the identity provider?"
        confirmLabel="Sign Out" tone="warning"
        onConfirm={() => { setConfirmLogout(false); auth.logout(); }}
        onCancel={() => setConfirmLogout(false)}
      />
    </>
  );
}

export default function HeaderAccountControls({ activeTab }: { activeTab?: string }) {
  const queryClient = useContext(QueryClientContext);
  const auth = useAuth();
  const [showProfile, setShowProfile] = useState(false);
  const [confirmLogout, setConfirmLogout] = useState(false);

  if (queryClient) return <QueryBackedAccountControls activeTab={activeTab} />;

  const fallbackIam = Boolean(auth?.iamEnabled);
  return (
    <>
      {fallbackIam && (
        <button type="button" onClick={() => setShowProfile(true)} className={btnCls(false)} title="Profile & Preferences">
          <User size={13} className="text-accent-text" />
          <span className="hidden xl:inline">Profile</span>
        </button>
      )}
      {auth?.isAuthenticated && !fallbackIam && (
        <button type="button" onClick={() => setConfirmLogout(true)} className={btnCls(false)} title="Sign Out">
          <LogOut size={13} className="text-accent-text" />
          <span className="hidden xl:inline">Sign Out</span>
        </button>
      )}
      {showProfile && <ProfilePreferencesModal onClose={() => setShowProfile(false)} />}
      <ConfirmDialog
        open={confirmLogout} title="Sign out"
        description="End your current Darwin session and redirect to the identity provider?"
        confirmLabel="Sign Out" tone="warning"
        onConfirm={() => { setConfirmLogout(false); auth.logout(); }}
        onCancel={() => setConfirmLogout(false)}
      />
    </>
  );
}
