// BlackBoard/ui/src/utils/overlayStack.ts
// @ai-rules:
// 1. [Constraint]: <= 100L; module-level LIFO Escape stack shared by modals, viewers, menus, popovers, and inline editors.
// 2. [Pattern]: Higher depth entries sit above lower depth; Escape walks top-down so yielding overlays never deadlock lower ones.
// 3. [Pattern]: Lives under utils/ so hooks never import from components/ui/.
import { createContext } from 'react';

export const OverlayDepthContext = createContext(0);

export type OverlayPop = (() => void) & { token: symbol };
type OverlayEntry = { token: symbol; depth: number; onEscape: () => void; shouldHandle?: (e: KeyboardEvent) => boolean };
const stack: OverlayEntry[] = [];
let attached = false;

function handleKeyDown(e: KeyboardEvent) {
  if (e.key !== 'Escape' || stack.length === 0) return;
  if (e.isComposing || (e.target as HTMLElement | null)?.tagName === 'SELECT') return;
  for (let i = stack.length - 1; i >= 0; i -= 1) {
    const entry = stack[i];
    if (entry.shouldHandle && !entry.shouldHandle(e)) continue;
    e.preventDefault();
    e.stopImmediatePropagation();
    entry.onEscape();
    return;
  }
}

export function hasActiveOverlayFor(e?: KeyboardEvent): boolean {
  return stack.some((entry) => !e || !entry.shouldHandle || entry.shouldHandle(e));
}

export function isTopOverlay(token: symbol): boolean {
  return stack.length > 0 && stack[stack.length - 1].token === token;
}

export function pushOverlayEscape(
  onEscape: () => void,
  depth = 0,
  shouldHandle?: (e: KeyboardEvent) => boolean,
): OverlayPop {
  const token = Symbol('overlay');
  const entry: OverlayEntry = { token, depth, onEscape, shouldHandle };
  let insertAt = stack.length;
  while (insertAt > 0 && stack[insertAt - 1].depth > depth) insertAt -= 1;
  stack.splice(insertAt, 0, entry);
  if (!attached && typeof window !== 'undefined') {
    window.addEventListener('keydown', handleKeyDown, true);
    attached = true;
  }
  const pop = (() => {
    const idx = stack.findIndex((item) => item.token === token);
    if (idx !== -1) stack.splice(idx, 1);
    if (stack.length === 0 && attached && typeof window !== 'undefined') {
      window.removeEventListener('keydown', handleKeyDown, true);
      attached = false;
    }
  }) as OverlayPop;
  pop.token = token;
  return pop;
}

const FOCUSABLE = 'a[href],button:not(:disabled),input:not(:disabled),select:not(:disabled),textarea:not(:disabled),[tabindex]:not([tabindex="-1"])';

export function getFocusableElements(panel: HTMLElement): HTMLElement[] {
  const hasLayout = panel.getClientRects().length > 0;
  return Array.from(panel.querySelectorAll<HTMLElement>(FOCUSABLE))
    .filter((el) => (
      !el.hasAttribute('hidden') && !el.closest('[hidden],[inert]') &&
      el.getAttribute('aria-hidden') !== 'true' &&
      getComputedStyle(el).display !== 'none' && getComputedStyle(el).visibility !== 'hidden' &&
      (!hasLayout || el.getClientRects().length > 0)
    ))
    .sort((a, b) => (a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1));
}

export function trapOverlayTab(e: KeyboardEvent, panel: HTMLElement | null, token: symbol): void {
  if (e.key !== 'Tab' || !panel || !isTopOverlay(token)) return;
  const nodes = getFocusableElements(panel);
  if (nodes.length === 0) { e.preventDefault(); panel.focus(); return; }
  const [first, last, active] = [nodes[0], nodes[nodes.length - 1], document.activeElement];
  if (e.shiftKey && (active === first || !panel.contains(active))) { e.preventDefault(); last.focus(); }
  else if (!e.shiftKey && (active === last || !panel.contains(active))) { e.preventDefault(); first.focus(); }
}
