// BlackBoard/ui/src/components/LazyMarkdownViewer.tsx
// @ai-rules:
// 1. [Constraint]: <= 100L; retryable lazy MarkdownViewer wrapper resetting cached lazy component on chunk rejection.
// 2. [Pattern]: Suspense fallback registers pushOverlayEscape(onClose, depth + 0.5) so a stalled chunk never traps users.
import { lazy, Suspense, useContext, useEffect, useLayoutEffect, useRef, useState, type ComponentType, type LazyExoticComponent } from 'react';
import { OverlayDepthContext, pushOverlayEscape } from '../utils/overlayStack';
import ErrorBoundary from './ErrorBoundary';

type ViewerComponent = ComponentType<{ filename: string; content: string; onClose: () => void }>;

let cachedLazy: LazyExoticComponent<ViewerComponent> | null = null;

function getLazyMarkdownViewer(): LazyExoticComponent<ViewerComponent> {
  if (!cachedLazy) {
    cachedLazy = lazy(() =>
      import('./MarkdownViewer').catch((err) => {
        cachedLazy = null;
        throw err;
      }),
    );
  }
  return cachedLazy;
}

function ViewerLoadingPill({ label, onClose }: { label: string; onClose: () => void }) {
  const depth = useContext(OverlayDepthContext);
  const onCloseRef = useRef(onClose);
  useLayoutEffect(() => { onCloseRef.current = onClose; });
  useEffect(() => pushOverlayEscape(() => onCloseRef.current(), depth + 0.5), [depth]);
  return (
    <div role="status" style={{ zIndex: 1100 + depth * 20 }} className="fixed top-12 right-4 z-[1100] flex items-center gap-2 rounded-lg border border-border bg-bg-secondary px-3 py-2 text-xs text-text-secondary shadow-lg">
      <span>{label}</span>
      <button type="button" onClick={onClose} className="rounded border border-border bg-bg-tertiary px-1.5 py-0.5 text-text-secondary hover:text-text-primary transition-colors cursor-pointer">Cancel</button>
    </div>
  );
}

function ViewerErrorAlert({ label, onRetry, onClose }: { label: string; onRetry: () => void; onClose: () => void }) {
  const depth = useContext(OverlayDepthContext);
  const onCloseRef = useRef(onClose);
  useLayoutEffect(() => { onCloseRef.current = onClose; });
  useEffect(() => pushOverlayEscape(() => onCloseRef.current(), depth + 0.5), [depth]);
  return (
    <div role="alert" style={{ zIndex: 1100 + depth * 20 }} className="fixed top-12 right-4 z-[1100] flex items-center gap-2 rounded-lg border border-rose-500/40 bg-rose-950/90 px-3 py-2 text-xs text-rose-200 shadow-lg">
      <span>{label}</span>
      <button type="button" onClick={onRetry} className="rounded border border-rose-400/40 px-1.5 py-0.5 hover:text-white transition-colors cursor-pointer">Retry</button>
      <button type="button" onClick={() => window.location.reload()} className="rounded border border-rose-400/40 px-1.5 py-0.5 hover:text-white transition-colors cursor-pointer">Reload page</button>
      <button type="button" onClick={onClose} className="rounded border border-border bg-bg-tertiary px-1.5 py-0.5 text-text-secondary hover:text-text-primary transition-colors cursor-pointer">Close</button>
    </div>
  );
}

export interface LazyMarkdownViewerProps {
  filename: string;
  content: string;
  onClose: () => void;
  resetKey?: unknown;
  errorLabel?: string;
  loadingLabel?: string;
}

export default function LazyMarkdownViewer({
  filename, content, onClose, resetKey,
  errorLabel = 'Failed to load viewer.',
  loadingLabel = 'Loading viewer…',
}: LazyMarkdownViewerProps) {
  const docKey = String(resetKey ?? filename);
  const [prevKey, setPrevKey] = useState(docKey);
  const [retryCount, setRetryCount] = useState(0);
  const [Viewer, setViewer] = useState<LazyExoticComponent<ViewerComponent>>(() => getLazyMarkdownViewer());
  if (docKey !== prevKey) {
    setPrevKey(docKey);
    setViewer(() => getLazyMarkdownViewer());
    setRetryCount((n) => n + 1);
  }
  const handleRetry = () => {
    setViewer(() => getLazyMarkdownViewer());
    setRetryCount((n) => n + 1);
  };
  return (
    <ErrorBoundary
      resetKey={`${docKey}:${retryCount}`}
      fallback={<ViewerErrorAlert label={errorLabel} onRetry={handleRetry} onClose={onClose} />}
    >
      <Suspense fallback={<ViewerLoadingPill label={loadingLabel} onClose={onClose} />}>
        <Viewer filename={filename} content={content} onClose={onClose} />
      </Suspense>
    </ErrorBoundary>
  );
}
