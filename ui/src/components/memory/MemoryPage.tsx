// BlackBoard/ui/src/components/memory/MemoryPage.tsx
// @ai-rules:
// 1. [Pattern]: Sub-nav with Memories | Lessons | Facts | Graph | Field Notes | Extract tabs.
// 2. [Pattern]: ?tab=memories|lessons|facts|field-notes|extract URL query param sync via useSearchParams (defaults to 'memories').
// 3. [Pattern]: Graph tab and legacy /memory?tab=graph bookmarks bridge directly to /cortex?view=nebulae
//    (unified Sigma 3-lens Knowledge Nebulae view; legacy GraphView.tsx retired in VMER-2725 PR 4).
import { Navigate, useNavigate, useSearchParams } from 'react-router-dom';
import { Database, BookOpen, FileText, Sparkles, Download, Library, Network } from 'lucide-react';
import MemoriesView from './MemoriesView';
import LessonsView from './LessonsView';
import KnowledgeView from './KnowledgeView';
import ExtractWizard from './ExtractWizard';
import NotebookPanel from '../notebook/NotebookPanel';

type MemoryTab = 'memories' | 'lessons' | 'facts' | 'field-notes' | 'extract';
type SubView = MemoryTab | 'graph';

const VALID_TABS = new Set<MemoryTab>(['memories', 'lessons', 'facts', 'field-notes', 'extract']);

const SUB_TABS: { id: SubView; label: string; icon: typeof Database }[] = [
  { id: 'memories', label: 'Memories', icon: Database },
  { id: 'lessons', label: 'Lessons', icon: BookOpen },
  { id: 'facts', label: 'Facts', icon: Library },
  { id: 'graph', label: 'Graph', icon: Network },
  { id: 'field-notes', label: 'Field Notes', icon: FileText },
  { id: 'extract', label: 'Extract', icon: Sparkles },
];

export default function MemoryPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const tabParam = searchParams.get('tab');

  if (tabParam === 'graph') {
    return <Navigate to="/cortex?view=nebulae" replace />;
  }

  const active: MemoryTab = tabParam && VALID_TABS.has(tabParam as MemoryTab)
    ? (tabParam as MemoryTab)
    : 'memories';

  const handleTabClick = (id: SubView) => {
    if (id === 'graph') {
      navigate('/cortex?view=nebulae');
      return;
    }
    setSearchParams({ tab: id });
  };

  return (
    <div className="h-full flex flex-col overflow-hidden">
      <div className="flex-shrink-0 px-4 pt-3 pb-2 flex items-center justify-between border-b border-border">
        <div className="flex items-center gap-1">
          {SUB_TABS.map(tab => {
            const Icon = tab.icon;
            return (
              <button
                key={tab.id}
                type="button"
                aria-current={active === tab.id ? 'page' : undefined}
                onClick={() => handleTabClick(tab.id)}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-medium transition-colors ${
                  active === tab.id
                    ? 'bg-accent/20 text-accent'
                    : 'text-text-muted hover:text-text-secondary hover:bg-bg-tertiary'
                }`}>
                <Icon size={12} />
                {tab.label}
              </button>
            );
          })}
        </div>
        <a href="/lessons-learned-template.md" download
          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded text-xs font-medium text-text-muted hover:text-text-secondary hover:bg-bg-tertiary transition-colors"
          title="Download the Lessons Learned authoring template">
          <Download size={12} /> Template
        </a>
      </div>
      <div className="flex-1 overflow-hidden">
        {active === 'memories' && <MemoriesView />}
        {active === 'lessons' && <LessonsView />}
        {active === 'facts' && <KnowledgeView />}
        {active === 'field-notes' && <NotebookPanel />}
        {active === 'extract' && <ExtractWizard />}
      </div>
    </div>
  );
}
