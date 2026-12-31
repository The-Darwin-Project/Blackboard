// BlackBoard/ui/src/components/onboarding/ProfileSignOutBar.tsx
// @ai-rules:
// 1. [Constraint]: <= 60L; displays signed-in email and ConfirmDialog-backed Sign Out without importing admin/.
import { useState } from 'react';
import { LogOut } from 'lucide-react';
import { useAuth } from '../../contexts/AuthContext';
import ConfirmDialog from '../ui/ConfirmDialog';

export default function ProfileSignOutBar({ email }: { email: string | null }) {
  const auth = useAuth();
  const [confirmOpen, setConfirmOpen] = useState(false);

  if (!email && !auth?.isAuthenticated) return null;

  return (
    <div className="mt-3 flex items-center justify-between gap-2 rounded border border-border bg-bg-primary px-3 py-2 text-xs">
      <div className="min-w-0 truncate text-text-secondary">
        <span className="text-text-muted">Signed in as </span>
        <span className="font-medium text-text-primary">{email || auth?.user?.profile?.email || 'Authenticated user'}</span>
      </div>
      {auth?.isAuthenticated && (
        <button
          type="button"
          onClick={() => setConfirmOpen(true)}
          className="inline-flex items-center gap-1.5 flex-shrink-0 rounded border border-border bg-bg-tertiary px-2.5 py-1 text-xs font-medium text-text-secondary hover:text-text-primary transition-colors"
        >
          <LogOut size={12} />
          <span>Sign Out</span>
        </button>
      )}
      <ConfirmDialog
        open={confirmOpen}
        title="Sign out"
        description="End your current Darwin session and redirect to the identity provider?"
        confirmLabel="Sign Out"
        tone="warning"
        onConfirm={() => { setConfirmOpen(false); auth.logout(); }}
        onCancel={() => setConfirmOpen(false)}
      />
    </div>
  );
}
