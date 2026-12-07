# BlackBoard/src/agents/aligner.py
# @ai-rules:
# 1. [Pattern]: Poll-driven event creation — _drain_once() fires every ALIGNER_POLL_INTERVAL seconds,
#    re-checks health/sync state from Redis before creating events. No in-memory dwell state.
# 2. [Pattern]: TimeKeeper lifecycle — start()/stop() own an asyncio.Task running _poll_loop().
# 3. [Pattern]: _trigger_architect returns outcome string ("created", "suppressed_active",
#    "suppressed_cooldown", "suppressed_escalation") for drain disposition.
# 4. [Constraint]: AIR GAP: No kubernetes or git imports allowed. LLM access via .llm adapter only.
# 5. [Constraint]: All generate() calls MUST set max_output_tokens explicitly.
# 6. [Pattern]: pending_count is an in-memory property updated at drain cycle start/end.
# 7. [Gotcha]: Post-restart gap: _initial_sync(suppress_callbacks=True) won't re-populate
#    pending for already-unhealthy apps. Same as prior edge-triggered behavior.
# 8. [Pattern]: Flood consolidation — when >ALIGNER_FLOOD_THRESHOLD signals from the same
#    ArgoCD app arrive in one drain, create ONE consolidated "sync flood" event instead of N.
# 9. [Pattern]: WIP back-pressure — _get_wip_headroom() queries active+deferred count before
#    creating events. Excess signals are restaged (not lost). Prevents unbounded input buffer.
"""
Agent 1: The Aligner (The Listener)

Role: Truth Maintenance & Deterministic Health/Sync Escalation
Nature: Hybrid Daemon (Python + Gemini LLM via google-genai for filter configuration only)

The Aligner reacts to ArgoCDObserver health/sync state transitions and creates
events for the Brain -- deterministically, not via LLM judgment. It can still be
configured via natural language (e.g., "Ignore errors for 1h") for noise filtering.

CLOSED-LOOP: The Aligner detects state transitions and creates events for the
Brain to process, completing the observation -> triage loop.

AIR GAP: This module may import google-genai (for configure_filter) but NOT kubernetes or git.
"""
# NOTE: Aligner uses GeminiAdapter via .llm subpackage (model from LLM_MODEL_ALIGNER),
# used exclusively by configure_filter(). Independent of Brain's Pro model.
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
import json
import logging
import os
import time
from typing import TYPE_CHECKING, Optional

from ..models import ESCALATION_SCOPE_MAP
from ..state.wip_meta import fetch_active_events_meta, is_automated_wip_event
from ..utils.prompt_sanitize import sanitize_kargo_id, sanitize_untrusted_line

# AIR GAP ENFORCEMENT: Only these imports allowed
# import kubernetes  # FORBIDDEN
# import git  # FORBIDDEN

if TYPE_CHECKING:
    from ..state.blackboard import BlackboardState

logger = logging.getLogger(__name__)


class FilterRule:
    """A filter rule for noise reduction."""
    
    def __init__(
        self,
        name: str,
        ignore_errors: bool = False,
        ignore_metrics: bool = False,
        until: Optional[float] = None,
        service: Optional[str] = None,
    ):
        self.name = name
        self.ignore_errors = ignore_errors
        self.ignore_metrics = ignore_metrics
        self.until = until  # Unix timestamp when rule expires
        self.service = service  # Optional: apply only to this service
    
    def is_active(self) -> bool:
        """Check if rule is still active."""
        if self.until is None:
            return True
        return time.time() < self.until
    
    def applies_to(self, service: str) -> bool:
        """Check if rule applies to a service."""
        if self.service is None:
            return True
        return self.service == service


