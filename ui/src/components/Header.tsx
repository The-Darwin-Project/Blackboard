// BlackBoard/ui/src/components/Header.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; 5-pillar Ops nav, Cmd+K trigger, Guide link, ScopeSwitcher, shared account controls, and Workspace switcher.
// 2. [Pattern]: Delegates IAM Profile/Admin/Sign Out controls to HeaderAccountControls (QueryClient-safe).
import { Link, useNavigate } from 'react-router-dom';
import { BookOpen, Search, Zap } from 'lucide-react';
import OpsNavPillars from './OpsNavPillars';
import ScopeSwitcher from './ScopeSwitcher';
import { OPEN_COMMAND_PALETTE_EVENT } from './ui/CommandPalette';
import HeaderAccountControls from './ui/HeaderAccountControls';

interface HeaderProps {
  tabs: Array<{ id: string; label: string }>;
  activeTab: string;
  onSelectTab: (id: string) => void;
}

const CTRL_BASE = 'flex items-center gap-1.5 px-2.5 py-1 rounded border text-xs font-medium transition-colors whitespace-nowrap';
const GUIDE_EXCLUDED: ReadonlyArray<string> = ['/guide'];

export default function Header({ tabs, activeTab, onSelectTab }: HeaderProps) {
  const navigate = useNavigate();
  const guideActive = activeTab === '/guide';

  return (
    <header className="flex-shrink-0 bg-bg-secondary border-b border-border px-4 py-1.5 flex items-center gap-3">
      <button type="button" className="flex items-center gap-2.5 cursor-pointer flex-shrink-0" onClick={() => navigate('/')}>
        <img src="/darwin.svg" alt="Darwin" className="w-7 h-7 rounded-lg shadow-sm" />
        <span className="text-sm font-semibold text-text-primary hidden lg:block tracking-tight">Darwin</span>
      </button>

      <OpsNavPillars tabs={tabs} activeTab={activeTab} onSelectTab={onSelectTab} excludeIds={GUIDE_EXCLUDED} />

      <div className="ml-auto flex items-center gap-2 flex-shrink-0">
        <button
          type="button" aria-label="Quick jump (Cmd+K)" title="Quick jump (Cmd+K)"
          onClick={() => window.dispatchEvent(new CustomEvent(OPEN_COMMAND_PALETTE_EVENT))}
          className="p-1.5 rounded border border-border bg-bg-tertiary text-text-secondary hover:text-text-primary hover:border-accent/40 transition-colors"
        >
          <Search size={13} />
        </button>
        <Link
          to="/guide" aria-current={guideActive ? 'page' : undefined} title="Guide"
          className={`${CTRL_BASE} ${guideActive ? 'bg-accent/20 border-accent/50 text-accent-text' : 'bg-bg-tertiary border-border hover:border-accent/40 text-text-secondary hover:text-text-primary'}`}
        >
          <BookOpen size={13} className="text-accent-text" />
          <span className="hidden xl:inline">Guide</span>
        </Link>
        <ScopeSwitcher />
        <HeaderAccountControls activeTab={activeTab} />
        <button
          type="button" onClick={() => navigate('/workspace')}
          className={`${CTRL_BASE} bg-accent/15 border-accent/30 hover:bg-accent/25 text-accent-text`}
          title="Switch to Agent Workspace (Pair Programming Mode)"
        >
          <Zap size={13} className="text-accent-text" />
          <span className="hidden xl:inline">Agent Workspace</span>
          <span className="xl:hidden">Workspace</span>
        </button>
      </div>
    </header>
  );
}
