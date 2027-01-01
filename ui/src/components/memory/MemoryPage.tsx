// BlackBoard/ui/src/components/memory/MemoryPage.tsx
// @ai-rules:
// 1. [Pattern]: Sub-nav with Memories | Lessons | Facts | Field Notes | Extract tabs (shared <Tabs>) + Graph route bridge.
// 2. [Pattern]: ?tab=memories|lessons|facts|field-notes|extract URL query param sync via useSearchParams (defaults to 'memories').
// 3. [Pattern]: Graph button and legacy /memory?tab=graph bookmarks bridge directly to /cortex?view=nebulae
//    (unified Sigma 3-lens Knowledge Nebulae view; legacy GraphView.tsx retired in VMER-2725 PR 4).
import { Navigate, useNavigate, useSearchParams } from 'react-router-dom';
import { Database, BookOpen, FileText, Sparkles, Download, Library, Network } from 'lucide-react';
import Tabs, { TabPanel, type TabItem } from '../ui/Tabs';
import MemoriesView from './MemoriesView';
import LessonsView from './LessonsView';
import KnowledgeView from './KnowledgeView';
import ExtractWizard from './ExtractWizard';
import NotebookPanel from '../notebook/NotebookPanel';

type MemoryTab = 'memories' | 'lessons' | 'facts' | 'field-notes' | 'extract';

const VALID_TABS = new Set<MemoryTab>(['memories', 'lessons', 'facts', 'field-notes', 'extract']);

const MEMORY_TABS: ReadonlyArray<TabItem<MemoryTab>> = [
  { id: 'memories', label: <span className="inline-flex items-center gap-1.5"><Database size={12} />Memories</span> },
  { id: 'lessons', label: <span className="inline-flex items-center gap-1.5"><BookOpen size={12} />Lessons</span> },
  { id: 'facts', label: <span className="inline-flex items-center gap-1.5"><Library size={12} />Facts</span> },
  { id: 'field-notes', label: <span className="inline-flex items-center gap-1.5"><FileText size={12} />Field Notes</span> },
  { id: 'extract', label: <span className="inline-flex items-center gap-1.5"><Sparkles size={12} />Extract</span> },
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

  const handleTabChange = (id: MemoryTab) => {
    setSearchParams({ tab: id });
  };

  return (
    <div className="h-full flex flex-col overflow-hidden">
      <div className="flex-shrink-0 px-4 pt-3 flex items-center justify-between gap-2 border-b border-border bg-bg-secondary/40">
        <div className="flex items-center gap-1 min-w-0 flex-1">
          <Tabs
            tabs={MEMORY_TABS}
            activeId={active}
            onChange={handleTabChange}
            ariaLabel="Memory sections"
            idPrefix="memory"
            variant="pill"
            className="min-w-0"
          />
          <button
            type="button"
            onClick={() => navigate('/cortex?view=nebulae')}
            className="mb-2 inline-flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-medium whitespace-nowrap text-text-muted hover:text-text-secondary hover:bg-bg-tertiary transition-colors focus:outline-none focus-visible:ring-1 focus-visible:ring-accent"
          >
            <Network size={12} />
            Graph
          </button>
        </div>
        <a
          href="/lessons-learned-template.md"
          download
          className="mb-2 flex-shrink-0 inline-flex items-center gap-1 px-2.5 py-1.5 rounded text-xs font-medium text-text-muted hover:text-text-secondary hover:bg-bg-tertiary transition-colors"
          title="Download the Lessons Learned authoring template"
        >
          <Download size={12} /> Template
        </a>
      </div>
      <TabPanel id={active} idPrefix="memory" className="flex-1 overflow-hidden">
        {active === 'memories' && <MemoriesView />}
        {active === 'lessons' && <LessonsView />}
        {active === 'facts' && <KnowledgeView />}
        {active === 'field-notes' && <NotebookPanel />}
        {active === 'extract' && <ExtractWizard />}
      </TabPanel>
    </div>
  );
}
