# Pre-Refactor Logic Inventory: VMER-2506 PR 2 (`repository.py`, `memory_repo.py`, `slack.py`)

This document captures all existing signatures, branches, side effects, and edge cases prior to refactoring in Step 2 (repository & memory mixin splits) and Step 5 (Slack intake extraction).

---

## 1. `src/iam/repository.py:45-63` (Moving to `src/iam/repo_team_reconcile.py`)

### `_ensure_team(pool: IAMDatabasePool, *, slug: str, name: str, idp_groups: Sequence[str] = ()) -> TeamRecord`
- Opens `pool.acquire()` and `conn.transaction()`.
- Executes `INSERT INTO teams (slug, name, idp_groups) VALUES ($1, $2, $3) ON CONFLICT (slug) DO NOTHING RETURNING *`.
- If `row is None`, falls back to `SELECT * FROM teams WHERE slug = $1`.
- If still `row is None`, raises `IAMNotFoundError(f"Team not found after ensure: {slug}")`.
- Idempotently inserts team workspace `INSERT INTO workspaces (id, scope, team_slug, name) VALUES ($1, 'team', $2, $3) ON CONFLICT (id) DO NOTHING` with `f"team:{slug}"`.
- Returns `repo_teams.row_to_team(row)`.

### `_list_teams(pool: IAMDatabasePool) -> list[TeamRecord]`
- Opens `pool.acquire()`, executes `SELECT * FROM teams ORDER BY slug ASC`.
- Maps each row via `repo_teams.row_to_team(r)`.

### `_get_team(pool: IAMDatabasePool, slug: str) -> TeamRecord | None`
- Opens `pool.acquire()`, executes `SELECT * FROM teams WHERE slug = $1`.
- Returns `repo_teams.row_to_team(row)` if `row is not None`, else `None`.

### `_list_team_members(pool: IAMDatabasePool, team_slug: str) -> list[TeamMemberRecord]`
- Opens `pool.acquire()`, executes `SELECT * FROM team_memberships WHERE team_slug = $1 ORDER BY user_email ASC`.
- Maps rows to `TeamMemberRecord(r["team_slug"], r["user_email"], r["role"], r["source"], r["granted_by"], r["created_at"])`.

---

## 2. `src/iam/memory_repo.py:66-92` (Moving to `src/iam/memory_onboarding_repo.py` `MemoryOnboardingMixin`)

### `create_join_request(self, *, team_slug: str, requester_email: str, requested_role: TeamRole = "member", message: str = "") -> JoinRequestRecord`
- Checks `requested_role in _JOIN_ROLES` (`viewer`, `member`, `maintainer`); else raises `AdminGuardrailError("Join request role must be viewer, member, or maintainer")`.
- Normalizes `requester_email` via `require_email`.
- Checks `team_slug in self._store.teams` and `norm in self._store.users`; else raises `IAMNotFoundError(f"Team or user not found: {team_slug}/{norm}")`.
- Checks duplicate pending join request (`r.team_slug == team_slug and r.requester_email == norm and r.status == "pending"`); if exists raises `DuplicatePendingRequestError("Pending join request already exists")`.
- Creates `JoinRequestRecord(self._store.next_id("jr"), team_slug, norm, requested_role, message, created_at=now_utc())`, stores in `self._store.join_requests[rec.id]`, returns `rec`.

### `list_join_requests(self, *, status: str = "pending", team_slugs: Sequence[str] | None = None) -> list[JoinRequestRecord]`
- Filters `self._store.join_requests.values()` by `r.status == status` and `(team_slugs is None or r.team_slug in team_slugs)`.

