# BlackBoard/src/slack_gate.py
# @ai-rules:
# 1. [Constraint]: All K8s API calls MUST use asyncio.to_thread() -- kubernetes client is synchronous.
# 2. [Pattern]: Follows Observer start/stop lifecycle (same as kargo.py). Background _sync_loop task.
# 3. [Pattern]: Fail-closed -- empty groups = maintainer-only. No `if groups:` guard on instantiation.
# 4. [Gotcha]: K8s client initialized ONCE in start() via _init_k8s_client(), reused across syncs.
# 5. [Pattern]: OCP Groups store full emails (strategy c from probe). emailDomain is safety fallback only.
# 6. [Contract]: Every check() call emits INFO log: user, result, reason. Enables audit trail.
# 7. [Pattern]: _healthy=True after any successful sync. Stays True on mid-run failure (stale set kept).
#    _healthy=False only if startup never succeeded (empty set, maintainer-only).
# 8. [Constraint]: _extra_lookup_groups (atomic tuple swap) feeds IAM get_user_group_snapshot ONLY -- NEVER _allowed_emails (L11).
# 9. [Pattern]: Single _sync_lock serializes _sync_loop & request_refresh; tracked _bg_tasks cleaned in stop().
"""OCP Group-based Slack access gate -- in-memory frozenset, periodic K8s API sync."""
from __future__ import annotations

import asyncio
import inspect
import logging
import time
from typing import Any, Iterable, Sequence

logger = logging.getLogger("darwin.slack_gate")


def _mask_email(email: str) -> str:
    """Mask email for audit logs: first char + *** + @domain."""
    if not email or "@" not in email:
        return email or "<empty>"
    local, domain = email.rsplit("@", 1)
    return f"{local[0]}***@{domain}" if local else f"***@{domain}"

_K8S_TIMEOUT = (5, 10)  # (connect_timeout, read_timeout) for K8s API calls


