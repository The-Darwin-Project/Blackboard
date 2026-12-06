// BlackBoard/ui/src/components/onboarding/OnboardingTeamSection.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; pure props-driven team selection & assistance request controls for OnboardingWizard.
// 2. [Pattern]: Reuses AdminPrimitives AdminInput and EmptyHint for consistent dark-theme styling.
import type { IamTeam } from '../../api/types';
import { AdminInput, EmptyHint } from '../admin/AdminPrimitives';

interface Props {
  teams: IamTeam[];
  selectedSlugs: string[];
  onToggleSlug: (slug: string) => void;
  requestAssistance: boolean;
  onToggleAssistance: (checked: boolean) => void;
  assistanceMessage: string;
  onAssistanceMessage: (val: string) => void;
  teamsLoading?: boolean;
  teamsError?: boolean;
}

export default function OnboardingTeamSection({
  teams, selectedSlugs, onToggleSlug, requestAssistance,
  onToggleAssistance, assistanceMessage, onAssistanceMessage,
  teamsLoading, teamsError,
}: Props) {
  return (
    <div className="space-y-3 rounded border border-border bg-bg-primary p-3">
      <div className="text-xs font-medium text-text-primary">Team Membership (optional)</div>
      {teamsLoading && <EmptyHint text="Loading teams..." />}
      {teamsError && <EmptyHint text="Teams unavailable — you can still enter with private workspace access." />}
      {!teamsLoading && !teamsError && teams.length === 0 && (
        <EmptyHint text="No teams configured yet. You will start with private workspace access." />
      )}
      {teams.length > 0 && (
        <div className="max-h-32 space-y-1.5 overflow-y-auto">
          {teams.map((t) => (
            <label key={t.slug} className="flex items-center gap-2 text-xs text-text-secondary cursor-pointer">
              <input
                type="checkbox"
                checked={selectedSlugs.includes(t.slug)}
                onChange={() => onToggleSlug(t.slug)}
              />
              <span className="font-medium text-text-primary">{t.name}</span>
              <span className="text-text-muted">({t.slug})</span>
            </label>
          ))}
        </div>
      )}
      <label className="flex items-center gap-2 text-xs text-text-secondary cursor-pointer pt-1">
        <input
          type="checkbox"
          checked={requestAssistance}
          onChange={(e) => onToggleAssistance(e.target.checked)}
        />
        <span>Request admin assistance for team assignment</span>
      </label>
      {requestAssistance && (
        <AdminInput
          value={assistanceMessage}
          onChange={(e) => onAssistanceMessage(e.target.value)}
          placeholder="Optional note for platform admins (max 1000 chars)"
          maxLength={1000}
          className="w-full"
          aria-label="Assistance message"
        />
      )}
    </div>
  );
}
