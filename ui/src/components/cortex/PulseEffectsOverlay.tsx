// BlackBoard/ui/src/components/cortex/PulseEffectsOverlay.tsx
// @ai-rules:
// 1. [Constraint]: Resolves resolveCanonicalPulseId(pulse.neuron_id, aliasToCanonicalMap) STRICTLY BEFORE
//    graph.hasNode() and materializeNeuron(), and updates lastPulse BEFORE evictLru().
// 2. [Pattern]: Preserves staggered 120ms cascade, trueBaseSize breathing, .neuron-spark, 10s+20s quadratic
//    activity edge fade, .skill-ripple (cap 10, idempotent cleanup), service glow, and full timer unmount cleanup.
import { useEffect, useRef, type FC, type RefObject } from 'react';
import { useSigma } from '@react-sigma/core';
import type { MultiGraph } from 'graphology';
import type { ActiveEvent } from '../../api/types';
import { NEURON_COLORS } from '../../constants/colors';
import { eventColor } from './cortex-constants';
import { evictLru, materializeNeuron } from './cortex-pulse-handler';
import { computeActiveEventRadius, getNeuronColor, resolveCanonicalPulseId, type CortexView } from './graphMerge';
import type { WorkingSetRefs } from './graphSync';
import type { PulseBatch } from './types';

function prefersReducedMotion(): boolean {
  return (
    typeof window !== 'undefined' &&
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches
  );
}

export interface PulseEffectsOverlayProps {
  liveBatches: PulseBatch[];
  activeEvents: ActiveEvent[];
  workingSetRef: RefObject<WorkingSetRefs>;
  aliasToCanonicalMap: ReadonlyMap<string, string>;
  includeEvents?: boolean;
  view?: CortexView;
}

