// BlackBoard/ui/src/components/cortex/lensAnimator.ts
/**
 * @ai-rules
 * - Stateful closure managing active animateNodes cancellation; never mutates caller targets
 */
import { animateNodes } from 'sigma/utils';
import type { AnimateOptions } from 'sigma/utils';
import type Graph from 'graphology-types';
import type { PlainObject } from 'sigma/types';

export const DEFAULT_LENS_DURATION_MS = 400;

export function createLensAnimator() {
  let cancelCallback: (() => void) | undefined;

  return {
    animate(graph: Graph, targets: PlainObject<PlainObject<number>>, opts?: Partial<AnimateOptions>, onComplete?: () => void) {
      if (cancelCallback) {
        cancelCallback();
        cancelCallback = undefined;
      }

      const done = () => {
        cancelCallback = undefined;
        onComplete?.();
      };

      let resolvedTargets = targets;
      if (typeof (graph as { hasNode?: (k: string) => boolean }).hasNode === 'function') {
        const hasNode = (graph as { hasNode: (k: string) => boolean }).hasNode.bind(graph);
        const filtered: PlainObject<PlainObject<number>> = {};
        for (const k in targets) {
          if (Object.prototype.hasOwnProperty.call(targets, k) && hasNode(k)) {
            filtered[k] = targets[k];
          }
        }
        resolvedTargets = filtered;
      }

      let isEmpty = true;
      for (const k in resolvedTargets) {
        void k; // avoid TS6133
        isEmpty = false;
        break;
      }
      if (isEmpty) {
        done();
        return;
      }

      const duration = typeof opts?.duration === 'number' && Number.isFinite(opts.duration)
        ? Math.max(1, opts.duration)
        : DEFAULT_LENS_DURATION_MS;

      cancelCallback = animateNodes(
        graph,
        resolvedTargets,
        {
          duration,
          easing: opts?.easing ?? 'quadraticInOut'
        },
        done
      );
    },
    cancel() {
      if (cancelCallback) {
        cancelCallback();
        cancelCallback = undefined;
      }
    }
  };
}
