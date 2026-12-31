// BlackBoard/ui/src/components/ui/CommandPalette.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; global Cmd/Ctrl+K quick-jump palette built on shared Modal + overlayStack.
// 2. [Pattern]: Listens for darwin:openCommandPalette; uses initialFocusRef so Escape restores focus to trigger.
import { QueryClientContext } from '@tanstack/react-query';
import { useContext, useEffect, useId, useMemo, useRef, useState, type KeyboardEvent, type RefObject } from 'react';
import { useNavigate } from 'react-router-dom';
import { Search } from 'lucide-react';
import { buildCommandPaletteItems, deriveAdminAccess } from '../../constants/navigation';
import { useConfig } from '../../hooks/useConfig';
import { useIamMe } from '../../hooks/useIam';
import { OverlayDepthContext } from '../../utils/overlayStack';
import Modal from './Modal';

export const OPEN_COMMAND_PALETTE_EVENT = 'darwin:openCommandPalette';
export interface CommandPaletteItem { id: string; label: string; group: string; keywords?: string; }

function PaletteBody({ items, inputRef, onClose }: {
  items: ReadonlyArray<CommandPaletteItem>;
  inputRef: RefObject<HTMLInputElement | null>;
  onClose: () => void;
}) {
  const navigate = useNavigate();
  const listId = useId();
  const optionRefs = useRef<Array<HTMLDivElement | null>>([]);
  const [query, setQuery] = useState('');
  const [activeIdx, setActiveIdx] = useState(0);
  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return q ? items.filter((it) => `${it.label} ${it.group} ${it.id} ${it.keywords ?? ''}`.toLowerCase().includes(q)) : items;
  }, [items, query]);
  const safeIdx = filtered.length > 0 ? Math.min(activeIdx, filtered.length - 1) : -1;

  useEffect(() => {
    if (safeIdx >= 0) optionRefs.current[safeIdx]?.scrollIntoView?.({ block: 'nearest' });
  }, [safeIdx]);
  const select = (item: CommandPaletteItem) => { navigate(item.id); onClose(); };
  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (!filtered.length) return;
    if (e.key === 'ArrowDown') { e.preventDefault(); setActiveIdx((safeIdx + 1) % filtered.length); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setActiveIdx((safeIdx - 1 + filtered.length) % filtered.length); }
    else if (e.key === 'Enter') {
      if (e.nativeEvent.isComposing || e.keyCode === 229) return;
      e.preventDefault();
      select(filtered[safeIdx]);
    }
  };
  return (
    <div className="space-y-2">
      <div className="flex items-center gap-2 border-b border-border pb-2">
        <Search size={14} className="text-text-muted flex-shrink-0" />
        <input ref={inputRef} type="text" role="combobox" aria-expanded="true" aria-controls={listId}
          aria-activedescendant={safeIdx >= 0 ? `${listId}-opt-${safeIdx}` : undefined} aria-label="Search destinations"
          placeholder="Jump to view..." value={query} onChange={(e) => { setQuery(e.target.value); setActiveIdx(0); }} onKeyDown={onKeyDown}
          className="w-full bg-transparent text-sm text-text-primary placeholder:text-text-muted outline-none" />
      </div>
      <div id={listId} role="listbox" className="max-h-72 overflow-y-auto space-y-0.5">
        {filtered.length === 0 ? <p className="py-4 text-center text-xs text-text-muted">No matching views.</p> : filtered.map((item, i) => (
          <div key={item.id} id={`${listId}-opt-${i}`} ref={(el) => { optionRefs.current[i] = el; }}
            role="option" aria-selected={i === safeIdx} onClick={() => select(item)} onMouseEnter={() => setActiveIdx(i)}
            className={`w-full flex items-center justify-between gap-2 rounded px-2.5 py-1.5 text-left text-xs cursor-pointer transition-colors ${i === safeIdx ? 'bg-accent/20 text-accent-text' : 'text-text-secondary hover:bg-bg-tertiary'}`}>
            <span className="font-medium">{item.label}</span>
            <span className="text-[11px] text-text-muted">{item.group}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

function QueryBackedBody({ inputRef, onClose }: { inputRef: RefObject<HTMLInputElement | null>; onClose: () => void }) {
  const { data: config } = useConfig();
  const { data: iamMe } = useIamMe();
  const { showAdminLink } = deriveAdminAccess(iamMe);
  const items = useMemo(() => buildCommandPaletteItems(Boolean(config?.nightwatcher?.enabled), showAdminLink), [config, showAdminLink]);
  return <PaletteBody items={items} inputRef={inputRef} onClose={onClose} />;
}

export default function CommandPalette({ items }: { items?: ReadonlyArray<CommandPaletteItem> }) {
  const queryClient = useContext(QueryClientContext);
  const depth = useContext(OverlayDepthContext);
  const inputRef = useRef<HTMLInputElement>(null);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const onKeyDown = (e: globalThis.KeyboardEvent) => {
      if (e.repeat || e.isComposing) return;
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); setOpen((v) => !v); }
    };
    const onOpen = () => setOpen(true);
    window.addEventListener('keydown', onKeyDown); window.addEventListener(OPEN_COMMAND_PALETTE_EVENT, onOpen);
    return () => { window.removeEventListener('keydown', onKeyDown); window.removeEventListener(OPEN_COMMAND_PALETTE_EVENT, onOpen); };
  }, []);
  return (
    <OverlayDepthContext.Provider value={depth + 10}>{/* Outranks nested Modal/MarkdownViewer stacks (e.g. depth=1 -> 11). */}
      <Modal open={open} onClose={() => setOpen(false)} ariaLabel="Quick jump" maxWidthClass="max-w-lg" showCloseButton={false} initialFocusRef={inputRef}>
        {open && (items ? <PaletteBody items={items} inputRef={inputRef} onClose={() => setOpen(false)} /> : queryClient ? <QueryBackedBody inputRef={inputRef} onClose={() => setOpen(false)} /> : <PaletteBody items={buildCommandPaletteItems(false, false)} inputRef={inputRef} onClose={() => setOpen(false)} />)}
      </Modal>
    </OverlayDepthContext.Provider>
  );
}
