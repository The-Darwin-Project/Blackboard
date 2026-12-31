// BlackBoard/ui/src/hooks/useDismissOnOutsideOrEscape.ts
// @ai-rules:
// 1. [Constraint]: Shared dismiss hook for popovers/menus using the LIFO overlay Escape stack.
// 2. [Pattern]: Closes on outside mousedown or top-of-stack Escape; keeps latest onClose in a ref.
import { useEffect, useLayoutEffect, useRef, type RefObject } from 'react';
import { pushOverlayEscape } from '../components/ui/overlayStack';

export function useDismissOnOutsideOrEscape(
  open: boolean,
  containerRef: RefObject<HTMLElement | null>,
  onClose: () => void,
): void {
  const onCloseRef = useRef(onClose);
  useLayoutEffect(() => {
    onCloseRef.current = onClose;
  });

  useEffect(() => {
    if (!open) return;
    const onMouseDown = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        onCloseRef.current();
      }
    };
    const popEscape = pushOverlayEscape(() => onCloseRef.current());
    document.addEventListener('mousedown', onMouseDown);
    return () => {
      document.removeEventListener('mousedown', onMouseDown);
      popEscape();
    };
  }, [open, containerRef]);
}
