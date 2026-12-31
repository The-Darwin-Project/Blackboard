// BlackBoard/ui/src/components/MarkdownViewer.tsx
// @ai-rules:
// 1. [Pattern]: Floating resizable modal viewer with drag, resize, maximize, viewport clamping, and capture-phase Escape containment.
// 2. [Pattern]: Uses SafeMarkdownPreview with custom MermaidBlock for fenced mermaid blocks.
// 3. [Constraint]: Shared by ConversationFeed (report viewer) and TurnBubble (AttachmentIcon).
import { useContext, useState, useRef, useEffect, useLayoutEffect } from 'react';
import { Maximize2, Minimize2, X } from 'lucide-react';
import { getCodeString } from 'rehype-rewrite';
import SafeMarkdownPreview from './ui/SafeMarkdownPreview';
import { OverlayDepthContext, getFocusableElements, isTopOverlay, pushOverlayEscape } from '../utils/overlayStack';
import MermaidBlock from './MermaidBlock';

const MIN_WIDTH = 300;
const MIN_HEIGHT = 200;
const DEFAULT_SIZE = { width: 600, height: 450 };
const DEFAULT_POS = { x: 100, y: 60 };

function initialGeometry() {
  const width = Math.min(DEFAULT_SIZE.width, Math.max(MIN_WIDTH, window.innerWidth));
  const height = Math.min(DEFAULT_SIZE.height, Math.max(MIN_HEIGHT, window.innerHeight));
  const x = Math.min(DEFAULT_POS.x, Math.max(0, window.innerWidth - width));
  const y = Math.min(DEFAULT_POS.y, Math.max(0, window.innerHeight - height));
  return { size: { width, height }, pos: { x, y } };
}

