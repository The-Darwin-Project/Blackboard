// BlackBoard/ui/src/components/ScopeSwitcher.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; accessible scope selector (Private, Team: <slug>, Global Fleet (Read-Only) / Global (All)).
// 2. [Pattern]: Hidden when !iamEnabled; reads isPlatformAdmin from WorkspaceScopeContext so no QueryClient is required when unmounted.
import type { ChangeEvent } from 'react';
import { useWorkspaceScope } from '../contexts/WorkspaceScopeContext';
import { parseStoredScope } from '../utils/workspaceScope';

export default function ScopeSwitcher({ className = '' }: { className?: string }) {
  const { iamEnabled, isPlatformAdmin, scopeKey, availableTeams, isReadOnlyGlobal, setScopeSelection } = useWorkspaceScope();

  if (!iamEnabled) return null;

  const handleChange = (e: ChangeEvent<HTMLSelectElement>) => {
    const parsed = parseStoredScope(e.target.value);
    if (parsed) setScopeSelection(parsed.scope, parsed.teamSlug);
  };

  return (
    <div className={`flex items-center gap-1.5 flex-shrink-0 ${className}`}>
      <select
        aria-label="Workspace scope"
        value={scopeKey}
        onChange={handleChange}
        className="rounded border border-border bg-bg-tertiary px-2 py-1 text-xs font-medium text-text-primary focus:border-accent focus:outline-none"
      >
        <option value="private">Private</option>
        {availableTeams.map(slug => (
          <option key={slug} value={`team:${slug}`}>{`Team: ${slug}`}</option>
        ))}
        <option value="global">{isPlatformAdmin ? 'Global (All)' : 'Global Fleet (Read-Only)'}</option>
      </select>
      {isReadOnlyGlobal && (
        <span className="rounded border border-amber-700/50 bg-amber-950/60 px-1.5 py-0.5 text-[10px] font-medium text-amber-300 whitespace-nowrap">
          Read-Only
        </span>
      )}
    </div>
  );
}
