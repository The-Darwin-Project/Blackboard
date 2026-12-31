// BlackBoard/ui/src/components/ui/overlayStack.ts
// @ai-rules:
// 1. [Constraint]: <= 100L; module-level LIFO Escape stack shared by modals, viewers, menus, and popovers.
// 2. [Pattern]: Higher depth entries always sit above lower depth entries (handles nested React bottom-up effects).
type OverlayEntry = { token: symbol; depth: number; onEscape: () => void; shouldHandle?: (e: KeyboardEvent) => boolean };
const stack: OverlayEntry[] = [];
let attached = false;

function handleKeyDown(e: KeyboardEvent) {
  if (e.key !== 'Escape' || stack.length === 0) return;
  if (e.isComposing || (e.target as HTMLElement | null)?.tagName === 'SELECT') return;
  const top = stack[stack.length - 1];
  if (top.shouldHandle && !top.shouldHandle(e)) return;
  e.preventDefault();
  e.stopImmediatePropagation();
  top.onEscape();
}

export function getTopOverlayDepth(): number {
  return stack.length > 0 ? stack[stack.length - 1].depth : -1;
}

export function pushOverlayEscape(
  onEscape: () => void,
  depth = 0,
  shouldHandle?: (e: KeyboardEvent) => boolean,
): () => void {
  const token = Symbol('overlay');
  const entry: OverlayEntry = { token, depth, onEscape, shouldHandle };
  let insertAt = stack.length;
  while (insertAt > 0 && stack[insertAt - 1].depth > depth) insertAt -= 1;
  stack.splice(insertAt, 0, entry);
  if (!attached && typeof window !== 'undefined') {
    window.addEventListener('keydown', handleKeyDown, true);
    attached = true;
  }
  return () => {
    const idx = stack.findIndex((item) => item.token === token);
    if (idx !== -1) stack.splice(idx, 1);
    if (stack.length === 0 && attached && typeof window !== 'undefined') {
      window.removeEventListener('keydown', handleKeyDown, true);
      attached = false;
    }
  };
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
