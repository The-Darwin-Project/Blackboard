// BlackBoard/ui/src/components/workspace/WorkspaceStarterChips.tsx
// @ai-rules:
// 1. [Pattern]: Chips only populate the prompt via onSelectPrompt; they never submit a session on their own.
// 2. [Constraint]: Honor the disabled prop while a session is being created.
/**
 * Subtle pill starter chips for cold-boot Workspace perspective.
 */
import { STARTER_CHIPS } from './starterChips';

interface WorkspaceStarterChipsProps {
  onSelectPrompt: (prompt: string) => void;
  disabled?: boolean;
}

export default function WorkspaceStarterChips({ onSelectPrompt, disabled }: WorkspaceStarterChipsProps) {
  return (
    <div className="flex flex-wrap justify-center gap-2 w-full max-w-3xl mb-6">
      {STARTER_CHIPS.map((chip) => {
        const Icon = chip.icon;
        return (
          <button
            key={chip.label}
            type="button"
            onClick={() => onSelectPrompt(chip.prompt)}
            disabled={disabled}
            className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full border border-border/70 bg-bg-secondary/60 hover:bg-bg-tertiary hover:border-border text-text-secondary hover:text-text-primary text-xs font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
          >
            <Icon size={14} className="text-accent flex-shrink-0" />
            <span>{chip.label}</span>
          </button>
        );
      })}
    </div>
  );
}
