// BlackBoard/ui/src/components/ui/Tabs.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; WAI-ARIA tablist/tab/tabpanel primitive with roving tabIndex, keyboard nav, and pill/underline variants.
// 2. [Pattern]: TabsContext shares resolved idPrefix so TabPanel derives matching ids when omitted.
import { createContext, useContext, useId, useRef, type KeyboardEvent, type ReactNode } from 'react';

const TabsPrefixContext = createContext<string | undefined>(undefined);

export interface TabItem<T extends string = string> {
  id: T;
  label: ReactNode;
  badge?: number | string;
  disabled?: boolean;
}

export interface TabsProps<T extends string = string> {
  tabs: ReadonlyArray<TabItem<T>>;
  activeId: T;
  onChange: (id: T) => void;
  ariaLabel: string;
  idPrefix?: string;
  variant?: 'pill' | 'underline';
  className?: string;
  children?: ReactNode;
}

export interface TabPanelProps<T extends string = string> {
  id: T;
  idPrefix?: string;
  className?: string;
  children: ReactNode;
}

export function TabPanel<T extends string = string>({ id, idPrefix, className = '', children }: TabPanelProps<T>) {
  const ctxPrefix = useContext(TabsPrefixContext);
  const prefix = idPrefix ?? ctxPrefix ?? 'tabs';
  return (
    <div id={`${prefix}-panel-${id}`} role="tabpanel" aria-labelledby={`${prefix}-tab-${id}`} tabIndex={0} className={className}>
      {children}
    </div>
  );
}

export default function Tabs<T extends string = string>({
  tabs, activeId, onChange, ariaLabel, idPrefix, variant = 'pill', className = '', children,
}: TabsProps<T>) {
  const autoId = useId();
  const prefix = idPrefix ?? autoId;
  const tabRefs = useRef<Map<T, HTMLButtonElement | null>>(new Map());
  const enabled = tabs.filter((t) => !t.disabled);
  const rovingId = enabled.some((t) => t.id === activeId) ? activeId : enabled[0]?.id;

  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (enabled.length === 0) return;
    const currentIdx = enabled.findIndex((t) => t.id === activeId);
    const idx = currentIdx >= 0 ? currentIdx : 0;
    const nextIdx = e.key === 'ArrowRight' ? (idx + 1) % enabled.length
      : e.key === 'ArrowLeft' ? (idx - 1 + enabled.length) % enabled.length
        : e.key === 'Home' ? 0 : e.key === 'End' ? enabled.length - 1 : null;
    if (nextIdx === null) return;
    e.preventDefault();
    const target = enabled[nextIdx];
    onChange(target.id);
    tabRefs.current.get(target.id)?.focus();
  };

  const listCls = variant === 'underline'
    ? 'flex items-center gap-1 overflow-x-auto border-b border-border'
    : 'flex items-center gap-1 overflow-x-auto border-b border-border pb-2';

  return (
    <TabsPrefixContext.Provider value={prefix}>
      <div className={className}>
        <div role="tablist" aria-label={ariaLabel} onKeyDown={onKeyDown} className={listCls}>
          {tabs.map((tab) => {
            const isActive = tab.id === activeId;
            const tabCls = variant === 'underline'
              ? `px-3 py-2 border-b-2 -mb-px text-xs font-medium whitespace-nowrap transition-colors ${isActive ? 'border-accent text-accent-text' : 'border-transparent text-text-muted hover:text-text-secondary hover:border-border'}`
              : `px-3 py-1.5 rounded text-xs font-medium whitespace-nowrap transition-colors ${isActive ? 'bg-accent/20 text-accent-text' : 'text-text-muted hover:text-text-secondary hover:bg-bg-tertiary'}`;
            return (
              <button
                key={tab.id} ref={(el) => { tabRefs.current.set(tab.id, el); }} type="button" role="tab"
                id={`${prefix}-tab-${tab.id}`} aria-selected={isActive} aria-controls={`${prefix}-panel-${tab.id}`}
                tabIndex={tab.id === rovingId ? 0 : -1} disabled={tab.disabled} onClick={() => onChange(tab.id)}
                className={`${tabCls} disabled:opacity-40 disabled:cursor-not-allowed focus:outline-none focus-visible:ring-1 focus-visible:ring-accent`}
              >
                {tab.label}
                {tab.badge !== undefined && tab.badge !== 0 && tab.badge !== '' ? ` (${tab.badge})` : ''}
              </button>
            );
          })}
        </div>
        {children}
      </div>
    </TabsPrefixContext.Provider>
  );
}
