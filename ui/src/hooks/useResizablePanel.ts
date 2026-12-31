// BlackBoard/ui/src/hooks/useResizablePanel.ts
// @ai-rules:
// 1. [Constraint]: <= 100L; generic resize hook used by EventSidebar, EventChatPanel, ActivityPanel, ChatInput, CortexInspectorRail, Workspace*.
// 2. [Constraint]: panelRef generic — consumers pass element type (HTMLDivElement, HTMLFormElement).
// 3. [Pattern]: maxViewportRatio clamps effectiveMax on mount and resize (including below min so width never overflows viewport).
import { useState, useEffect, useCallback, useRef, type RefObject } from 'react';

export interface UseResizablePanelOptions {
  direction: 'horizontal' | 'vertical';
  anchor?: 'left' | 'right';
  min: number;
  max: number;
  defaultSize: number;
  storageKey?: string;
  enabled?: boolean;
  maxViewportRatio?: number;
}

export interface UseResizablePanelReturn<T extends HTMLElement> {
  size: number;
  isResizing: boolean;
  startResize: (e: React.MouseEvent) => void;
  panelRef: RefObject<T | null>;
}

function getEffectiveMax(max: number, ratio: number | undefined, viewportWidth: number): number {
  return ratio === undefined || !Number.isFinite(viewportWidth) ? max : Math.min(max, Math.max(0, Math.floor(viewportWidth * ratio)));
}
function clampSize(value: number, min: number, effectiveMax: number): number {
  return effectiveMax < min ? effectiveMax : Math.min(effectiveMax, Math.max(min, value));
}
function readInitialSize(storageKey: string | undefined, defaultSize: number, min: number, effectiveMax: number): number {
  const fallback = clampSize(defaultSize, min, effectiveMax);
  if (!storageKey) return fallback;
  try {
    const raw = localStorage.getItem(storageKey);
    const parsed = raw ? Number.parseInt(raw, 10) : Number.NaN;
    return Number.isFinite(parsed) ? clampSize(parsed, min, effectiveMax) : fallback;
  } catch { return fallback; }
}

export function useResizablePanel<T extends HTMLElement = HTMLDivElement>(options: UseResizablePanelOptions): UseResizablePanelReturn<T> {
  const { direction, anchor = 'left', min, max, defaultSize, storageKey, enabled = true, maxViewportRatio } = options;
  const [viewportWidth, setViewportWidth] = useState(() => (typeof window !== 'undefined' ? window.innerWidth : Number.POSITIVE_INFINITY));
  const effectiveMax = getEffectiveMax(max, maxViewportRatio, viewportWidth);

  const [size, setSize] = useState(() => readInitialSize(storageKey, defaultSize, min, effectiveMax));
  const [isResizing, setIsResizing] = useState(false);
  const panelRef = useRef<T>(null);

  if (!enabled && isResizing) setIsResizing(false);

  useEffect(() => {
    if (maxViewportRatio === undefined || typeof window === 'undefined') return;
    const onResize = () => setViewportWidth(window.innerWidth);
    window.addEventListener('resize', onResize);
    return () => window.removeEventListener('resize', onResize);
  }, [maxViewportRatio]);

  useEffect(() => {
    if (!storageKey || !enabled) return;
    try { localStorage.setItem(storageKey, String(size)); } catch { /* ignore */ }
  }, [size, storageKey, enabled]);

  const startResize = useCallback((e: React.MouseEvent) => {
    if (!enabled) return;
    e.preventDefault();
    setIsResizing(true);
  }, [enabled]);

  useEffect(() => {
    if (!isResizing || !enabled) return;
    const cursor = direction === 'horizontal' ? 'col-resize' : 'row-resize';
    const onMove = (e: MouseEvent) => {
      if (!panelRef.current) return;
      const rect = panelRef.current.getBoundingClientRect();
      const raw = direction === 'horizontal'
        ? (anchor === 'right' ? rect.right - e.clientX : e.clientX - rect.left)
        : rect.bottom - e.clientY;
      setSize(clampSize(raw, min, effectiveMax));
    };
    const onUp = () => setIsResizing(false);
    document.addEventListener('mousemove', onMove);
    document.addEventListener('mouseup', onUp);
    window.addEventListener('blur', onUp);
    document.body.style.cursor = cursor;
    document.body.style.userSelect = 'none';
    return () => {
      document.removeEventListener('mousemove', onMove);
      document.removeEventListener('mouseup', onUp);
      window.removeEventListener('blur', onUp);
      document.body.style.cursor = '';
      document.body.style.userSelect = '';
    };
  }, [isResizing, enabled, direction, anchor, min, effectiveMax]);

  return { size: clampSize(size, min, effectiveMax), isResizing, startResize, panelRef };
}
