// BlackBoard/ui/src/hooks/useDismissOnOutsideOrEscape.ts
// @ai-rules:
// 1. [Constraint]: <= 100L; shared dismiss hook for popovers/menus using utils/overlayStack at current OverlayDepthContext.
// 2. [Pattern]: Closes on outside mousedown or Escape and restores trigger focus on Escape when focus was inside the popover.
import { useContext, useEffect, useLayoutEffect, useRef, type RefObject } from 'react';
import { OverlayDepthContext, pushOverlayEscape } from '../utils/overlayStack';

export function useDismissOnOutsideOrEscape(
  open: boolean,
  containerRef: RefObject<HTMLElement | null>,
  onClose: () => void,
): void {
  const depth = useContext(OverlayDepthContext);
  const onCloseRef = useRef(onClose);
  useLayoutEffect(() => {
    onCloseRef.current = onClose;
  });

  useEffect(() => {
    if (!open) return;
    const trigger = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const onMouseDown = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        onCloseRef.current();
      }
    };
    const popEscape = pushOverlayEscape(() => {
      const restore = Boolean(containerRef.current?.contains(document.activeElement) && trigger?.isConnected);
      onCloseRef.current();
      if (restore) trigger?.focus();
    }, depth);
    document.addEventListener('mousedown', onMouseDown);
    return () => {
      document.removeEventListener('mousedown', onMouseDown);
      popEscape();
    };
  }, [open, containerRef, depth]);
}
