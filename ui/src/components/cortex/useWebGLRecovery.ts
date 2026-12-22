// BlackBoard/ui/src/components/cortex/useWebGLRecovery.ts
// @ai-rules:
// 1. [Pattern]: Bounded WebGL sleep/wake recovery controller with visibility-gated backoff and stable uptime reset.
// 2. [Constraint]: Never mutate refs or call nested setState inside functional setState updaters (React StrictMode).
import { useCallback, useEffect, useRef, useState } from 'react';
import { probeWebGLAvailability } from './graphSync';

export const MAX_REMOUNTS = 3;
export const RECOVERY_BACKOFF_MS = [250, 500, 1000, 2000, 3000, 5000] as const;
export const STABLE_RESET_MS = 10_000;

const isHidden = () => typeof document !== 'undefined' && document.visibilityState === 'hidden';

export function useWebGLRecovery() {
  const remountCountRef = useRef(0);
  const stableTimerRef = useRef<number | undefined>(undefined);
  const lossPendingRef = useRef(false);
  const [webglOk, setWebglOk] = useState<boolean>(() => probeWebGLAvailability());
  const [remountCount, setRemountCount] = useState(0);
  const [remountKey, setRemountKey] = useState(0);
  const [isRecovering, setIsRecovering] = useState(false);
  const [crashedInBoundary, setCrashedInBoundary] = useState(false);

  const clearStableTimer = useCallback(() => {
    if (stableTimerRef.current !== undefined) { window.clearTimeout(stableTimerRef.current); stableTimerRef.current = undefined; }
  }, []);
  const cancelStableReset = useCallback(() => { lossPendingRef.current = true; clearStableTimer(); }, [clearStableTimer]);

  const handleContextLost = useCallback(() => {
    lossPendingRef.current = false; clearStableTimer();
    const next = ++remountCountRef.current;
    setRemountCount(next);
    if (next > MAX_REMOUNTS) { setIsRecovering(false); setCrashedInBoundary(false); return; }
    if (!isHidden() && probeWebGLAvailability()) {
      setIsRecovering(false); setCrashedInBoundary(false); setWebglOk(true); setRemountKey((k) => k + 1);
    } else setIsRecovering(true);
  }, [clearStableTimer]);

  const handleBoundaryCrash = useCallback(() => {
    lossPendingRef.current = false; clearStableTimer();
    const next = ++remountCountRef.current;
    setRemountCount(next); setCrashedInBoundary(next <= MAX_REMOUNTS);
  }, [clearStableTimer]);

  const handleRetry = useCallback(() => {
    lossPendingRef.current = false; clearStableTimer(); remountCountRef.current = 0;
    setRemountCount(0); setIsRecovering(false); setCrashedInBoundary(false);
    setWebglOk(probeWebGLAvailability()); setRemountKey((k) => k + 1);
  }, [clearStableTimer]);

  useEffect(() => {
    const recoveringActive = (isRecovering || crashedInBoundary) && remountCount <= MAX_REMOUNTS;
    if (!recoveringActive && webglOk) return;
    if (!recoveringActive) {
      const onRecoverEvent = () => { if (!isHidden() && probeWebGLAvailability()) { setWebglOk(true); setRemountKey((k) => k + 1); } };
      document.addEventListener('visibilitychange', onRecoverEvent);
      window.addEventListener('focus', onRecoverEvent);
      return () => { document.removeEventListener('visibilitychange', onRecoverEvent); window.removeEventListener('focus', onRecoverEvent); };
    }

    let cancelled = false;
    let timer: number | undefined;
    let waitingForVisible = false;
    const clearTimer = () => { if (timer !== undefined) { window.clearTimeout(timer); timer = undefined; } };
    const tryProbe = (nextIdx: number) => {
      clearTimer();
      if (cancelled) return;
      if (isHidden()) { waitingForVisible = true; return; }
      if (probeWebGLAvailability()) {
        setIsRecovering(false); setCrashedInBoundary(false); setWebglOk(true); setRemountKey((k) => k + 1);
      } else if (nextIdx < RECOVERY_BACKOFF_MS.length) {
        timer = window.setTimeout(() => tryProbe(nextIdx + 1), RECOVERY_BACKOFF_MS[nextIdx]);
      } else {
        setIsRecovering(false); setCrashedInBoundary(false); setWebglOk(false);
      }
    };
    const onWake = () => { if (waitingForVisible && !isHidden()) { waitingForVisible = false; tryProbe(0); } };
    const onVisibility = () => { if (isHidden()) { clearTimer(); waitingForVisible = true; } else onWake(); };

    if (isHidden()) waitingForVisible = true;
    else {
      const startIdx = Math.min(Math.max(0, remountCount - 1), RECOVERY_BACKOFF_MS.length - 1);
      timer = window.setTimeout(() => tryProbe(startIdx + 1), RECOVERY_BACKOFF_MS[startIdx]);
    }
    document.addEventListener('visibilitychange', onVisibility);
    window.addEventListener('focus', onWake);
    return () => {
      cancelled = true; clearTimer();
      document.removeEventListener('visibilitychange', onVisibility);
      window.removeEventListener('focus', onWake);
    };
  }, [webglOk, isRecovering, crashedInBoundary, remountCount]);

  useEffect(() => {
    if (!webglOk || isRecovering || crashedInBoundary || remountCount <= 0 || remountCount > MAX_REMOUNTS) return;
    const arm = () => {
      clearStableTimer();
      if (!isHidden() && !lossPendingRef.current) {
        stableTimerRef.current = window.setTimeout(() => { remountCountRef.current = 0; setRemountCount(0); }, STABLE_RESET_MS);
      }
    };
    arm();
    document.addEventListener('visibilitychange', arm);
    return () => { clearStableTimer(); document.removeEventListener('visibilitychange', arm); };
  }, [webglOk, isRecovering, crashedInBoundary, remountCount, clearStableTimer]);

  return { webglOk, remountCount, remountKey, isRecovering, crashedInBoundary, cancelStableReset, handleContextLost, handleBoundaryCrash, handleRetry };
}
