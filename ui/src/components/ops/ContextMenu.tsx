// BlackBoard/ui/src/components/ops/ContextMenu.tsx
// @ai-rules:
// 1. [Pattern]: Generic right-click menu. Items driven by node type. Positioned at cursor, clamped to viewport.
// 2. [Pattern]: Each item has icon (lucide), label, color, and optional danger flag for destructive actions.
// 3. [Constraint]: Dismissed on outside click, Esc, or item click. Keyboard accessible (arrow keys + Enter).
// 4. [Pattern]: Separators rendered as thin horizontal lines between action groups.
import { useCallback, useEffect, useLayoutEffect, useRef, type ReactNode } from 'react';
import { pushOverlayEscape } from '../../utils/overlayStack';

export interface ContextMenuItem {
  id: string;
  label: string;
  icon: ReactNode;
  onClick: () => void;
  color?: string;
  danger?: boolean;
  separator?: boolean;
  disabled?: boolean;
}

interface ContextMenuProps {
  x: number;
  y: number;
  items: ContextMenuItem[];
  onClose: () => void;
}

const ENABLED_MENUITEM_SELECTOR = '[role="menuitem"]:not([disabled])';

export default function ContextMenu({ x, y, items, onClose }: ContextMenuProps) {
  const menuRef = useRef<HTMLDivElement>(null);
  const focusIdx = useRef(0);
  const onCloseRef = useRef(onClose);
  const triggerRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    onCloseRef.current = onClose;
  }, [onClose]);

  const clampPosition = useCallback(() => {
    const el = menuRef.current;
    if (!el) return;
    el.style.left = '0px';
    el.style.top = '0px';
    const rect = el.getBoundingClientRect();
    const left = Math.max(4, Math.min(x, window.innerWidth - rect.width - 8));
    const top = Math.max(4, Math.min(y, window.innerHeight - rect.height - 8));
    el.style.left = `${left}px`;
    el.style.top = `${top}px`;
  }, [x, y]);

  useLayoutEffect(() => {
    clampPosition();
  }, [clampPosition, items]);

  useEffect(() => {
    window.addEventListener('resize', clampPosition);
    return () => window.removeEventListener('resize', clampPosition);
  }, [clampPosition]);

  useEffect(() => {
    const popEscape = pushOverlayEscape(() => onCloseRef.current());
    const onClick = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) onCloseRef.current();
    };
    const onKey = (e: KeyboardEvent) => {
      const enabledItems = Array.from(menuRef.current?.querySelectorAll<HTMLElement>(ENABLED_MENUITEM_SELECTOR) ?? []);
      if (enabledItems.length === 0) return;
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        const activeIdx = enabledItems.indexOf(document.activeElement as HTMLElement);
        const baseIdx = activeIdx >= 0 ? activeIdx : focusIdx.current;
        const delta = e.key === 'ArrowDown' ? 1 : -1;
        focusIdx.current = (baseIdx + delta + enabledItems.length) % enabledItems.length;
        enabledItems[focusIdx.current]?.focus();
      }
    };
    document.addEventListener('mousedown', onClick);
    document.addEventListener('keydown', onKey);
    return () => {
      popEscape();
      document.removeEventListener('mousedown', onClick);
      document.removeEventListener('keydown', onKey);
    };
  }, []);

  useEffect(() => {
    triggerRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const menuEl = menuRef.current;
    const first = menuEl?.querySelector<HTMLElement>(ENABLED_MENUITEM_SELECTOR);
    first?.focus();
    focusIdx.current = 0;
    return () => {
      const prev = triggerRef.current;
      const active = document.activeElement;
      if (prev && prev.isConnected && (active === document.body || active === null || menuEl?.contains(active))) {
        prev.focus();
      }
    };
  }, []);

  return (
    <div ref={menuRef} role="menu" aria-orientation="vertical"
      className="fixed z-50 min-w-[200px] max-w-[280px] rounded-lg border border-border bg-bg-secondary shadow-2xl overflow-hidden"
      style={{ left: 0, top: 0, backdropFilter: 'blur(8px)' }}>
      {items.map((item) => {
        if (item.separator) {
          return <div key={item.id} className="h-px bg-border mx-2 my-1" />;
        }
        const textColor = item.danger ? 'text-red-400' : (item.color ? '' : 'text-text-secondary');
        return (
          <button key={item.id} role="menuitem" tabIndex={0}
            disabled={item.disabled}
            onClick={() => { if (item.disabled) return; item.onClick(); onCloseRef.current(); }}
            onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); if (item.disabled) return; item.onClick(); onCloseRef.current(); } }}
            className={`w-full flex items-center gap-3 px-3 py-2 text-left text-xs transition-colors outline-none
              ${item.disabled ? 'opacity-40 cursor-not-allowed' : 'cursor-pointer hover:bg-bg-tertiary focus:bg-bg-tertiary'}
              ${textColor}`}
            style={item.color && !item.danger ? { color: item.color } : undefined}>
            <span className="flex-shrink-0 w-5 h-5 flex items-center justify-center">{item.icon}</span>
            <span className="truncate">{item.label}</span>
          </button>
        );
      })}
    </div>
  );
}