export default function MarkdownViewer({
  filename, content, onClose,
}: {
  filename: string; content: string; onClose: () => void;
}) {
  const depth = useContext(OverlayDepthContext);
  const [maximized, setMaximized] = useState(false);
  const [initial] = useState(initialGeometry);
  const [size, setSize] = useState(initial.size);
  const [pos, setPos] = useState(initial.pos);
  const dialogRef = useRef<HTMLDivElement>(null);
  const closeBtnRef = useRef<HTMLButtonElement>(null);
  const dragRef = useRef<{ startX: number; startY: number; origX: number; origY: number } | null>(null);
  const resizeRef = useRef<{ startX: number; startY: number; origW: number; origH: number } | null>(null);
  const cleanupDragRef = useRef<(() => void) | null>(null);
  const cleanupResizeRef = useRef<(() => void) | null>(null);
  const posRef = useRef(pos);
  const sizeRef = useRef(size);
  const onCloseRef = useRef(onClose);

  useLayoutEffect(() => {
    posRef.current = pos;
    sizeRef.current = size;
    onCloseRef.current = onClose;
  }, [pos, size, onClose]);

  useEffect(() => {
    const previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const dialogEl = dialogRef.current;
    closeBtnRef.current?.focus();
    return () => {
      cleanupDragRef.current?.();
      cleanupDragRef.current = null;
      cleanupResizeRef.current?.();
      cleanupResizeRef.current = null;
      const active = document.activeElement;
      const canRestore = previousFocus?.isConnected && !(previousFocus as HTMLButtonElement).disabled;
      if (canRestore && (!active || active === document.body || dialogEl?.contains(active))) {
        previousFocus.focus();
      }
    };
  }, []);

  useEffect(() => {
    const popEscape = pushOverlayEscape(() => onCloseRef.current(), depth + 0.5);
    const onTab = (e: KeyboardEvent) => {
      if (e.key !== 'Tab' || !dialogRef.current || !isTopOverlay(popEscape.token)) return;
      const nodes = getFocusableElements(dialogRef.current);
      if (nodes.length === 0) {
        e.preventDefault();
        dialogRef.current.focus();
        return;
      }
      const [first, last, active] = [nodes[0], nodes[nodes.length - 1], document.activeElement];
      if (e.shiftKey && (active === first || !dialogRef.current.contains(active))) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && (active === last || !dialogRef.current.contains(active))) {
        e.preventDefault();
        first.focus();
      }
    };
    window.addEventListener('keydown', onTab, true);
    return () => {
      popEscape();
      window.removeEventListener('keydown', onTab, true);
    };
  }, [depth]);

  useEffect(() => {
    const onViewportResize = () => {
      const nextW = Math.min(sizeRef.current.width, Math.max(MIN_WIDTH, window.innerWidth));
      const nextH = Math.min(sizeRef.current.height, Math.max(MIN_HEIGHT, window.innerHeight));
      const nextX = Math.min(Math.max(0, posRef.current.x), Math.max(0, window.innerWidth - nextW));
      const nextY = Math.min(Math.max(0, posRef.current.y), Math.max(0, window.innerHeight - nextH));
      setSize({ width: nextW, height: nextH });
      setPos({ x: nextX, y: nextY });
    };
    window.addEventListener('resize', onViewportResize);
    return () => window.removeEventListener('resize', onViewportResize);
  }, []);

  const onDragStart = (e: React.MouseEvent) => {
    if (maximized || e.button !== 0 || (e.target as HTMLElement | null)?.closest('button')) return;
    cleanupDragRef.current?.();
    dragRef.current = { startX: e.clientX, startY: e.clientY, origX: posRef.current.x, origY: posRef.current.y };
    const onMove = (ev: MouseEvent) => {
      if (!dragRef.current) return;
      const rawX = dragRef.current.origX + (ev.clientX - dragRef.current.startX);
      const rawY = dragRef.current.origY + (ev.clientY - dragRef.current.startY);
      const maxX = Math.max(0, window.innerWidth - sizeRef.current.width);
      const maxY = Math.max(0, window.innerHeight - sizeRef.current.height);
      setPos({
        x: Math.min(Math.max(0, rawX), maxX),
        y: Math.min(Math.max(0, rawY), maxY),
      });
    };
    const onUp = () => {
      dragRef.current = null;
      document.removeEventListener('mousemove', onMove);
      document.removeEventListener('mouseup', onUp);
      window.removeEventListener('blur', onUp);
      cleanupDragRef.current = null;
    };
    cleanupDragRef.current = onUp;
    document.addEventListener('mousemove', onMove);
    document.addEventListener('mouseup', onUp);
    window.addEventListener('blur', onUp);
  };

  const onResizeStart = (e: React.MouseEvent) => {
    if (e.button !== 0) return;
    e.stopPropagation();
    if (maximized) return;
    cleanupResizeRef.current?.();
    resizeRef.current = { startX: e.clientX, startY: e.clientY, origW: sizeRef.current.width, origH: sizeRef.current.height };
    const onMove = (ev: MouseEvent) => {
      if (!resizeRef.current) return;
      const rawW = resizeRef.current.origW + (ev.clientX - resizeRef.current.startX);
      const rawH = resizeRef.current.origH + (ev.clientY - resizeRef.current.startY);
      const maxW = Math.max(MIN_WIDTH, window.innerWidth - posRef.current.x);
      const maxH = Math.max(MIN_HEIGHT, window.innerHeight - posRef.current.y);
      setSize({
        width: Math.min(Math.max(MIN_WIDTH, rawW), maxW),
        height: Math.min(Math.max(MIN_HEIGHT, rawH), maxH),
      });
    };
    const onUp = () => {
      resizeRef.current = null;
      document.removeEventListener('mousemove', onMove);
      document.removeEventListener('mouseup', onUp);
      window.removeEventListener('blur', onUp);
      cleanupResizeRef.current = null;
    };
    cleanupResizeRef.current = onUp;
    document.addEventListener('mousemove', onMove);
    document.addEventListener('mouseup', onUp);
    window.addEventListener('blur', onUp);
  };

  const baseZ = 1100 + depth * 20;
  const windowStyle: React.CSSProperties = maximized
    ? { top: 0, left: 0, width: '100vw', height: '100vh', zIndex: baseZ + 1 }
    : { top: pos.y, left: pos.x, width: size.width, height: size.height, zIndex: baseZ + 1 };

  return (
    <OverlayDepthContext.Provider value={depth + 1}>
      <div className="fixed inset-0 bg-black/40" style={{ zIndex: baseZ }} onClick={onClose} aria-hidden="true" />
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-label={filename}
        style={windowStyle}
        className={`fixed bg-bg-primary border border-border flex flex-col shadow-2xl ${
          maximized ? 'rounded-none' : 'rounded-lg'
        }`}
      >
        <div
          onMouseDown={onDragStart}
          className={`px-3 py-2 bg-bg-secondary border-b border-border flex justify-between items-center flex-shrink-0 select-none ${
            maximized ? 'cursor-default rounded-none' : 'cursor-move rounded-t-lg'
          }`}
        >
          <span className="text-[13px] text-text-primary font-semibold truncate pr-2">{filename}</span>
          <div className="flex items-center gap-1.5 flex-shrink-0">
            <button
              type="button"
              onClick={() => setMaximized((prev) => !prev)}
              aria-label={maximized ? 'Restore' : 'Maximize'}
              title={maximized ? 'Restore' : 'Maximize'}
              className="w-6 h-6 rounded bg-bg-tertiary border border-border text-text-secondary hover:text-text-primary hover:border-accent/40 flex items-center justify-center cursor-pointer transition-colors"
            >
              {maximized ? <Minimize2 size={12} /> : <Maximize2 size={12} />}
            </button>
            <button
              ref={closeBtnRef}
              type="button"
              onClick={onClose}
              aria-label="Close viewer"
              title="Close"
              className="w-6 h-6 rounded bg-red-600 hover:bg-red-500 text-white flex items-center justify-center cursor-pointer transition-colors"
            >
              <X size={13} />
            </button>
          </div>
        </div>
        <div className="flex-1 overflow-auto">
          <SafeMarkdownPreview source={content} style={{ padding: 16, background: 'transparent', fontSize: 13, lineHeight: 1.6 }} wrapperElement={{ 'data-color-mode': 'dark' }} components={{
            code: ({ children, className, ...props }) => {
              const code = props.node?.children ? getCodeString(props.node.children) : (Array.isArray(children) ? String(children[0] ?? '') : String(children ?? ''));
              if (typeof code === 'string' && typeof className === 'string' && /^language-mermaid/.test(className.toLowerCase())) return <MermaidBlock code={code} />;
              return <code className={String(className ?? '')}>{children}</code>;
            },
          }} />
        </div>
        {!maximized && (
          <div
            onMouseDown={onResizeStart}
            aria-hidden="true"
            className="absolute bottom-0 right-0 w-4 h-4 cursor-nwse-resize opacity-60 text-text-muted flex items-end justify-end p-0.5"
          >
            <svg width="12" height="12" viewBox="0 0 16 16"><path d="M14 14L8 14L14 8Z" fill="currentColor" /></svg>
          </div>
        )}
      </div>
    </OverlayDepthContext.Provider>
  );
}
