// BlackBoard/ui/src/components/ui/Modal.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; portal dialog using shared LIFO overlayStack, focus trap, and backdrop drag-safe close.
// 2. [Pattern]: OverlayDepthContext orders nested modals and z-index above FloatingWindow/MarkdownViewer.
import { useContext, useEffect, useId, useLayoutEffect, useRef, type ReactNode, type RefObject } from 'react';
import { createPortal } from 'react-dom';
import { X } from 'lucide-react';
import { OverlayDepthContext, getFocusableElements, isTopOverlay, pushOverlayEscape } from '../../utils/overlayStack';

type ModalLabel = { title: string; ariaLabel?: string } | { title?: string; ariaLabel: string };
export type ModalProps = ModalLabel & {
  open: boolean;
  onClose: () => void;
  closeDisabled?: boolean;
  maxWidthClass?: string;
  showCloseButton?: boolean;
  initialFocusRef?: RefObject<HTMLElement | null>;
  className?: string;
  testId?: string;
  children: ReactNode;
};

export default function Modal({
  open, onClose, title, ariaLabel, closeDisabled = false, maxWidthClass = 'max-w-md',
  showCloseButton = true, initialFocusRef, className = '', testId, children,
}: ModalProps) {
  const depth = useContext(OverlayDepthContext);
  const titleId = useId();
  const panelRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLElement | null>(null);
  const mouseDownOnBackdropRef = useRef(false);
  const onCloseRef = useRef(onClose), closeDisabledRef = useRef(closeDisabled), initialFocusRefHolder = useRef(initialFocusRef);

  useLayoutEffect(() => { onCloseRef.current = onClose; closeDisabledRef.current = closeDisabled; initialFocusRefHolder.current = initialFocusRef; });
  useEffect(() => {
    if (!open) return;
    const panel = panelRef.current;
    const activeBefore = document.activeElement;
    if (activeBefore instanceof HTMLElement && !panel?.contains(activeBefore)) triggerRef.current = activeBefore;
    else if (!panel?.contains(activeBefore)) triggerRef.current = null;
    const popEscape = pushOverlayEscape(() => { if (!closeDisabledRef.current) onCloseRef.current(); }, depth + 0.5);
    if (panel && isTopOverlay(popEscape.token)) (initialFocusRefHolder.current?.current ?? getFocusableElements(panel)[0] ?? panel).focus();
    const onTab = (e: KeyboardEvent) => {
      if (e.key !== 'Tab' || !panelRef.current || !isTopOverlay(popEscape.token)) return;
      const nodes = getFocusableElements(panelRef.current);
      if (nodes.length === 0) { e.preventDefault(); panelRef.current.focus(); return; }
      const [first, last, active] = [nodes[0], nodes[nodes.length - 1], document.activeElement];
      if (e.shiftKey && (active === first || !panelRef.current.contains(active))) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && (active === last || !panelRef.current.contains(active))) { e.preventDefault(); first.focus(); }
    };
    window.addEventListener('keydown', onTab, true);
    return () => {
      popEscape();
      window.removeEventListener('keydown', onTab, true);
      const prev = triggerRef.current, active = document.activeElement;
      if (prev?.isConnected && !(prev as HTMLButtonElement).disabled && (!active || active === document.body || panel?.contains(active))) prev.focus();
    };
  }, [open, depth]);

  if (!open) return null;

  return createPortal(
    <OverlayDepthContext.Provider value={depth + 1}>
      <div
        className="fixed inset-0 flex items-center justify-center bg-black/60 p-4"
        style={{ zIndex: 1100 + depth * 20 }}
        onMouseDown={(e) => { mouseDownOnBackdropRef.current = e.target === e.currentTarget; }}
        onClick={(e) => {
          if (mouseDownOnBackdropRef.current && e.target === e.currentTarget && !closeDisabledRef.current) onCloseRef.current();
          mouseDownOnBackdropRef.current = false;
        }}
      >
        <div
          ref={panelRef} role="dialog" aria-modal="true" tabIndex={-1} data-testid={testId}
          aria-labelledby={title ? titleId : undefined} aria-label={!title ? ariaLabel : undefined}
          className={`w-full ${maxWidthClass} max-h-[90vh] overflow-y-auto rounded-lg border border-border bg-bg-secondary p-5 text-text-primary shadow-xl outline-none ${className}`}
        >
          {(title || showCloseButton) && (
            <div className="flex items-center justify-between gap-2 mb-3">
              {title ? <h2 id={titleId} className="text-sm font-semibold text-text-primary">{title}</h2> : <span />}
              {showCloseButton && (
                <button
                  type="button" aria-label="Close dialog" disabled={closeDisabled} onClick={() => onCloseRef.current()}
                  className="rounded p-1 text-text-muted hover:text-text-primary hover:bg-bg-tertiary disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
                >
                  <X size={16} />
                </button>
              )}
            </div>
          )}
          {children}
        </div>
      </div>
    </OverlayDepthContext.Provider>,
    document.body,
  );
}
