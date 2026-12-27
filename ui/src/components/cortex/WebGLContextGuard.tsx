// BlackBoard/ui/src/components/cortex/WebGLContextGuard.tsx
// @ai-rules:
// 1. [Constraint]: React components only (ESLint react-refresh); probeWebGLAvailability lives in graphSync.ts.
// 2. [Pattern]: Binds webglcontextlost on edges/nodes/hoverNodes, prevents default, deduplicates bursts to 1
//    callback per mount, and prunes lost contexts on sigma 'kill' so killLayer skips already-lost GL contexts.
import { Component, useEffect, useRef, type ReactNode } from 'react';
import { useSigma } from '@react-sigma/core';

export interface WebGLFallbackCardProps {
  onRetry?: () => void;
  recovering?: boolean;
  retryFailCount?: number;
}

export function WebGLFallbackCard({ onRetry, recovering = false, retryFailCount }: WebGLFallbackCardProps) {
  const failCount = retryFailCount ?? 0;
  return (
    <div className="flex flex-col items-center justify-center gap-3 w-full h-full bg-[#080d17] text-slate-300 p-6 text-center" style={{ backgroundColor: '#080d17' }}>
      <p className="text-[12px] max-w-md text-slate-300">
        {recovering ? 'Restoring WebGL canvas…' : 'WebGL unavailable — enable hardware acceleration or close unused WebGL tabs.'}
      </p>
      {!recovering && (
        <p className="text-[11px] max-w-md text-slate-400">
          Open <code className="px-1 py-0.5 rounded bg-slate-800/80 text-slate-200 font-mono">chrome://gpu</code> to check if hardware acceleration is disabled, or <code className="px-1 py-0.5 rounded bg-slate-800/80 text-slate-200 font-mono">chrome://restart</code> if the GPU process crash limit was reached.
        </p>
      )}
      {!recovering && failCount > 0 && (
        <p role="status" aria-live="polite" className="text-[11px] max-w-md text-amber-300/90">
          WebGL is still unavailable (checked {failCount} {failCount === 1 ? 'time' : 'times'}). Open <code className="px-1 py-0.5 rounded bg-slate-800/80 text-amber-200 font-mono">chrome://restart</code> if Chrome hit its GPU process crash limit.
        </p>
      )}
      {onRetry && (
        <button type="button" onClick={onRetry} className="px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-600 text-[11px] text-slate-100 cursor-pointer">
          Retry
        </button>
      )}
    </div>
  );
}

export interface WebGLContextGuardProps { onContextLost: () => void; onContextLostStart?: () => void; cooldownMs?: number }

export function WebGLContextGuard({ onContextLost, onContextLostStart, cooldownMs = 0 }: WebGLContextGuardProps) {
  const sigma = useSigma();
  const onLostRef = useRef(onContextLost);
  const onLostStartRef = useRef(onContextLostStart);
  const cooldownRef = useRef(cooldownMs);

  useEffect(() => { onLostRef.current = onContextLost; }, [onContextLost]);
  useEffect(() => { onLostStartRef.current = onContextLostStart; }, [onContextLostStart]);
  useEffect(() => { cooldownRef.current = cooldownMs; }, [cooldownMs]);

  useEffect(() => {
    const canvases = sigma.getCanvases();
    const layers: Array<['edges' | 'nodes' | 'hoverNodes', HTMLCanvasElement | undefined]> = [
      ['edges', canvases.edges],
      ['nodes', canvases.nodes],
      ['hoverNodes', canvases.hoverNodes],
    ];
    const lostLayers = new Set<string>();
    const bindings: Array<[HTMLCanvasElement, (e: Event) => void]> = [];
    let fired = false;
    let timer: number | undefined;

    for (const [layerId, canvas] of layers) {
      if (!canvas) continue;
      const handleLost = (e: Event) => {
        e.preventDefault();
        lostLayers.add(layerId);
        if (fired) return;
        fired = true;
        onLostStartRef.current?.();
        const delay = cooldownRef.current;
        if (delay > 0) timer = window.setTimeout(() => onLostRef.current(), delay);
        else onLostRef.current();
      };
      canvas.addEventListener('webglcontextlost', handleLost);
      bindings.push([canvas, handleLost]);
    }

    const handleSigmaKill = () => {
      const contexts = (sigma as unknown as { webGLContexts?: Record<string, WebGLRenderingContext | null | undefined> }).webGLContexts;
      if (!contexts) return;
      for (const [layerId] of layers) {
        if (!(layerId in contexts)) continue;
        const gl = contexts[layerId];
        if (!gl || lostLayers.has(layerId) || (typeof gl.isContextLost === 'function' && gl.isContextLost())) delete contexts[layerId];
      }
    };

    sigma.on?.('kill', handleSigmaKill);
    return () => {
      if (timer !== undefined) window.clearTimeout(timer);
      sigma.off?.('kill', handleSigmaKill);
      for (const [canvas, handler] of bindings) canvas.removeEventListener('webglcontextlost', handler);
    };
  }, [sigma]);

  return null;
}

export interface WebGLErrorBoundaryProps { children: ReactNode; resetKey?: unknown; recovering?: boolean; onCrash?: () => void; onRetry?: () => void }

export class WebGLErrorBoundary extends Component<WebGLErrorBoundaryProps, { hasError: boolean }> {
  state = { hasError: false };
  static getDerivedStateFromError() { return { hasError: true }; }
  componentDidCatch() { this.props.onCrash?.(); }
  componentDidUpdate(prevProps: WebGLErrorBoundaryProps) {
    if (this.state.hasError && prevProps.resetKey !== this.props.resetKey) this.setState({ hasError: false });
  }
  private handleRetry = () => { this.setState({ hasError: false }); this.props.onRetry?.(); };
  render() { return this.state.hasError ? <WebGLFallbackCard recovering={this.props.recovering} onRetry={this.handleRetry} /> : this.props.children; }
}
