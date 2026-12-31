// BlackBoard/ui/src/components/OpsNavPillars.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; groups Ops routes into 5 canonical pillars with LIFO Escape/outside-click & menu keyboard nav.
// 2. [Pattern]: Preserves min-w-0 flex-1 on <nav> and renders unknown custom tab IDs directly for isolated tests.
import { useEffect, useRef, useState } from 'react';
import { ChevronDown } from 'lucide-react';
import { OPS_PILLARS, type OpsNavTab } from '../constants/navigation';
import { useDismissOnOutsideOrEscape } from '../hooks/useDismissOnOutsideOrEscape';
import { handleMenuKeyDown } from '../utils/menuKeyboard';

const PILLAR_IDS = new Set<string>(OPS_PILLARS.flatMap((p) => p.ids));

export default function OpsNavPillars({
  tabs, activeTab, onSelectTab, excludeIds = [],
}: {
  tabs: ReadonlyArray<OpsNavTab>;
  activeTab: string;
  onSelectTab: (id: string) => void;
  excludeIds?: ReadonlyArray<string>;
}) {
  const [openKey, setOpenKey] = useState<string | null>(null);
  const navRef = useRef<HTMLElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  useDismissOnOutsideOrEscape(openKey !== null, navRef, () => setOpenKey(null));

  useEffect(() => {
    if (openKey) menuRef.current?.querySelector<HTMLElement>('[role="menuitem"]:not(:disabled)')?.focus();
  }, [openKey]);

  const excluded = new Set(excludeIds);
  const tabMap = new Map(tabs.filter((t) => !excluded.has(t.id)).map((t) => [t.id, t]));
  const customTabs = tabs.filter((t) => !PILLAR_IDS.has(t.id) && !excluded.has(t.id));
  const btnCls = (active: boolean) =>
    `flex items-center gap-1 px-2.5 py-1.5 rounded text-xs font-medium transition-colors whitespace-nowrap ${
      active ? 'bg-accent/20 text-accent-text' : 'text-text-muted hover:text-text-secondary hover:bg-bg-tertiary'
    }`;

  return (
    <nav ref={navRef} aria-label="Operations navigation" className="flex items-center gap-0.5 min-w-0 flex-1">
      {OPS_PILLARS.map((pillar) => {
        const items = pillar.ids.map((id) => tabMap.get(id)).filter((t): t is OpsNavTab => Boolean(t));
        if (items.length === 0) return null;
        if (items.length === 1) {
          const isActive = activeTab === items[0].id;
          return (
            <button key={pillar.key} type="button" onClick={() => { setOpenKey(null); onSelectTab(items[0].id); }}
              aria-current={isActive ? 'page' : undefined} className={btnCls(isActive)}>
              {pillar.label}
            </button>
          );
        }
        const isOpen = openKey === pillar.key;
        const isActive = items.some((it) => it.id === activeTab);
        return (
          <div key={pillar.key} className="relative"
            onBlur={(e) => { if (isOpen && e.relatedTarget && !e.currentTarget.contains(e.relatedTarget as Node)) setOpenKey(null); }}>
            <button type="button" aria-expanded={isOpen} aria-haspopup="menu" aria-current={isActive ? 'true' : undefined}
              onClick={() => setOpenKey(isOpen ? null : pillar.key)} className={btnCls(isActive || isOpen)}>
              <span>{pillar.label}</span>
              <ChevronDown size={12} className={`transition-transform ${isOpen ? 'rotate-180' : ''}`} />
            </button>
            {isOpen && (
              <div ref={menuRef} role="menu" aria-label={pillar.label} onKeyDown={handleMenuKeyDown}
                className="absolute left-0 top-full mt-1 z-40 min-w-[168px] rounded-md border border-border bg-bg-secondary p-1 shadow-xl">
                {items.map((item) => {
                  const selected = activeTab === item.id;
                  return (
                    <button key={item.id} type="button" role="menuitem" aria-current={selected ? 'page' : undefined}
                      onClick={() => { setOpenKey(null); onSelectTab(item.id); }}
                      className={`w-full rounded px-2.5 py-1.5 text-left text-xs font-medium transition-colors ${
                        selected ? 'bg-accent/20 text-accent-text' : 'text-text-secondary hover:text-text-primary hover:bg-bg-tertiary'
                      }`}>
                      {item.label}
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        );
      })}
      {customTabs.map((tab) => (
        <button key={tab.id} type="button" onClick={() => onSelectTab(tab.id)}
          aria-current={activeTab === tab.id ? 'page' : undefined} className={btnCls(activeTab === tab.id)}>
          {tab.label}
        </button>
      ))}
    </nav>
  );
}