### `decide_join_request(self, *, request_id: str, approve: bool, actor_email: str, role: TeamRole | None = None) -> JoinRequestRecord`
- Normalizes `actor_email` via `require_email`; fetches `cur = self._store.join_requests.get(request_id)`.
- If `cur is None`, raises `IAMNotFoundError(f"Join request not found: {request_id}")`.
- If `cur.status != "pending"`, raises `AdminGuardrailError("Join request already decided")`.
- Computes `final_role = role or cur.requested_role`; if `final_role not in _JOIN_ROLES`, raises `AdminGuardrailError("Join request decision cannot grant team_admin")`.
- `st = "approved" if approve else "rejected"`; `upd = replace(cur, status=st, decided_by=actor, decided_at=now_utc())`.
- If `approve`: checks `ex = self._store.memberships.get((cur.team_slug, cur.requester_email))`, preserves higher existing `ROLE_RANK`, calls `validate_membership_change(action="upsert", ...)`, sets `source = "idp" if (ex and ex.source == "idp") else "join_request"`, writes `TeamMemberRecord`.
- Updates `self._store.join_requests[request_id] = upd`, appends audit `f"join_request_{st}"` on `"team_join_request"`, returns `upd`.

### `create_assistance_request(self, *, requester_email: str, message: str = "") -> AssistanceRequestRecord`
- Delegates to `self._store.create_assistance_request(requester_email=requester_email, message=message)`.

### `list_assistance_requests(self, *, status: str = "pending") -> list[AssistanceRequestRecord]`
- Filters `self._store.assistance_requests.values()` by `r.status == status`.

### `resolve_assistance_request(self, *, request_id: str, actor_email: str, assigned_team_slug: str | None = None, role: TeamRole = "member") -> AssistanceRequestRecord`
- Delegates to `self._store.resolve_assistance_request(...)`.

---

## 3. `src/channels/slack.py:604-927, 1201-1259` (Step 5 Extraction to `_ingest_{slash,mention,dm,modal}`)

### `handle_darwin_command` (`604-667`, `/darwin` slash command)
1. Calls `await ack()`.
2. Extracts `text = (body.get("text", "")).strip()`, `user_id = body.get("user_id", "")`, `channel_id = body.get("channel_id", "")`.
3. If `not text`: `await respond(text="Usage: `/darwin <describe the issue or task>`")` and return.
4. Checks `await self._gate_check(client, user_id)`; if False and `respond`, posts `:lock: You don't have access to Darwin. Contact the app maintainer to be added.` and returns.
5. Resolves `display_name = await self._resolve_display_name(client, user_id)` and `email = self._get_cached_email(user_id) or ""`.
6. Creates event via `self._blackboard.create_event(source="slack", service="general", reason=text, evidence=EventEvidence(..., domain="disorder", severity="info"), created_by_email=email or None, initial_turns=[ConversationTurn(turn=1, actor="user", action="message", thoughts=text, source="slack", user_name=display_name)], title=fallback_title(text), title_source="fallback")`.
7. Spawns `spawn_event_namer_task(self._blackboard, self._brain, event_id, text, "slack")` inside try/except.
8. Fetches `event_doc = await self._blackboard.get_event(event_id)`, builds `blocks = format_event_summary(event_doc) if event_doc else []`.
9. Posts `result = await client.chat_postMessage(channel=channel_id, text=f"Event `{event_id}` created: {text}", blocks=blocks)` -> `thread_ts = result["ts"]`.
10. Calls `await self._blackboard.update_event_slack_context(event_id, channel_id, thread_ts, user_id)` and `await self._blackboard.set_slack_mapping(channel_id, thread_ts, event_id)`.
11. Calls `await self._safe_react(client, channel_id, thread_ts, "ticket")`.