class Aligner:
    """
    The Aligner agent - reacts to ArgoCD health/sync transitions and maintains truth.
    
    Responsibilities:
    - Apply filter rules for noise reduction
    - Deterministic escalation on ArgoCD health/sync state transitions (no LLM)
    - Detect state transitions and create events for Brain (closed-loop)
    - Provide check_state() for Brain inline verification
    - Configurable via natural language (Gemini Flash via LLM adapter, filter config only)
    """
    
    def __init__(self, blackboard: "BlackboardState", brain: Any = None):
        self.blackboard = blackboard
        self.brain = brain
        self.filter_rules: list[FilterRule] = []
        self._adapter = None
        
        # LLM config -- Aligner uses Gemini (model from LLM_MODEL_ALIGNER) for configure_filter() only
        self._llm_enabled = bool(os.getenv("GCP_PROJECT"))
        self.temperature = float(os.getenv("LLM_TEMPERATURE_ALIGNER", "0.3"))
        
        # Event creation cooldown -- prevents rapid event churn after close/resolve cycles
        self._last_event_creation: dict[str, float] = {}  # service -> last event creation timestamp

        # Poll loop state (TimeKeeper pattern)
        self._running: bool = False
        self._task: Optional[asyncio.Task] = None
        self._poll_interval = int(os.getenv("ALIGNER_POLL_INTERVAL", "30"))
        self._dwell_seconds = float(os.getenv("ALIGNER_DWELL_SECONDS", "30"))
        self._wip_cap = int(os.getenv("MAX_ACTIVE_EVENTS", "20"))
        self._wip_counter: Callable[..., Awaitable[int]] | None = None
        self._flood_threshold = int(os.getenv("ALIGNER_FLOOD_THRESHOLD", "3"))
        self._pending_count: int = 0
    
    async def _get_adapter(self):
        """Lazy-load LLM adapter (always Gemini for Aligner, model from LLM_MODEL_ALIGNER)."""
        if self._adapter is None and self._llm_enabled:
            try:
                from .llm import create_adapter
                
                project = os.getenv("GCP_PROJECT")
                location = os.getenv("GCP_LOCATION", "us-central1")
                model_name = os.getenv("LLM_MODEL_ALIGNER", "gemini-4-argon")
                
                self._adapter = create_adapter("gemini", project, location, model_name)
                logger.info(f"Aligner LLM adapter initialized: gemini/{model_name}")
            except Exception as e:
                logger.warning(f"LLM adapter not available for Aligner: {e}")
                self._adapter = None
        
        return self._adapter

    # =========================================================================
    # Poll Loop Lifecycle (TimeKeeper pattern)
    # =========================================================================

    @property
    def pending_count(self) -> int:
        """In-memory pending count updated each drain cycle."""
        return self._pending_count

    async def start(self) -> None:
        """Start the poll loop task."""
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._poll_loop())
        logger.info("Aligner poll loop started (interval=%ds, dwell=%ds)",
                    self._poll_interval, self._dwell_seconds)

    async def stop(self) -> None:
        """Stop the poll loop task. Idempotent when never started."""
        if not self._running:
            return
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _poll_loop(self) -> None:
        """Periodic drain loop — fires _drain_once every poll interval."""
        while self._running:
            try:
                await self._drain_once()
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("Aligner drain cycle failed")
            await asyncio.sleep(self._poll_interval)

    async def _drain_once(self) -> None:
        """Drain dwell-expired signals with flood consolidation and WIP back-pressure.

        Three phases:
        1. Read metadata + re-check health (discard self-resolved)
        2. Group by ArgoCD app — consolidate floods (>threshold from same app → 1 event)
        3. Apply WIP headroom cap — restage excess instead of creating unbounded events
        """
        keys = await self.blackboard.drain_aligner_pending(self._dwell_seconds)
        if not keys:
            return
        self._pending_count = await self.blackboard.count_aligner_pending()

        # Phase 1: Re-check health, collect still-sick signals
        sick_signals: list[tuple[str, dict]] = []
        resolved = 0
        for key in keys:
            try:
                meta_json = await self.blackboard.redis.hget(
                    "darwin:aligner:pending:meta", key
                )
                if meta_json is None:
                    logger.warning("Orphan pending key %s, cleaning up", key)
                    await self.blackboard.commit_aligner_signal(key)
                    continue
                meta = json.loads(meta_json)
                if "|" not in key:
                    logger.warning("Malformed pending key %s, cleaning up", key)
                    await self.blackboard.commit_aligner_signal(key)
                    continue
                target, _ = key.split("|", 1)
                subject_type = meta.get("subject_type", "service")

                if subject_type == "service":
                    svc = await self.blackboard.get_service(target)
                    if svc is None or svc.health_status in ("Healthy", "Progressing"):
                        await self.blackboard.commit_aligner_signal(key)
                        if svc and svc.health_status == "Healthy":
                            await self._notify_active_events(target, "self-resolved")
                            try:
                                await self.blackboard.clear_escalation_flag(target, scope="health")
                            except Exception:
                                pass
                        resolved += 1
                        continue
                else:
                    sync_val = await self.blackboard.redis.hget(
                        f"darwin:argocd_app_sync:{target}", "sync_status"
                    )
                    if sync_val in ("Synced", None):
                        await self.blackboard.commit_aligner_signal(key)
                        resolved += 1
                        continue

                sick_signals.append((key, meta))
            except Exception:
                logger.exception("Drain phase-1 error for key %s, committing to prevent retry loop", key)
                try:
                    await self.blackboard.commit_aligner_signal(key)
                except Exception:
                    pass

        if not sick_signals:
            self._pending_count = await self.blackboard.count_aligner_pending()
            if keys:
                logger.info(
                    "Aligner drain: %d expired, 0 events, %d self-resolved, 0 re-dwelled",
                    len(keys), resolved,
                )
            return

        # Phase 2: Flood consolidation — group by ArgoCD app
        app_groups: dict[str, list[tuple[str, dict]]] = {}
        individual: list[tuple[str, dict]] = []
        for key, meta in sick_signals:
            app = meta.get("argocd_app", "")
            if app:
                app_groups.setdefault(app, []).append((key, meta))
            else:
                individual.append((key, meta))

        to_create: list[tuple[str, list[tuple[str, dict]]]] = []
        for app, signals in app_groups.items():
            if len(signals) > self._flood_threshold:
                to_create.append((app, signals))
            else:
                individual.extend(signals)

        # Phase 3: WIP-aware batch cap
        available = await self._get_wip_headroom()
        created = restaged = 0

        for app, signals in to_create:
            if created >= available:
                for k, m in signals:
                    await self.blackboard.restage_aligner_signal(k, m)
                restaged += len(signals)
                continue
            try:
                outcome = await self._create_consolidated_event(app, signals)
            except Exception:
                logger.exception("Consolidated event creation failed for %s, restaging", app)
                for k, m in signals:
                    await self.blackboard.restage_aligner_signal(k, m)
                restaged += len(signals)
                continue
            if outcome == "created":
                created += 1
                for k, _ in signals:
                    await self.blackboard.commit_aligner_signal(k)
            elif outcome == "suppressed_active":
                for k, _ in signals:
                    await self.blackboard.commit_aligner_signal(k)
            else:
                for k, m in signals:
                    await self.blackboard.restage_aligner_signal(k, m)
                restaged += len(signals)

        for key, meta in individual:
            if created >= available:
                await self.blackboard.restage_aligner_signal(key, meta)
                restaged += 1
                continue
            try:
                target, _ = key.split("|", 1)
                anomaly_type = meta.get("anomaly_type", "health")
                outcome = await self._trigger_architect(
                    target, anomaly_type.replace("_", " "),
                    meta["display_text"],
                    domain=meta.get("domain", "complicated"),
                    severity_level=meta.get("severity", "warning"),
                    subject_type=meta.get("subject_type", "service"),
                    argocd_app=meta.get("argocd_app", ""),
                )
                if outcome in ("created", "suppressed_active"):
                    await self.blackboard.commit_aligner_signal(key)
                    if outcome == "created":
                        created += 1
                else:
                    await self.blackboard.restage_aligner_signal(key, meta)
                    restaged += 1
            except Exception:
                logger.exception("Individual event creation failed for %s, restaging", key)
                await self.blackboard.restage_aligner_signal(key, meta)
                restaged += 1

        self._pending_count = await self.blackboard.count_aligner_pending()
        if keys:
            consolidated_count = sum(1 for _, sigs in to_create if len(sigs) > 0)
            logger.info(
                "Aligner drain: %d expired, %d events (%d consolidated from %d signals), "
                "%d self-resolved, %d re-dwelled (headroom: %d/%d)",
                len(keys), created, consolidated_count,
                sum(len(sigs) for _, sigs in to_create),
                resolved, restaged, available, self._wip_cap,
            )

    def set_wip_counter(self, counter: Callable[..., Awaitable[int]] | None) -> None:
        """Inject global WIP counter (e.g. Brain.count_global_wip)."""
        self._wip_counter = counter

    async def _local_count_wip(self) -> int:
        meta_map = await fetch_active_events_meta(self.blackboard)
        return sum(1 for meta in meta_map.values() if is_automated_wip_event(meta, include_new=True))

    async def _get_wip_headroom(self) -> int:
        """Query current WIP usage and return available headroom for new events.

        Uses injected Brain._count_global_wip(include_new=True) if wired,
        or falls back to local status map.
        """
        if self._wip_counter is not None:
            try:
                wip_used = await self._wip_counter(include_new=True)
                return max(0, self._wip_cap - wip_used)
            except Exception as e:
                logger.warning(
                    "Injected WIP counter failed in Aligner._get_wip_headroom, falling back to local: %s",
                    e,
                )
        try:
            wip_used = await self._local_count_wip()
            return max(0, self._wip_cap - wip_used)
        except Exception as e:
            logger.warning("Failed to query WIP headroom: %s (defaulting to 5)", e)
            return 5

    async def _create_consolidated_event(
        self, app: str, signals: list[tuple[str, dict]],
    ) -> str:
        """Create a single consolidated event for a flood from one ArgoCD app.

        Computes max severity across all signals in the group.
        Returns same outcome strings as _trigger_architect.
        """
        affected_targets = []
        for key, _ in signals:
            if "|" in key:
                target, _ = key.split("|", 1)
                affected_targets.append(target)

        _SEVERITY_RANK = {"info": 0, "warning": 1, "critical": 2}
        max_severity = max(
            (m.get("severity", "warning") for _, m in signals),
            key=lambda s: _SEVERITY_RANK.get(s, 1),
        )

        display_text = (
            f"ArgoCD sync flood: {len(signals)} services affected in {app}. "
            f"Affected: {', '.join(affected_targets[:10])}"
            f"{'...' if len(affected_targets) > 10 else ''}"
        )

        first_meta = signals[0][1]
        return await self._trigger_architect(
            app,
            "argocd sync flood",
            display_text,
            domain=first_meta.get("domain", "complicated"),
            severity_level=max_severity,
            subject_type="system",
            argocd_app=app,
        )

    async def configure_filter(self, instruction: str) -> Optional[FilterRule]:
        """
        Configure a filter rule from natural language instruction.
        
        Examples:
        - "Ignore errors for 1 hour"
        - "Ignore metrics from inventory-api for 30 minutes"
        - "Stop filtering errors"
        
        Uses Gemini Flash (via LLM adapter) to parse the instruction into a FilterRule.
        """
        adapter = await self._get_adapter()
        
        if adapter is None:
            # Fallback: simple parsing without AI
            return self._parse_simple_filter(instruction)
        
        try:
            prompt = f"""
            Parse this filter instruction into JSON:
            "{instruction}"
            
            Return ONLY valid JSON with these fields:
            - name: string (description of the rule)
            - ignore_errors: boolean (true if ignoring error rate)
            - ignore_metrics: boolean (true if ignoring all metrics)
            - duration_minutes: integer (how long the rule should last, 0 for permanent)
            - service: string or null (specific service to apply to, or null for all)
            
            Example response:
            {{"name": "Ignore errors for maintenance", "ignore_errors": true, "ignore_metrics": false, "duration_minutes": 60, "service": null}}
            """
            
            response = await adapter.generate(
                system_prompt="",
                contents=prompt,
                temperature=self.temperature,
                max_output_tokens=int(os.getenv("LLM_MAX_TOKENS_ALIGNER", "10000")),
                thinking_level=os.getenv("LLM_THINKING_ALIGNER") or "low",
            )
            from .llm import PROVIDER_VERTEX_GEMINI, record_token_usage
            record_token_usage("aligner", response.usage, provider=PROVIDER_VERTEX_GEMINI)
            
            import json
            raw = (response.text or "").strip()
            if not raw:
                logger.warning("Aligner LLM returned empty response for filter config")
                return self._parse_simple_filter(instruction)
            if raw.startswith("```"):
                raw = raw.split("\n", 1)[1].rsplit("```", 1)[0].strip() if "\n" in raw else raw.strip("`").strip()
            try:
                data = json.loads(raw)
            except json.JSONDecodeError as e:
                logger.warning(f"Aligner LLM returned invalid JSON for filter config ({e}), falling back to simple parser")
                return self._parse_simple_filter(instruction)
            
            until = None
            if data.get("duration_minutes", 0) > 0:
                until = time.time() + (data["duration_minutes"] * 60)
            
            rule = FilterRule(
                name=data.get("name", instruction),
                ignore_errors=data.get("ignore_errors", False),
                ignore_metrics=data.get("ignore_metrics", False),
                until=until,
                service=data.get("service"),
            )
            
            self.filter_rules.append(rule)
            logger.info(f"Filter rule added: {rule.name}")
            
            return rule
        
        except Exception as e:
            logger.error(f"Failed to parse filter instruction: {e}")
            return None
    
    def _parse_simple_filter(self, instruction: str) -> Optional[FilterRule]:
        """Simple fallback parsing without AI."""
        instruction_lower = instruction.lower()
        
        # Parse duration
        duration_minutes = 60  # Default 1 hour
        if "30 min" in instruction_lower:
            duration_minutes = 30
        elif "1 hour" in instruction_lower or "1h" in instruction_lower:
            duration_minutes = 60
        elif "2 hour" in instruction_lower or "2h" in instruction_lower:
            duration_minutes = 120
        
        # Parse what to ignore
        ignore_errors = "error" in instruction_lower
        ignore_metrics = "metric" in instruction_lower
        
        if not ignore_errors and not ignore_metrics:
            return None
        
        until = time.time() + (duration_minutes * 60)
        
        rule = FilterRule(
            name=instruction,
            ignore_errors=ignore_errors,
            ignore_metrics=ignore_metrics,
            until=until,
        )
        
        self.filter_rules.append(rule)
        logger.info(f"Filter rule added (simple parse): {rule.name}")
        
        return rule
    
    def clear_expired_rules(self) -> int:
        """Remove expired filter rules. Returns count of removed rules."""
        original_count = len(self.filter_rules)
        self.filter_rules = [r for r in self.filter_rules if r.is_active()]
        removed = original_count - len(self.filter_rules)
        
        if removed > 0:
            logger.info(f"Cleared {removed} expired filter rules")
        
        return removed
    
    def should_filter(self, service: str, is_error: bool = False) -> bool:
        """Check if data should be filtered based on active rules."""
        self.clear_expired_rules()
        
        for rule in self.filter_rules:
            if not rule.applies_to(service):
                continue
            
            if is_error and rule.ignore_errors:
                return True
            
            if rule.ignore_metrics:
                return True
        
        return False
    
    async def handle_recovery(self, target: str, message: str, scope: str) -> None:
        """Handle a recovery signal from the observer.

        scope="health": notify active events + clear escalation flag + ZREM pending
        scope="sync": ZREM pending only (sync never had a recovery-notify path)
        """
        if scope == "health":
            await self._notify_active_events(target, message)
            try:
                await self.blackboard.clear_escalation_flag(target, scope="health")
            except Exception as e:
                logger.warning("Failed to clear escalation flag on recovery: %s", e)
        key = f"{target}|{scope}"
        await self.blackboard.remove_aligner_pending(key)

    async def _check_escalation_gate(self, service: str, scope: str) -> bool:
        """Layer 3 escalation suppression gate — direct HGET, not get_service().

        Returns True if an escalation flag exists for the given scope (= suppress event).
        Uses direct get_escalation_flag() which works for both real service keys AND
        synthetic argocd_app keys (unlike get_service() which returns None for synthetics).
        """
        try:
            flag = await self.blackboard.get_escalation_flag(service, scope=scope)
        except Exception:
            flag = None
        if flag:
            flag_eid = flag.split('|')[0]
            logger.info(f"Escalation gate: suppressing {service} scope={scope} (pending {flag_eid})")
            return True
        return False

    async def _trigger_architect(
        self, service: str, anomaly_type: str, display_text: str,
        domain: str = "complicated", severity_level: str = "warning",
        subject_type: str = "service", argocd_app: str = "",
    ) -> str:
        """
        Create an event for the Brain to process -- with three-layer deduplication.
        
        Returns outcome string for poll loop disposition:
        - "created": event was created, caller should commit pending signal
        - "suppressed_active": active event already covers this service
        - "suppressed_cooldown": cooldown period active, caller should restage
        - "suppressed_escalation": escalation flag set, caller should restage
        """
        # Layer 1: check if an active event already exists for this service
        active_ids = await self.blackboard.get_active_events()
        for eid in active_ids:
            existing = await self.blackboard.get_event(eid)
            if existing and existing.service == service and existing.status.value in ("new", "active", "deferred"):
                logger.info(
                    f"Skipping event creation for {service} ({anomaly_type}) "
                    f"-- active event {eid} already exists (status: {existing.status.value})"
                )
                return "suppressed_active"

        # Layer 2: time-based cooldown (5 minutes between events per service)
        COOLDOWN_SECONDS = 300
        now = time.time()
        last_event_time = self._last_event_creation.get(service, 0)
        if not last_event_time:
            redis_ts = await self.blackboard.redis.get(f"darwin:aligner:cooldown:{service}")
            if redis_ts:
                last_event_time = float(redis_ts)
                self._last_event_creation[service] = last_event_time
        if now - last_event_time < COOLDOWN_SECONDS:
            logger.info(
                f"Skipping event for {service} ({anomaly_type}): "
                f"cooldown ({int(now - last_event_time)}s/{COOLDOWN_SECONDS}s since last)"
            )
            return "suppressed_cooldown"

        # Layer 3: escalation suppression (flag set by Brain on report_incident)
        scope = ESCALATION_SCOPE_MAP.get(subject_type, "health")
        if await self._check_escalation_gate(service, scope):
            logger.info(f"Skipping event for {service} ({anomaly_type}): escalation gate (scope={scope})")
            return "suppressed_escalation"

        from ..iam.binding_resolver import resolve_automated_stamp
        from ..iam.runtime import is_iam_enabled
        from ..models import EventEvidence

        evidence_obj = EventEvidence(
            display_text=display_text,
            source_type="aligner",
            triggered_by="system",
            domain=domain,
            domain_confidence="assessed",
            severity=severity_level,
            metrics=None,
            argocd_app=argocd_app or None,
        )

        create_kwargs: dict[str, Any] = {}
        if is_iam_enabled():
            candidates: list[tuple[str, str]] = []
            if argocd_app:
                candidates.append(("argocd_app", argocd_app))
            candidates.extend([("argocd_app", service), ("service", service)])
            stamp = await resolve_automated_stamp(candidates)
            create_kwargs = {
                "workspace_scope": stamp.workspace_scope,
                "team_id": stamp.team_id,
                "workspace_id": stamp.workspace_id,
            }

        await self.blackboard.create_event(
            source="aligner",
            service=service,
            reason=anomaly_type.replace("_", " "),
            evidence=evidence_obj,
            subject_type=subject_type,
            **create_kwargs,
        )
        self._last_event_creation[service] = now
        await self.blackboard.redis.set(
            f"darwin:aligner:cooldown:{service}", str(now), ex=COOLDOWN_SECONDS + 60
        )
        logger.info(f"Created event for {service} ({anomaly_type})")
        return "created"

    async def _trigger_event(
        self, service: str, anomaly_type: str, display_text: str,
        domain: str = "complicated", severity_level: str = "warning",
        subject_type: str = "service", argocd_app: str = "",
    ) -> str:
        """Alias for _trigger_architect."""
        eff_subject = "service" if subject_type == "argocd_app" else subject_type
        return await self._trigger_architect(
            service, anomaly_type, display_text,
            domain=domain, severity_level=severity_level,
            subject_type=eff_subject, argocd_app=argocd_app,
        )

    async def _notify_active_events(self, service: str, message: str) -> None:
        """Append an aligner.confirm turn to any active events for this service.

        When an anomaly resolves (e.g., CPU returns to normal), the Brain needs
        to see this in the event conversation -- otherwise it continues chasing
        a problem that no longer exists.

        Noise suppression:
        1. Skip DEFERRED events (Brain explicitly chose to wait)
        2. Skip if a previous confirm is still unprocessed (SENT/DELIVERED)
        """
        from ..models import ConversationTurn
        active_ids = await self.blackboard.get_active_events()
        for eid in active_ids:
            event = await self.blackboard.get_event(eid)
            if event and event.service == service:
                # Skip DEFERRED events -- Brain explicitly chose to wait
                if event.status.value == "deferred":
                    logger.debug(f"Skipping notify for deferred event {eid}")
                    continue
                # Dedup: skip if a previous confirm is still unprocessed
                pending = [
                    t for t in event.conversation
                    if t.actor == "aligner" and t.action == "confirm"
                    and t.status.value in ("sent", "delivered")
                ]
                if pending:
                    pending[0].evidence = message
                    await self.blackboard.update_turn_evidence(eid, pending[0].turn, message)
                    logger.info(f"Updated pending confirm for {eid} with fresh metrics")
                    continue
                turn = ConversationTurn(
                    turn=len(event.conversation) + 1,
                    actor="aligner",
                    action="confirm",
                    evidence=message,
                )
                await self.blackboard.append_turn(eid, turn)
                logger.info(f"Aligner notified active event {eid}: {message}")

    async def check_state(self, service: str) -> dict:
        """Return current state of a service for Brain re-trigger."""
        svc = await self.blackboard.get_service(service)
        if not svc:
            return {"service": service, "status": "not_found"}
        return {
            "service": service,
            "health_status": svc.health_status,
            "sync_status": svc.sync_status,
            "argocd_app": svc.argocd_app,
            "replicas_ready": svc.replicas_ready,
            "replicas_desired": svc.replicas_desired,
            "version": svc.version,
        }
    
    async def handle_failed_promotion(
        self, *, service: str, project: str, stage: str, promotion: str,
        freight: str, phase: str, message: str, failed_step: str,
        mr_url: str = "", started_at: str = "", finished_at: str = "",
        failure_type: str = "promotion", verification_id: str = "",
        analysis_run: str = "",
    ) -> Optional[str]:
        """Create an event for a failed Kargo promotion or verification (called by KargoObserver).

        Returns the event_id on creation, None if skipped (active event, cooldown, or escalation gate).
        """
        safe_service = sanitize_untrusted_line(service, max_len=120, redact=False)
        active_ids = await self.blackboard.get_active_events()
        for eid in active_ids:
            existing = await self.blackboard.get_event(eid)
            if existing and existing.service == safe_service and existing.status.value in ("new", "active", "deferred"):
                logger.info(f"Skipping Kargo event for {safe_service}: active event {eid} exists")
                return None

        COOLDOWN_SECONDS = 300
        now = time.time()
        last_event_time = self._last_event_creation.get(safe_service, 0)
        if not last_event_time:
            redis_ts = await self.blackboard.redis.get(f"darwin:aligner:cooldown:{safe_service}")
            if redis_ts:
                last_event_time = float(redis_ts)
                self._last_event_creation[safe_service] = last_event_time
        if now - last_event_time < COOLDOWN_SECONDS:
            logger.info(f"Skipping Kargo event for {safe_service}: cooldown ({int(now - last_event_time)}s/{COOLDOWN_SECONDS}s)")
            return None

        # Layer 3: escalation suppression (kargo scope)
        if await self._check_escalation_gate(safe_service, "kargo"):
            return None

        return await self.trigger_kargo_event(
            service=service, project=project, stage=stage, promotion=promotion,
            freight=freight, phase=phase, message=message, failed_step=failed_step,
            mr_url=mr_url, started_at=started_at, finished_at=finished_at,
            failure_type=failure_type, verification_id=verification_id,
            analysis_run=analysis_run,
        )

    async def trigger_kargo_event(
        self, *, service: str, project: str, stage: str, promotion: str = "",
        freight: str = "", phase: str = "", message: str = "", failed_step: str = "",
        mr_url: str = "", started_at: str = "", finished_at: str = "",
        failure_type: str = "promotion", verification_id: str = "",
        analysis_run: str = "",
        workspace_scope: Optional[str] = None,
        team_id: Optional[str] = None,
        workspace_id: Optional[str] = None,
        created_by_email: Optional[str] = None,
    ) -> str:
        """Build Kargo evidence, stamp tenant scope, and create the event."""
        COOLDOWN_SECONDS = 300
        now = time.time()
        safe_service = sanitize_untrusted_line(service, max_len=120, redact=False)
        gitlab_context = None
        if mr_url and failure_type != "verification":
            from ..utils.vcs_approval import parse_mr_url
            parsed = parse_mr_url(mr_url)
            if parsed:
                project_id, mr_iid = parsed
                gitlab_context = {
                    "target_url": mr_url,
                    "project_id": str(project_id),
                    "mr_iid": int(mr_iid),
                    "mirrored_from_kargo": True,
                }

        is_verification = failure_type == "verification"
        safe_msg = sanitize_untrusted_line(message, max_len=200, redact=True)
        safe_stage = sanitize_untrusted_line(stage, max_len=120, redact=False)
        safe_project = sanitize_untrusted_line(project, max_len=120, redact=False)
        safe_analysis = sanitize_kargo_id(analysis_run, max_len=120)
        safe_phase = sanitize_untrusted_line(phase, max_len=120, redact=False)
        safe_failed_step = sanitize_untrusted_line(failed_step, max_len=120, redact=False)
        safe_verif_id = sanitize_kargo_id(verification_id, max_len=120)

        if is_verification:
            display_text = f"[kargo] Verification failed: {safe_stage}@{safe_project} -- {safe_msg}"
            reason = f"kargo verification failed: {safe_analysis or safe_phase}"
        else:
            display_text = f"[kargo] Promotion failed: {safe_stage}@{safe_project} -- {safe_msg}"
            reason = f"kargo promotion failed: {safe_failed_step or safe_phase}"

        from ..iam.binding_resolver import resolve_automated_stamp
        from ..iam.runtime import is_iam_enabled
        from ..models import EventEvidence

        evidence = EventEvidence(
            display_text=display_text,
            source_type="aligner",
            triggered_by="system",
            domain="clear",
            domain_confidence="assessed",
            severity="warning",
            gitlab_context=gitlab_context,
            kargo_context={
                "project": project,
                "stage": stage,
                "promotion": promotion,
                "freight": freight,
                "phase": phase,
                "message": message,
                "failed_step": failed_step,
                "mr_url": mr_url,
                "started_at": started_at,
                "finished_at": finished_at,
                "failure_type": failure_type,
                "verification_id": verification_id,
                "analysis_run": analysis_run,
            },
        )
        create_kwargs: dict[str, Any] = {}
        if workspace_scope is not None:
            create_kwargs = {
                "workspace_scope": workspace_scope,
                "team_id": team_id,
                "workspace_id": workspace_id,
                "created_by_email": created_by_email,
            }
        elif is_iam_enabled():
            candidates: list[tuple[str, str]] = [("kargo_project", project)]
            if mr_url:
                candidates.append(("gitlab_repo", mr_url))
            candidates.append(("service", safe_service))
            stamp = await resolve_automated_stamp(candidates)
            create_kwargs = {
                "workspace_scope": stamp.workspace_scope,
                "team_id": stamp.team_id,
                "workspace_id": stamp.workspace_id,
            }
        event_id = await self.blackboard.create_event(
            source="aligner",
            service=safe_service,
            reason=reason,
            evidence=evidence,
            subject_type="kargo_stage",
            **create_kwargs,
        )
        self._last_event_creation[safe_service] = now
        await self.blackboard.redis.set(
            f"darwin:aligner:cooldown:{safe_service}", str(now), ex=COOLDOWN_SECONDS + 60
        )
        if is_verification:
            logger.info(f"Created Kargo event for {safe_service} (verification {safe_phase}: {safe_analysis or safe_verif_id})")
        else:
            logger.info(f"Created Kargo event for {safe_service} ({safe_phase}: {safe_failed_step})")
        return event_id

    async def handle_promotion_recovery(
        self, *, service: str, project: str, stage: str, promotion: str,
        failure_type: str = "promotion", verification_id: str = "",
    ) -> None:
        """Notify active events that a newer promotion or verification succeeded (called by KargoObserver)."""
        safe_service = sanitize_untrusted_line(service, max_len=120, redact=False)
        if failure_type == "verification":
            msg = f"[kargo] Verification succeeded: {stage}@{project} (verification={verification_id or promotion})"
        else:
            msg = f"[kargo] Promotion succeeded: {stage}@{project} (promotion={promotion})"
        try:
            await self._notify_active_events(safe_service, msg)
        finally:
            try:
                await self.blackboard.clear_escalation_flag(safe_service, scope="kargo")
            except Exception as ce:
                logger.warning(f"Failed to clear escalation flag on Kargo recovery for {safe_service}: {ce}")

    def get_active_rules(self) -> list[dict]:
        """Get list of active filter rules."""
        self.clear_expired_rules()
        
        return [
            {
                "name": rule.name,
                "ignore_errors": rule.ignore_errors,
                "ignore_metrics": rule.ignore_metrics,
                "service": rule.service,
                "expires_in_seconds": (rule.until - time.time()) if rule.until else None,
            }
            for rule in self.filter_rules
        ]
