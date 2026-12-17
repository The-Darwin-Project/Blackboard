# BlackBoard/src/state/archive_alert_evaluator.py
# @ai-rules:
# 1. [Pattern]: 3-signal archive health evaluator (180s outage, 120s grace, 300s/720s consumer/sweeper staleness
#    matching Helm livenessMaxAgeSeconds=300 / sweeperLivenessMaxAgeSeconds=720, dead watermark, backlog).
# 2. [Pattern]: Cooldown via IntervalGate (1800s); single [RESOLVED] notices gated by alerted booleans.
# 3. [Constraint]: <= 100 lines; zero imports from src.agents, src.dependencies, or src.channels.
from __future__ import annotations

import time
from typing import Any, Callable

from src.state.archive_relief_gate import IntervalGate

ALERT_COOLDOWN_S, OUTAGE_SUSTAINED_S, STARTUP_GRACE_S = 1800.0, 180.0, 120.0
CONSUMER_STALE_S, SWEEPER_STALE_S, BACKLOG_HIGH_THRESHOLD, BACKLOG_STUCK_TICKS = 300.0, 720.0, 1000, 3


class ArchiveAlertEvaluator:
    """Evaluates FlowCollector redis_health dicts and emits rate-limited #darwin-infra alerts."""

    def __init__(self, *, clock: Callable[[], float] = time.time, worker_external: bool = True,
                 cooldown_s: float = ALERT_COOLDOWN_S) -> None:
        self._clock, self._worker_external = clock, worker_external
        self._started_at = float(clock())
        self._outage_since: float | None = None
        self._outage_alerted = self._backlog_alerted = False
        self._dead_watermark = self._backlog_stuck_ticks = 0
        self._prev_queue: int | None = None
        self._outage_gate = IntervalGate(cooldown_s, clock)
        self._dead_gate = IntervalGate(cooldown_s, clock)
        self._backlog_gate = IntervalGate(cooldown_s, clock)

    def _outage_reason(self, ws: dict[str, Any] | None, now: float) -> str | None:
        if ws is None:
            return "worker_status_missing" if (now - self._started_at) >= STARTUP_GRACE_S else None
        if (state := ws.get("breaker_state")) in ("open", "half_open"):
            return f"breaker={state}"
        if ws.get("schema_wedged"):
            return "schema_wedged"
        for key, limit, label in (("consumer_ts", CONSUMER_STALE_S, "consumer_stale"), ("sweeper_ts", SWEEPER_STALE_S, "sweeper_stale")):
            ts = ws.get(key)
            if isinstance(ts, (int, float)) and not isinstance(ts, bool) and (now - ts) >= limit:
                return f"{label}({int(now - ts)}s)"
        return None

    def _eval_outage(self, ws: dict[str, Any] | None, now: float, alerts: list[str]) -> None:
        reason = self._outage_reason(ws, now)
        if reason is None:
            self._outage_since = None
            if self._outage_alerted:
                self._outage_alerted = False
                alerts.append("[RESOLVED] Archive worker recovered and healthy")
            return
        if self._outage_since is None:
            self._outage_since = now
        elapsed = now - self._outage_since
        if elapsed >= OUTAGE_SUSTAINED_S and self._outage_gate.allow():
            self._outage_alerted = True
            err = (ws or {}).get("last_error") or "none"
            alerts.append(f"[ALERT] Archive worker outage ({reason}, elapsed={int(elapsed)}s, last_error={err})")

    def _eval_dead(self, dead: int, now: float, alerts: list[str]) -> None:
        if dead <= 0:
            self._dead_watermark = 0
        elif dead > self._dead_watermark:
            self._dead_watermark = dead
            self._dead_gate.mark(now)
            alerts.append(f"[ALERT] Archive dead-letter queue grew (archive_dead={dead})")
        elif self._dead_gate.allow():
            alerts.append(f"[ALERT] Archive dead-letter queue non-empty (archive_dead={dead})")

    def _eval_backlog(self, queue: int, ws: dict[str, Any] | None, alerts: list[str]) -> None:
        if ws is None or ws.get("breaker_state") != "closed":
            self._backlog_stuck_ticks, self._prev_queue = 0, None
            return
        if queue <= 0:
            self._backlog_stuck_ticks, self._prev_queue = 0, None
            if self._backlog_alerted:
                self._backlog_alerted = False
                alerts.append("[RESOLVED] Archive queue backlog drained (archive_queue=0)")
            return
        self._backlog_stuck_ticks = self._backlog_stuck_ticks + 1 if self._prev_queue is not None and queue >= self._prev_queue else 1
        self._prev_queue = queue
        if (queue >= BACKLOG_HIGH_THRESHOLD or self._backlog_stuck_ticks >= BACKLOG_STUCK_TICKS) and self._backlog_gate.allow():
            self._backlog_alerted = True
            alerts.append(f"[ALERT] Archive queue backlog non-draining (archive_queue={queue}, ticks={self._backlog_stuck_ticks})")

    def evaluate(self, health: dict[str, Any]) -> list[str]:
        """Evaluate one redis_health snapshot and return Slack-ready alert/resolved messages."""
        if not self._worker_external:
            return []
        now = float(self._clock())
        alerts: list[str] = []
        ws = health.get("worker_status") if isinstance(health.get("worker_status"), dict) else None
        self._eval_outage(ws, now, alerts)
        self._eval_dead(int(health.get("archive_dead", 0) or 0), now, alerts)
        self._eval_backlog(int(health.get("archive_queue", 0) or 0), ws, alerts)
        return alerts