class SlackAccessGate:
    """Gate Slack handler entry points based on OCP Group membership.

    Fetches group members from the cluster API, builds an in-memory frozenset
    of allowed emails, and checks incoming Slack users against it.
    Maintainer emails always bypass the gate.
    """

    def __init__(
        self,
        group_names: list[str],
        maintainer_emails: set[str],
        email_domain: str = "",
        sync_interval: int = 300,
        slack_access_enabled: bool = True,
    ):
        self._group_names = group_names
        self._maintainer_emails = {e.lower() for e in maintainer_emails}
        self._email_domain = (email_domain or "").strip().lstrip("@").lower()
        self._sync_interval = sync_interval
        self._slack_access_enabled = slack_access_enabled
        self._allowed_emails: frozenset[str] = frozenset()
        self._extra_lookup_groups: tuple[str, ...] = ()
        self._fetched_groups: frozenset[str] = frozenset()
        self._user_groups_by_email: dict[str, frozenset[str]] = {}
        self._healthy: bool = False
        self._last_sync_mono: float | None = None
        self._on_groups_changed: Any = None
        self._k8s_api = None
        self._sync_lock = asyncio.Lock()
        self._stopped = False
        self._refresh_pending = False
        self._task: asyncio.Task | None = None
        self._bg_tasks: set[asyncio.Task] = set()

    def set_on_groups_changed(self, callback: Any) -> None:
        self._on_groups_changed = callback

    @property
    def fetched_groups(self) -> frozenset[str]:
        return self._fetched_groups

    @property
    def is_healthy(self) -> bool:
        return self._healthy

    def set_extra_lookup_groups(self, groups: Iterable[str]) -> None:
        """Atomically swap immutable tuple of extra OCP groups for IAM snapshot lookups."""
        self._extra_lookup_groups = tuple(dict.fromkeys(g.strip() for g in groups if isinstance(g, str) and g.strip()))

    def get_user_group_snapshot(self, email: str) -> tuple[frozenset[str], frozenset[str], bool]:
        """Return (user_groups, fetched_groups, is_healthy) with raw-case OCP group names."""
        norm = email.strip().lower() if isinstance(email, str) and email.strip() else ""
        max_age = max(3 * self._sync_interval, 60)
        fresh = self._healthy and (self._last_sync_mono is None or (time.monotonic() - self._last_sync_mono) <= max_age)
        return (self._user_groups_by_email.get(norm, frozenset()), self._fetched_groups, fresh)

    def _spawn_bg_task(self, coro) -> asyncio.Task | None:
        try:
            task = asyncio.create_task(coro)
        except RuntimeError:
            coro.close()
            return None
        self._bg_tasks.add(task)
        task.add_done_callback(self._bg_tasks.discard)
        return task

    def request_refresh(self) -> None:
        """Schedule an immediate locked background sync without blocking callers."""
        if self._stopped: return
        if self._sync_lock.locked():
            self._refresh_pending = True
            return
        self._spawn_bg_task(self._safe_sync())

    async def _initial_sync(self) -> None:
        try:
            await asyncio.to_thread(self._init_k8s_client)
            await self._sync()
        except Exception as e:
            logger.critical("Slack access gate startup failed: %s. Maintainer-only mode.", e)

    async def _safe_sync(self) -> None:
        try:
            await self._sync()
        except Exception as e:
            logger.warning("Access sync failed, keeping stale set: %s", e)
        finally:
            if self._refresh_pending and not self._stopped:
                self._refresh_pending = False
                self.request_refresh()

    async def start(self):
        if self._slack_access_enabled:
            init_task = self._spawn_bg_task(self._initial_sync())
            if init_task is not None:
                try:
                    await asyncio.wait_for(asyncio.shield(init_task), timeout=5.0)
                except Exception as e:
                    logger.critical("Slack access gate startup failed: %s. Maintainer-only mode.", e)
        else:
            self._spawn_bg_task(self._initial_sync())
        self._task = asyncio.create_task(self._sync_loop())

    def _init_k8s_client(self):
        from kubernetes import client, config
        try:
            config.load_incluster_config()
        except config.ConfigException:
            config.load_kube_config()
        self._k8s_api = client.CustomObjectsApi()

    async def stop(self):
        self._stopped = True
        tasks = [t for t in (self._task, *self._bg_tasks) if t is not None and not t.done()]
        for task in tasks:
            task.cancel()
        for task in tasks:
            try:
                await task
            except asyncio.CancelledError:
                pass
        self._bg_tasks.clear()
        self._task = None

    def is_maintainer(self, email: str | None) -> bool:
        """True if email (case/whitespace-insensitive) is a configured maintainer."""
        if not email:
            return False
        return email.strip().lower() in self._maintainer_emails

    def check(self, email: str) -> bool:
        if not email:
            logger.info("slack_access_gate: user=<empty> result=deny reason=no_email")
            return False
        normalized = email.strip().lower()
        masked = _mask_email(normalized)
        if normalized in self._maintainer_emails:
            logger.info("slack_access_gate: user=%s result=allow reason=maintainer", masked)
            return True
        allowed = normalized in self._allowed_emails
        reason = "group_member" if allowed else ("unhealthy" if not self._healthy else "not_in_group")
        logger.info(
            "slack_access_gate: user=%s result=%s reason=%s",
            masked, "allow" if allowed else "deny", reason,
        )
        return allowed

    async def _sync(self):
        async with self._sync_lock:
            prev = (self._fetched_groups, self._user_groups_by_email)
            if not self._k8s_api:
                await asyncio.to_thread(self._init_k8s_client)
            extra = self._extra_lookup_groups
            all_groups = tuple(dict.fromkeys((*self._group_names, *extra)))
            group_members, user_to_groups, fetched = await asyncio.to_thread(self._fetch_groups_detail, all_groups)
            allowed = {e for g in self._group_names for e in group_members.get(g, ())}
            self._allowed_emails = frozenset(allowed)
            self._fetched_groups = fetched
            self._user_groups_by_email = {e: frozenset(gs) for e, gs in user_to_groups.items()}
            self._healthy = True
            self._last_sync_mono = time.monotonic()
            changed = (self._fetched_groups, self._user_groups_by_email) != prev
            cb = self._on_groups_changed
            if self._slack_access_enabled and not allowed and self._group_names:
                logger.warning(
                    "Access sync: 0 emails resolved from %d configured groups -- "
                    "all non-maintainer users will be denied. Check group names and RBAC.",
                    len(self._group_names),
                )
            else:
                logger.info("Access sync: %d allowed emails from %d groups", len(allowed), len(self._group_names))

        if changed and cb is not None:
            try:
                res = cb()
                if inspect.isawaitable(res):
                    await res
            except Exception as exc:
                logger.warning("on_groups_changed callback failed: %s", exc)

    def _fetch_group_members(self) -> set[str]:
        group_members, _, _ = self._fetch_groups_detail(self._group_names)
        return {e for members in group_members.values() for e in members}

    def _fetch_groups_detail(
        self, group_names: Sequence[str],
    ) -> tuple[dict[str, set[str]], dict[str, set[str]], frozenset[str]]:
        from kubernetes.client.exceptions import ApiException
        if not self._k8s_api:
            raise RuntimeError("K8s client not initialized")
        group_members: dict[str, set[str]] = {}
        user_to_groups: dict[str, set[str]] = {}
        fetched: set[str] = set()
        unmapped = 0
        for name in dict.fromkeys(group_names):
            try:
                group = self._k8s_api.get_cluster_custom_object(
                    "user.openshift.io", "v1", "groups", name,
                    _request_timeout=_K8S_TIMEOUT,
                )
            except ApiException as e:
                if e.status == 404:
                    body = str(getattr(e, "body", "") or "").lower()
                    if "page not found" not in body:
                        fetched.add(name)
                    logger.warning("OCP group '%s' not found (404), skipping", name)
                elif e.status in (401, 403):
                    logger.error("OCP group '%s' RBAC error (%d), skipping -- check ClusterRole", name, e.status)
                else:
                    logger.warning("OCP group '%s' fetch failed (%d), skipping", name, e.status)
                continue
            members = group_members.setdefault(name, set())
            group_unmapped = 0
            for username in group.get("users") or []:
                if "@" in username:
                    email = username.lower()
                elif self._email_domain:
                    email = f"{username}@{self._email_domain}".lower()
                else:
                    group_unmapped += 1
                    unmapped += 1
                    continue
                members.add(email)
                user_to_groups.setdefault(email, set()).add(name)
            if group_unmapped == 0:
                fetched.add(name)
        if unmapped:
            logger.warning(
                "Access sync: %d usernames could not be mapped to email "
                "(no @ and SLACK_ACCESS_EMAIL_DOMAIN is empty)", unmapped,
            )
        return group_members, user_to_groups, frozenset(fetched)

    async def _sync_loop(self):
        while True:
            await asyncio.sleep(min(10, self._sync_interval) if not self._healthy else self._sync_interval)
            await self._safe_sync()