export const PulseEffectsOverlay: FC<PulseEffectsOverlayProps> = ({
  liveBatches,
  activeEvents,
  workingSetRef,
  aliasToCanonicalMap,
  includeEvents = true,
  view = 'orbit',
}) => {
  const sigma = useSigma();
  const activityTimersRef = useRef<Map<string, number>>(new Map());
  const pendingTimeoutsRef = useRef<Set<number>>(new Set());
  const processedBatchesRef = useRef<Set<string>>(new Set());
  const activeRipplesRef = useRef(0);
  const eventServiceMapRef = useRef<Map<string, string>>(new Map());

  useEffect(() => {
    const map = new Map<string, string>();
    for (const evt of activeEvents) {
      if (evt.service) map.set(evt.id, `service:${evt.service}`);
    }
    eventServiceMapRef.current = map;
  }, [activeEvents]);

  useEffect(() => {
    const intervals = activityTimersRef.current;
    const timeouts = pendingTimeoutsRef.current;
    return () => {
      for (const t of intervals.values()) window.clearInterval(t);
      intervals.clear();
      for (const t of timeouts) window.clearTimeout(t);
      timeouts.clear();
      const box = sigma.getContainer();
      box?.querySelectorAll('.neuron-spark, .skill-ripple').forEach((node) => node.remove());
      activeRipplesRef.current = 0;
    };
  }, [sigma]);

  useEffect(() => {
    const graph = sigma.getGraph() as MultiGraph;
    if (!graph || graph.order === 0 || typeof graph.addEdgeWithKey !== 'function') return;
    const ws = workingSetRef.current;
    const schedule = (fn: () => void, ms: number) => {
      const id = window.setTimeout(() => { pendingTimeoutsRef.current.delete(id); fn(); }, ms);
      pendingTimeoutsRef.current.add(id);
    };
    const now = Date.now() / 1000;

    for (const batch of liveBatches) {
      const batchId = batch._stream_id || `${batch.event_id}:${batch.timestamp}`;
      if (processedBatchesRef.current.has(batchId)) continue;
      processedBatchesRef.current.add(batchId);
      if (processedBatchesRef.current.size > 500) {
        processedBatchesRef.current = new Set([...processedBatchesRef.current].slice(-200));
      }
      if (now - batch.timestamp > 30) continue;
      const evtId = batch.event_id;
      if (!evtId) continue;

      if (!graph.hasNode(evtId)) {
        if (!activeEvents.some((e) => e.id === evtId)) continue;
        let evtCount = 0;
        let maxKnowledgeR = 0;
        for (const n of graph.nodes()) {
          if (graph.getNodeAttribute(n, 'type') === 'square') evtCount += 1;
          if (view === 'nebulae') {
            const ring = graph.getNodeAttribute(n, 'ring');
            if (ring !== 'event' && ring !== 'executive' && ring !== 'skill') {
              const x = graph.getNodeAttribute(n, 'x');
              const y = graph.getNodeAttribute(n, 'y');
              if (typeof x === 'number' && typeof y === 'number' && Number.isFinite(x) && Number.isFinite(y)) {
                const r = Math.hypot(x, y);
                if (r > maxKnowledgeR) maxKnowledgeR = r;
              }
            }
          }
        }
        const eventR = computeActiveEventRadius(view, maxKnowledgeR);
        graph.addNode(evtId, {
          x: eventR * Math.cos(evtCount * 1.5), y: eventR * Math.sin(evtCount * 1.5),
          size: 5, trueBaseSize: 5, color: eventColor(evtId), label: evtId.slice(0, 12),
          type: 'square', neuronType: 'event', fixed: true, ring: 'event',
        });
      }

      batch.pulses.forEach((pulse, pulseIdx) => {
        const targetId = resolveCanonicalPulseId(pulse.neuron_id, aliasToCanonicalMap);
        const edgeId = `activity:${evtId}:${targetId}:${batch.timestamp}`;
        if (graph.hasEdge(edgeId)) return;

        let justMaterialized = false;
        if (!graph.hasNode(targetId)) {
          if (targetId !== pulse.neuron_id || (!includeEvents && pulse.neuron_type === 'memory')) return;
          justMaterialized = materializeNeuron(graph, { ...pulse, neuron_id: targetId }, ws.materializedNodes, ws.typeCounts);
          if (!justMaterialized) return;
        }
        ws.lastPulse.set(targetId, Date.now());
        if (justMaterialized) {
          const evicted = evictLru(graph, pulse.neuron_type, ws.typeCounts, ws.lastPulse, ws.materializedNodes);
          if (evicted === targetId) return;
        }

        let source = evtId;
        let size = 4;
        let color = eventColor(evtId);
        if (pulse.neuron_type === 'phase') size = 6;
        else if (pulse.neuron_type === 'lesson' || pulse.neuron_type === 'memory' || pulse.neuron_type === 'knowledge') {
          size = 2;
          const lastTool = batch.pulses.findLast((p) => p.neuron_type === 'tool');
          if (lastTool && graph.hasNode(lastTool.neuron_id)) source = lastTool.neuron_id;
        } else if (pulse.neuron_type === 'agent') {
          source = 'tool:select_agent';
          color = getNeuronColor({ type: 'agent', id: targetId });
          if (!graph.hasNode(source)) return;
        } else if (pulse.neuron_type === 'skill' || pulse.neuron_type === 'service' || pulse.neuron_type === 'event' || pulse.neuron_type === 'fix') {
          size = 2;
        } else if (pulse.neuron_type === 'thinking') {
          size = 3;
          color = '#f59e0b';
        }

        const createEdge = () => {
          if (!graph.hasNode(source) || !graph.hasNode(targetId) || graph.hasEdge(edgeId)) return;
          graph.addEdgeWithKey(edgeId, source, targetId, { color, size, structural: false, type: 'line' });

          const baseSize = (graph.getNodeAttribute(targetId, 'trueBaseSize') as number) || 4;
          graph.setNodeAttribute(targetId, 'size', baseSize * 1.6);
          schedule(() => {
            if (!graph.hasNode(targetId)) return;
            graph.setNodeAttribute(targetId, 'size', baseSize * 1.2);
            schedule(() => {
              if (!graph.hasNode(targetId)) return;
              graph.setNodeAttribute(targetId, 'size', (graph.getNodeAttribute(targetId, 'trueBaseSize') as number) || baseSize);
              if (prefersReducedMotion()) return;
              const box = sigma.getContainer();
              if (!box || !graph.hasNode(targetId)) return;
              const attrs = graph.getNodeAttributes(targetId);
              const vp = sigma.graphToViewport({ x: attrs.x as number, y: attrs.y as number });
              const a = Math.random() * Math.PI * 2;
              const d = 40 + Math.random() * 60;
              const spark = document.createElement('div');
              spark.className = 'neuron-spark';
              spark.style.left = `${vp.x - 3}px`;
              spark.style.top = `${vp.y - 3}px`;
              spark.style.color = attrs.color as string;
              spark.style.setProperty('--dx', `${Math.cos(a) * d}px`);
              spark.style.setProperty('--dy', `${Math.sin(a) * d}px`);
              box.appendChild(spark);
              let sparkTimer = 0;
              const removeSpark = () => {
                window.clearTimeout(sparkTimer);
                spark.removeEventListener('animationend', removeSpark);
                spark.remove();
              };
              spark.addEventListener('animationend', removeSpark);
              sparkTimer = window.setTimeout(() => {
                pendingTimeoutsRef.current.delete(sparkTimer);
                removeSpark();
              }, 1400);
              pendingTimeoutsRef.current.add(sparkTimer);
            }, 3000);
          }, 2000);

          const createdAt = Date.now();
          const timer = window.setInterval(() => {
            if (!graph.hasEdge(edgeId)) {
              window.clearInterval(timer);
              activityTimersRef.current.delete(edgeId);
              return;
            }
            const elapsed = (Date.now() - createdAt) / 1000;
            if (elapsed < 10) return;
            const lin = Math.max(0, 1 - (elapsed - 10) / 20);
            const op = lin * lin;
            if (op <= 0) {
              graph.dropEdge(edgeId);
              window.clearInterval(timer);
              activityTimersRef.current.delete(edgeId);
            } else {
              graph.setEdgeAttribute(edgeId, 'size', Math.max(0.5, size * op));
            }
          }, 1000);
          activityTimersRef.current.set(edgeId, timer);

          if (pulse.neuron_type === 'skill' && !prefersReducedMotion()) {
            const box = sigma.getContainer();
            if (box && activeRipplesRef.current < 10) {
              activeRipplesRef.current++;
              const attrs = graph.getNodeAttributes(targetId);
              const vp = sigma.graphToViewport({ x: attrs.x as number, y: attrs.y as number });
              const ripple = document.createElement('div');
              ripple.className = 'skill-ripple';
              ripple.style.left = `${vp.x - 6}px`;
              ripple.style.top = `${vp.y - 6}px`;
              ripple.style.color = attrs.color as string;
              box.appendChild(ripple);
              let cleaned = false;
              let rippleTimer = 0;
              const cleanup = () => {
                if (cleaned) return;
                cleaned = true;
                window.clearTimeout(rippleTimer);
                pendingTimeoutsRef.current.delete(rippleTimer);
                ripple.removeEventListener('animationend', cleanup);
                ripple.remove();
                activeRipplesRef.current--;
              };
              ripple.addEventListener('animationend', cleanup);
              rippleTimer = window.setTimeout(cleanup, 700);
              pendingTimeoutsRef.current.add(rippleTimer);
            }
          }
        };

        const delay = pulseIdx * 120;
        if (delay > 0) schedule(createEdge, delay);
        else createEdge();
      });

      const svcId = eventServiceMapRef.current.get(evtId);
      if (svcId && graph.hasNode(svcId)) {
        schedule(() => {
          if (!graph.hasNode(svcId)) return;
          const currentColor = graph.getNodeAttribute(svcId, 'color') as string;
          const restoreColor = currentColor && currentColor !== '#fbbf24' ? currentColor : NEURON_COLORS.service;
          const svcBase = (graph.getNodeAttribute(svcId, 'trueBaseSize') as number) || 5;
          graph.setNodeAttribute(svcId, 'color', '#fbbf24');
          graph.setNodeAttribute(svcId, 'size', svcBase * 1.5);
          schedule(() => {
            if (!graph.hasNode(svcId)) return;
            graph.setNodeAttribute(svcId, 'color', restoreColor);
            graph.setNodeAttribute(svcId, 'size', (graph.getNodeAttribute(svcId, 'trueBaseSize') as number) || svcBase);
          }, 2000);
        }, batch.pulses.length * 120);
      }
    }
  }, [liveBatches, sigma, activeEvents, workingSetRef, aliasToCanonicalMap, includeEvents, view]);

  return null;
};
