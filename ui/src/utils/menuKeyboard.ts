// BlackBoard/ui/src/utils/menuKeyboard.ts
// @ai-rules:
// 1. [Constraint]: <= 45L; roving focus helper for role="menu" popovers and pillar dropdowns.
import type { KeyboardEvent } from 'react';

const ENABLED_MENUITEM = '[role="menuitem"]:not(:disabled)';

export function handleMenuKeyDown(e: KeyboardEvent<HTMLElement>): void {
  const items = Array.from(e.currentTarget.querySelectorAll<HTMLElement>(ENABLED_MENUITEM));
  if (items.length === 0) return;
  const activeIdx = items.indexOf(document.activeElement as HTMLElement);
  let nextIdx: number | null = null;
  if (e.key === 'ArrowDown') nextIdx = activeIdx >= 0 ? (activeIdx + 1) % items.length : 0;
  else if (e.key === 'ArrowUp') nextIdx = activeIdx >= 0 ? (activeIdx - 1 + items.length) % items.length : items.length - 1;
  else if (e.key === 'Home') nextIdx = 0;
  else if (e.key === 'End') nextIdx = items.length - 1;
  if (nextIdx === null) return;
  e.preventDefault();
  items[nextIdx]?.focus();
}
