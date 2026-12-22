// BlackBoard/ui/src/components/Header.tsx
// @ai-rules:
// 1. [Pattern]: Top bar renders operational tabs, conditional /admin badge (only when iam_enabled), and Agent Workspace switcher.
// 2. [Constraint]: Hide /admin link and disable /api/iam/inbox/count polling when !iamMe?.iam_enabled; poll inbox count ONLY for platform_admin or team_admin.
/**
 * Header for Operations Center layout.
 * Includes logo, operational navigation tabs, and perspective switcher to Agent Workspace.
 */
import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Shield, User, Zap } from 'lucide-react';
import { useIamMe, useInboxCount } from '../hooks/useIam';
import ProfilePreferencesModal from './onboarding/ProfilePreferencesModal';
import ScopeSwitcher from './ScopeSwitcher';

interface HeaderProps {
  tabs: Array<{ id: string; label: string }>;
  activeTab: string;
  onSelectTab: (id: string) => void;
}

export default function Header({ tabs, activeTab, onSelectTab }: HeaderProps) {
  const navigate = useNavigate();
  const { data: iamMe } = useIamMe();
  const iamEnabled = Boolean(iamMe?.iam_enabled);
  const canPollInbox = iamEnabled && Boolean(iamMe?.is_platform_admin || (iamMe?.managed_team_slugs?.length ?? 0) > 0);
  const showAdminLink = canPollInbox || (iamEnabled && Boolean(iamMe?.break_glass_eligible));
  const { data: inboxCount } = useInboxCount(canPollInbox);
  const pendingCount = inboxCount?.count ?? 0;
  const [showProfile, setShowProfile] = useState(false);

  return (
    <header className="flex-shrink-0 bg-bg-secondary border-b border-border px-4 py-1.5 flex items-center gap-4">
      <div className="flex items-center gap-2.5 cursor-pointer flex-shrink-0" onClick={() => navigate('/')}>
        <img src="/darwin.svg" alt="Darwin" className="w-7 h-7 rounded-lg shadow-sm" />
        <span className="text-sm font-semibold text-text-primary hidden lg:block tracking-tight">Darwin</span>
      </div>

      <nav className="flex items-center gap-0.5 overflow-x-auto min-w-0 flex-1">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            onClick={() => onSelectTab(tab.id)}
            className={`px-3 py-1.5 rounded text-xs font-medium transition-colors whitespace-nowrap ${
              activeTab === tab.id
                ? 'bg-accent/20 text-accent'
                : 'text-text-muted hover:text-text-secondary hover:bg-bg-tertiary'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </nav>

      <div className="ml-auto flex items-center gap-2 flex-shrink-0">
        <ScopeSwitcher />
        {iamEnabled && (
          <button
            type="button"
            onClick={() => setShowProfile(true)}
            className="flex items-center gap-1.5 px-2.5 py-1 rounded bg-bg-tertiary border border-border hover:border-accent/40 text-text-secondary hover:text-text-primary text-xs font-medium transition-colors whitespace-nowrap"
            title="Profile & Preferences"
          >
            <User size={13} className="text-accent" />
            <span>Profile</span>
          </button>
        )}
        {showAdminLink && (
          <Link
            to="/admin"
            className="flex items-center gap-1.5 px-2.5 py-1 rounded bg-bg-tertiary border border-border hover:border-accent/40 text-text-secondary hover:text-text-primary text-xs font-medium transition-colors whitespace-nowrap"
            title="IAM & Access Administration"
          >
            <Shield size={13} className="text-accent" />
            <span>Admin{pendingCount > 0 ? ` (${pendingCount})` : ''}</span>
          </Link>
        )}
        <button
          onClick={() => navigate('/workspace')}
          className="flex items-center gap-1.5 px-2.5 py-1 rounded bg-accent/15 border border-accent/30 hover:bg-accent/25 text-accent text-xs font-medium transition-colors whitespace-nowrap"
          title="Switch to Agent Workspace (Pair Programming Mode)"
        >
          <Zap size={13} className="text-accent" />
          <span>Agent Workspace</span>
        </button>
      </div>
      {showProfile && iamMe && (
        <ProfilePreferencesModal iamMe={iamMe} onClose={() => setShowProfile(false)} />
      )}
    </header>
  );
}