### `handle_app_mention` (`668-761`, `app_mention` event)
1. Ignores `event.get("bot_id") or event.get("subtype")`.
2. Extracts `channel = event.get("channel", "")`, `user_id = event["user"]`.
3. Runs `await self._gate_check(client, user_id)`; on failure posts ephemeral lock notice with `asyncio.wait_for(..., timeout=_SLACK_API_TIMEOUT)` and returns.
4. Strips leading `<@[A-Z0-9]+>\s*` mention prefix; returns if empty.
5. Resolves `thread_ts = event.get("thread_ts", event["ts"])` and `existing_event_id = await self._blackboard.get_event_by_slack_thread(channel, thread_ts)`.
6. If `existing_event_id` and `event_doc`:
   - If `event_doc.status == "closed"`: resolves `display_name`, calls `self._create_followup_event(...)`, reacts `"brain"`, returns.
   - Else (`status != "closed"`): resolves `display_name`, appends `ConversationTurn(turn=len(event_doc.conversation) + 1, ...)`, calls `self._brain.clear_waiting(existing_event_id)`, `await self._brain.resume_if_parked(existing_event_id)`, `self._brain.enqueue_for_processing(existing_event_id)`, reacts `"eyes"`, returns.
7. Otherwise (new event): resolves `display_name` and `email`, calls `self._blackboard.create_event(...)` with `slack_channel_id=channel`, `slack_thread_ts=thread_ts`, `slack_user_id=user_id`, spawns `spawn_event_namer_task`, calls `set_slack_mapping(channel, thread_ts, event_id)`, adds `event_id` to `self._quiet_events`, reacts `"brain"`.

### `on_dm_message` (`762-927`, `message` event for `im` / `_infra_channel`)
1. Ignores `bot_id` / `subtype` and messages starting with `<@[A-Z0-9]+>`.
2. Requires `channel_type == "im" or channel == self._infra_channel`.
3. Computes `thread_ts = event.get("thread_ts")`, `is_top_level_dm`: if `thread_ts is None`: requires `channel_type == "im"`, sets `thread_ts = event["ts"]`, `is_top_level_dm = True`.
4. Runs `await self._gate_check(client, user)`; on failure if `is_top_level_dm` posts lock DM and returns.
5. Looks up `event_id = await self._blackboard.get_event_by_slack_thread(channel, thread_ts)`.
6. If `not event_id and channel_type == "im"`: resolves `display_name`, `user_email`, `team_id`; sets `assistant_threads_setStatus("FRIDAY is thinking...")`; calls `create_event(...)` with atomic `slack_channel_id/slack_thread_ts/slack_user_id`; spawns `spawn_event_namer_task`; populates 5-key `self._dm_context[event_id] = {"channel": channel, "thread_ts": thread_ts, "user_id": user, "team_id": team_id, "_last_status_at": time.time()}`; calls `set_slack_mapping` and `assistant_threads_setTitle`; returns.
7. If `not event_id`: returns. Fetches `event_doc`; if missing returns.
8. Resolves `display_name` and `team_id`; self-heals `self._dm_context[event_id]` when `channel_type == "im" and event_id not in self._dm_context`.
9. If `event_doc.status == "closed"`: calls `_create_followup_event`, updates `_dm_context[new_event_id]` for `im`, sets title, reacts `"brain"`, returns.
10. Otherwise: appends user `ConversationTurn`. If `channel_type != "im"` (infra thread), reacts `"eyes"` and returns; else wakes Brain (`clear_waiting`, `resume_if_parked`, `enqueue_for_processing`), reacts `"eyes"`, and if `event_doc.slack_channel_id != channel`, posts redirect link DM to `#darwin-infra`.

### `handle_create_event_modal` (`1201-1259`, `darwin_create_event_modal` view submission)
1. Calls `await ack()`.
2. Checks `await self._gate_check(client, body["user"]["id"])`.
3. Reads `text = view["state"]["values"]["event_description"]["description_input"]["value"]`; returns if blank.
4. Resolves `display_name`, `email`; creates event via `create_event(...)` (`reason=text.strip()`, `title=fallback_title(text)`), spawns `spawn_event_namer_task`.
5. Fetches `event_doc`, formats blocks, posts DM via `client.chat_postMessage(channel=user_id, text=f"Event `{event_id}` created: {text.strip()[:100]}", blocks=blocks)`.
6. Reads `thread_ts = result["ts"]`, `dm_channel = result["channel"]`, calls `update_event_slack_context`, `set_slack_mapping`, and sets 5-key `self._dm_context[event_id]`.
