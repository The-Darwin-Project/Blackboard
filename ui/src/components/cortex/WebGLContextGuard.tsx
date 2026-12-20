// BlackBoard/ui/src/components/cortex/WebGLContextGuard.tsx
// @ai-rules:
// 1. [Constraint]: React components only (ESLint react-refresh); probeWebGLAvailability lives in graphSync.ts.
// 2. [Pattern]: Binds webglcontextlost on all 3 Sigma WebGL canvases (edges/nodes/hoverNodes), calls e.preventDefault(),
//    deduplicates a 3-canvas burst to 1 onContextLost() per mount via firedRef, and detaches listeners on unmount.
import { Component, useEffect, useRef, type ReactNode } from 'react';
import { useSigma } from '@react-sigma/core';

export interface WebGLFallbackCardProps {
  onRetry?: () => void;
}

export function WebGLFallbackCard({ onRetry }: WebGLFallbackCardProps) {
  return (
    <div
      className="flex flex-col items-center justify-center gap-3 w-full h-full bg-[#080d17] text-slate-300 p-6 text-center"
      style={{ backgroundColor: '#080d17' }}
    >
      <p className="text-[12px] max-w-md text-slate-300">
        WebGL unavailable — enable hardware acceleration or close unused WebGL tabs.
      </p>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-600 text-[11px] text-slate-100 cursor-pointer"
        >
          Retry
        </button>
      )}
    </div>
  );
}

export interface WebGLContextGuardProps {
  onContextLost: () => void;
  cooldownMs?: number;
}

export function WebGLContextGuard({ onContextLost, cooldownMs = 0 }: WebGLContextGuardProps) {
  const sigma = useSigma();
  const onLostRef = useRef(onContextLost);

  useEffect(() => { onLostRef.current = onContextLost; }, [onContextLost]);

  useEffect(() => {
    const canvases = sigma.getCanvases();
    const targets = [canvases.edges, canvases.nodes, canvases.hoverNodes].filter(
      (c): c is HTMLCanvasElement => Boolean(c),
    );
    let fired = false;
    let timer: number | undefined;
    const handleLost = (e: Event) => {
      e.preventDefault();
      if (fired) return;
      fired = true;
      if (cooldownMs > 0) timer = window.setTimeout(() => onLostRef.current(), cooldownMs);
      else onLostRef.current();
    };
    for (const c of targets) c.addEventListener('webglcontextlost', handleLost);
    return () => {
      if (timer !== undefined) window.clearTimeout(timer);
      for (const c of targets) c.removeEventListener('webglcontextlost', handleLost);
    };
  }, [sigma, cooldownMs]);

  return null;
}

export interface WebGLErrorBoundaryProps {
  children: ReactNode;
  onRetry?: () => void;
}

export class WebGLErrorBoundary extends Component<WebGLErrorBoundaryProps, { hasError: boolean }> {
  state = { hasError: false };

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  private handleRetry = () => {
    this.setState({ hasError: false });
    this.props.onRetry?.();
  };

  render() {
    return this.state.hasError ? <WebGLFallbackCard onRetry={this.handleRetry} /> : this.props.children;
  }
}
