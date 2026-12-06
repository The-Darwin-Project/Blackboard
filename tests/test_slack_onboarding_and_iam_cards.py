# BlackBoard/tests/test_slack_onboarding_and_iam_cards.py
# @ai-rules:
# 1. [Purpose]: 4-layer ATDD specs for Slack onboarding modal, 3s trigger_id & 2.2s shielded ACK, _ingest_* replay, and async Slack IAM cards (T-13, T-14).
# 2. [Pattern]: Decorator-capturing AsyncMock SlackBolt harness + fakeredis (bytes & str) + InMemoryIAMRepository; imports PR 2 modules lazily.
# 3. [Constraint]: pytestmark enforces zero RuntimeWarnings; never touch production files.
"""ATDD specs for Slack Onboarding Modal, Native _ingest_* Replay, and Async IAM Admin Cards (T-13, T-14)."""
from __future__ import annotations

import asyncio, base64, hashlib, hmac, importlib, json, logging, time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import fakeredis.aioredis, pytest
from slack_sdk.errors import SlackApiError

from src import auth

pytestmark = pytest.mark.filterwarnings("error::RuntimeWarning")


def _make_slack_harness(blackboard, *, brain=None, email_by_uid: dict[str, str] | None = None):
    from src.channels.slack import SlackChannel

    captured: dict[str, object] = {}
    mock_app = MagicMock(client=AsyncMock())
    _reg = lambda kind: (lambda name: lambda fn: captured.__setitem__(f"{kind}:{name}", fn) or fn)
    mock_app.event, mock_app.command, mock_app.action, mock_app.view = _reg("event"), _reg("command"), _reg("action"), _reg("view")

    sc = SlackChannel.__new__(SlackChannel)
    sc._app, sc._app_token, sc._access_gate = mock_app, "xapp-test", None
    sc._infra_channel, sc._mr_fallback_channel, sc._blackboard = "C_INFRA", "C_MR", blackboard
    sc._brain = brain or MagicMock(clear_waiting=MagicMock(), resume_if_parked=AsyncMock(), enqueue_for_processing=MagicMock())
    sc._handler, sc._USER_CACHE_TTL = None, 3600
    sc._user_name_cache = {uid: (f"User {uid}", time.time()) for uid in (email_by_uid or {})}
    sc._user_email_cache = dict(email_by_uid or {})
    sc._thinking_msg, sc._quiet_events, sc._dm_context = {}, set(), {}
    sc._progress_ts, sc._progress_last_phrase, sc._progress_failed, sc._progress_locks = {}, {}, set(), {}
    sc._progress_enabled, sc._bg_tasks = False, set()
    sc._register_handlers()
    return sc, captured, mock_app.client


def _make_bb(redis):
    from src.models import EventDocument, EventEvidence, EventInput, EventStatus

    bb = AsyncMock()
    bb.redis, bb.EVENT_CLOSED, bb.EVENT_PREFIX = redis, "darwin:events:closed", "darwin:event:"
    for m, val in (("create_event", "evt-slack-1"), ("update_event_slack_context", None), ("set_slack_mapping", None), ("get_slack_mapping", None), ("get_event_by_slack_thread", None), ("get_active_events", []), ("append_turn", None)):
        setattr(bb, m, AsyncMock(return_value=val))
    bb.get_event = AsyncMock(return_value=EventDocument(id="evt-slack-1", event_id="evt-slack-1", source="slack", service="general", status=EventStatus.ACTIVE, created_by_email="ada@example.com", event=EventInput(reason="Test", evidence=EventEvidence(display_text="Test", source_type="slack", domain="disorder", severity="info"))))
    return bb


def _view_submission_body(user_id: str, nonce: str, *, display_name: str = "Ada Lovelace", github: str = "ada-gh", gitlab: str = "_ada_gl", teams: list[str] | None = None, default_view: str = "workspace", default_scope: str = "private", request_assistance: bool = False, assistance_message: str = "", gov_ack: bool = True) -> tuple[dict, dict]:
    values: dict[str, dict] = {
        "blk_display_name": {"inp_display_name": {"value": display_name}}, "blk_github": {"inp_github": {"value": github}},
        "blk_gitlab": {"inp_gitlab": {"value": gitlab}}, "blk_view": {"inp_view": {"selected_option": {"value": default_view}}},
        "blk_scope": {"inp_scope": {"selected_option": {"value": default_scope}}},
        "blk_assist": {"inp_assist": {"selected_options": [{"value": "yes"}] if request_assistance else []}},
        "blk_assist_msg": {"inp_assist_msg": {"value": assistance_message}},
        "blk_gov_ack": {"inp_gov_ack": {"selected_options": [{"value": "ack"}] if gov_ack else []}},
    }
    if teams is not None: values["blk_teams"] = {"inp_teams": {"selected_options": [{"value": t} for t in teams]}}
    view = {"private_metadata": nonce, "state": {"values": values}}
    return {"user": {"id": user_id}, "view": view}, view


class TestT13SlackOnboardingModalAndReplay:
    """Layer 1: T-13 — Slack modal schemas, timeouts, _FIELD_TO_BLOCK, _ingest_* replay, stash & L-1/L-4/H2/L9/M-3."""

    def test_t13_onboarding_blocks_schema_limits_scope_omission_and_prefill(self):
        from src.channels.onboarding_blocks import build_onboarding_cta_blocks, build_onboarding_modal
        from src.iam.records import TeamRecord

        m_empty = build_onboarding_modal(teams=[], private_metadata="tok1", is_platform_admin=False, default_view="workspace")
        assert len(m_empty["title"]["text"]) <= 24
        blocks_by_id = {b.get("block_id"): b for b in m_empty["blocks"]}
        assert "blk_teams" not in blocks_by_id and "global" not in [o["value"] for o in blocks_by_id["blk_scope"]["element"]["options"]]
        assert "when workspace scoping is active" in blocks_by_id["blk_scope"]["label"]["text"].lower()
        assert blocks_by_id["blk_view"]["element"]["initial_option"]["value"] == "workspace"

        many_teams = [TeamRecord(slug=f"t-{i}", name=("Team " + "X" * 90) + f"-{i}") for i in range(150)]
        m_admin = build_onboarding_modal(teams=many_teams, private_metadata="tok2", is_platform_admin=True, default_view="ops")
        admin_blocks = {b.get("block_id"): b for b in m_admin["blocks"]}
        opts = admin_blocks["blk_teams"]["element"]["options"]
        assert len(opts) <= 100 and all(len(o["text"]["text"]) <= 75 for o in opts)
        assert "global" in [o["value"] for o in admin_blocks["blk_scope"]["element"]["options"]]
        assert admin_blocks["blk_view"]["element"]["initial_option"]["value"] == "ops"
        assert any(el.get("action_id") == "darwin_open_onboarding" for b in build_onboarding_cta_blocks(nonce="signed-nonce") if b.get("type") == "actions" for el in b.get("elements", []))

    @pytest.mark.parametrize("kind,case,expected_err", [
        (k, c, err) for k in ("onb", "card") for c, err in (
            ("expired", "Token expired"), ("neg_ttl", "Token expired"), ("over_max_ttl", "Invalid token timestamp"),
            ("future_iat", "Invalid token timestamp"), ("tampered_sig", "Signature mismatch"),
            ("missing_keys", "Invalid token payload"), ("wrong_user", "Token user mismatch"),
        )
    ])
    def test_h2_signing_token_negative_matrix(self, kind, case, expected_err):
        from src.channels import slack_signing

        is_onb = kind == "onb"
        sign_fn = slack_signing.sign_onboarding_token if is_onb else slack_signing.sign_card_token
        verify_fn = slack_signing.verify_onboarding_token if is_onb else slack_signing.verify_card_token
        valid_p = {"u": "U1", "n": "n1"} if is_onb else {"k": "join", "id": "jr-1", "act": "member", "u": "U1"}
        max_ttl = 86400 if is_onb else 30 * 86400
        now_arg, exp_uid = None, None
        if case == "expired": tok = sign_fn(valid_p, ttl_sec=60); now_arg = time.time() + 120
        elif case == "neg_ttl": tok = sign_fn(valid_p, ttl_sec=-1)
        elif case == "over_max_ttl": tok = sign_fn(valid_p, ttl_sec=max_ttl + 1)
        elif case == "future_iat": tok = sign_fn(valid_p, ttl_sec=60); now_arg = time.time() - 600
        elif case == "tampered_sig": tok = sign_fn(valid_p, ttl_sec=60); tok = tok[:-1] + ("0" if tok[-1] != "0" else "1")
        elif case == "missing_keys": tok = sign_fn({"u": "U1"}, ttl_sec=60)
        else: tok = sign_fn(valid_p, ttl_sec=60); exp_uid = "U_OTHER"
        with pytest.raises(ValueError, match=expected_err): verify_fn(tok, expected_user_id=exp_uid, now=now_arg)

    @pytest.mark.asyncio
    async def test_l9_and_m3_writein_modal_user_binding_and_fail_closed_hmac(self, monkeypatch):
        from src.channels.approval_blocks import sign_writein_metadata, verify_writein_metadata

        bb = _make_bb(fakeredis.aioredis.FakeRedis(decode_responses=True))
        _, captured, client = _make_slack_harness(bb)
        view_fn, state = captured["view:darwin_approval_writein_modal"], {"values": {"writein_input_block": {"writein_input": {"value": "steer"}}}}
        for meta in (sign_writein_metadata({"e": "evt-1", "c": "C1", "th": "1", "m": "1", "a": "ap-1", "u": "U_OWNER"}), sign_writein_metadata({"e": "evt-1", "c": "C1", "th": "1", "m": "1", "a": "ap-1"})):
            ack = AsyncMock()
            await view_fn(ack, {"user": {"id": "U_OTHER"}, "view": {"private_metadata": meta, "state": state}}, client, AsyncMock())
            assert ack.await_args.kwargs.get("response_action") == "errors"

        for var in ("DARWIN_WRITEIN_HMAC_SECRET", "DARWIN_ONBOARDING_HMAC_SECRET", "SLACK_SIGNING_SECRET", "SLACK_BOT_TOKEN", "SLACK_APP_TOKEN", "DARWIN_ALLOW_EPHEMERAL_SLACK_HMAC"):
            monkeypatch.delenv(var, raising=False)
        with pytest.raises(RuntimeError): sign_writein_metadata({"e": "evt-1", "u": "U1"})
        with pytest.raises(RuntimeError): verify_writein_metadata("abc.def")
        await bb.redis.aclose()

    @pytest.mark.asyncio
    async def test_t13_off_mode_zero_io_missing_email_degraded_and_slow_list_teams_and_submit(self, monkeypatch):
        from src.channels import slack_onboarding, slack_signing
        from src.channels.approval_blocks import _WRITEIN_HMAC_KEY, build_writein_modal, verify_writein_metadata
        from src.channels.formatter import build_access_denied_home_view
        from src.channels.slack_stash import stash_pending_prompt
        from src.iam.cache import RedisAuthzCache
        from src.iam.memory_repo import InMemoryIAMRepository
        from src.iam.models import DuplicatePendingRequestError, IAMDatabaseUnavailableError
        from src.iam.reconciler import JITIdentityReconciler
        from src.iam.runtime import reset_iam_runtime, set_iam_runtime

        onb_key = slack_signing.derive_slack_hmac_key(slack_signing._ONBOARDING_TAG, slack_signing._ONBOARDING_ENVS)
        for verify_fn, key, payload in ((slack_signing.verify_onboarding_token, onb_key, {"u": "U1", "n": "n1"}), (verify_writein_metadata, _WRITEIN_HMAC_KEY, {"e": "evt-1"})):
            with pytest.raises(ValueError): verify_fn("eyJwIjp7fX0=.\u00f1")
            b64 = base64.b64encode(json.dumps({"p": payload, "t": int(time.time()) + 600, "ttl": 60}).encode()).decode()
            with pytest.raises(ValueError): verify_fn(f"{b64}.{hmac.new(key, b64.encode('ascii'), hashlib.sha256).hexdigest()}")

        monkeypatch.setattr(auth, "DEX_ENABLED", True); monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        monkeypatch.setenv("IAM_ENABLED", "true"); monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "false")
        repo = InMemoryIAMRepository()
        await repo.upsert_jit_user(email="admin@example.com", display_name="Admin", full_name="Admin", is_platform_admin=True, is_platform_admin_source="bootstrap")
        await repo.create_team(slug="cnv-qe", name="CNV QE", actor_email="admin@example.com")
        assert verify_writein_metadata(build_writein_modal("evt-1", "C1", "1.1", "1.2", "ap-1", user_id="U_WI")["private_metadata"])["u"] == "U_WI"

        for decode_responses in (True, False):
            redis = fakeredis.aioredis.FakeRedis(decode_responses=decode_responses)
            pool = SimpleNamespace(is_healthy=True, health_snapshot=lambda: {"healthy": True})
            set_iam_runtime(pool=pool, repo=repo, cache=RedisAuthzCache(redis, JITIdentityReconciler(repo), pool=pool, ttl_s=60, micro_ttl_s=5.0))
            sc, _, client = _make_slack_harness(_make_bb(redis), email_by_uid={"U_ONB": "ada@example.com", "U_NOEMAIL": ""})
            sc._maintainer_roles = lambda _e: []
            try:
                with monkeypatch.context() as mp:
                    spy = AsyncMock(side_effect=AssertionError("Off-mode must not invoke resolve_principal_from_user"))
                    mp.setattr("src.iam.authz_identity.resolve_principal_from_user", spy)
                    assert await slack_onboarding.admit_slack_user(sc, client, "U_ONB", "D_ONB") is True
                    assert await sc._authorize_plan_decision(client, event_id="evt-slack-1", user="U_ONB", channel="D_ONB", thread_ts="1.1", verb="approve") is not None
                    assert spy.await_count == 0
            finally:
                await redis.aclose(); reset_iam_runtime()

        monkeypatch.setattr(auth, "DEX_ENABLED", True); monkeypatch.setenv("IAM_ENABLED", "true"); monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true")
        redis = fakeredis.aioredis.FakeRedis(decode_responses=False)
        pool = SimpleNamespace(is_healthy=True, health_snapshot=lambda: {"healthy": True})
        set_iam_runtime(pool=pool, repo=repo, cache=RedisAuthzCache(redis, JITIdentityReconciler(repo), pool=pool, ttl_s=60, micro_ttl_s=5.0))
        bb = _make_bb(redis)
        sc, captured, client = _make_slack_harness(bb, email_by_uid={"U_ADA": "ada@example.com", "U_NOEMAIL": "", "U_UNMAPPED": "unmapped@example.com"})
        sc._brain.list_connected_agents = AsyncMock(return_value=[])
        client.users_info = AsyncMock(return_value={"user": {"profile": {}}})
        client.views_open, client.views_publish, client.chat_postEphemeral = AsyncMock(), AsyncMock(), AsyncMock()
        client.chat_postMessage = AsyncMock(return_value={"channel": "D_ADA", "ts": "100.1"})

        try:
            await captured["event:message"]({"user": "U_UNMAPPED", "channel": "C_INFRA", "channel_type": "channel", "thread_ts": "100.1", "ts": "100.2", "text": "reply"}, client)
            assert await redis.keys("darwin:iam:stash:*") == [] and await repo.fetch_principal("unmapped@example.com") is None
            assert client.chat_postMessage.await_count == 0 and client.chat_postEphemeral.await_count == 0

            assert await slack_onboarding.admit_slack_user(sc, client, "U_NOEMAIL", "C1") is False
            assert "users:read.email" in str(client.chat_postEphemeral.await_args_list[-1]) or "users:read.email" in str(client.chat_postMessage.await_args_list[-1])
            await sc._publish_home_tab(client, "U_NOEMAIL")
            assert client.views_publish.await_args.kwargs["view"] == build_access_denied_home_view()

            orig_get = redis.get; redis.get = AsyncMock(side_effect=RuntimeError("redis down"))
            await sc._publish_home_tab(client, "U_ADA")
            assert "darwin_open_onboarding" in str(client.views_publish.await_args.kwargs["view"])
            redis.get = orig_get

            orig_list_teams = repo.list_teams
            async def _slow_list_teams(): await asyncio.sleep(3.0); return await orig_list_teams()
            repo.list_teams = _slow_list_teams
            t0 = time.monotonic()
            await captured["command:/darwin"](AsyncMock(), {"text": "investigate pod crash", "user_id": "U_ADA", "channel_id": "C_PRIV", "trigger_id": "trig-1"}, client, AsyncMock())
            assert (time.monotonic() - t0) < 1.6 and client.views_open.await_count == 1

            t_open0 = time.monotonic()
            await captured["action:darwin_open_onboarding"](AsyncMock(), {"user": {"id": "U_ADA"}, "channel": {"id": "C_PRIV"}, "trigger_id": "trig-2", "actions": [{"value": ""}]}, client, AsyncMock())
            assert (time.monotonic() - t_open0) < 1.6 and client.views_open.await_count == 2
            client.views_open = AsyncMock(side_effect=SlackApiError("expired_trigger_id", {"ok": False, "error": "expired_trigger_id"}))
            await captured["action:darwin_open_onboarding"](AsyncMock(), {"user": {"id": "U_ADA"}, "channel": {"id": "C_PRIV"}, "trigger_id": "trig-exp", "actions": [{"value": ""}]}, client)
            assert "darwin_open_onboarding" in str(client.chat_postEphemeral.await_args_list[-1])
            client.views_open, repo.list_teams = AsyncMock(), orig_list_teams

            signed_nonce = slack_signing.sign_onboarding_token({"u": "U_ADA", "n": (await stash_pending_prompt(redis, user_id="U_ADA", payload={"kind": "slash", "text": "investigate pod crash", "channel_id": "C_PRIV"}))})
            view_handler = captured["view:darwin_onboarding_modal"]
            for bad_kwargs, expected_block in (({"display_name": "<bad>"}, "blk_display_name"), ({"github": "-bad--gh"}, "blk_github"), ({"gitlab": "bad..gl"}, "blk_gitlab"), ({"gov_ack": False}, "blk_gov_ack"), ({"default_scope": "global"}, "blk_scope"), ({"teams": ["nonexistent"]}, "blk_teams")):
                ack_mock = AsyncMock(); b, v = _view_submission_body("U_ADA", signed_nonce, **bad_kwargs)
                await view_handler(ack_mock, b, client, v)
                assert ack_mock.await_args.kwargs.get("response_action") == "errors" and expected_block in ack_mock.await_args.kwargs.get("errors", {})

            with monkeypatch.context() as mp:
                mp.setattr(slack_onboarding, "submit_user_onboarding", AsyncMock(side_effect=DuplicatePendingRequestError("Max 10 pending")))
                ack_409 = AsyncMock(); b409, v409 = _view_submission_body("U_ADA", signed_nonce, teams=["cnv-qe"])
                await view_handler(ack_409, b409, client, v409)
                assert "blk_teams" in ack_409.await_args.kwargs.get("errors", {})

            async def _not_in_channel_then_dm(**kw):
                if kw.get("channel") == "C_PRIV": raise SlackApiError("not_in_channel", {"ok": False, "error": "not_in_channel"})
                return {"ok": True, "channel": "D_ADA", "ts": "200.1"}
            client.chat_postMessage = AsyncMock(side_effect=_not_in_channel_then_dm); client.views_publish.reset_mock()
            ack_fast = AsyncMock(); b_ok, v_ok = _view_submission_body("U_ADA", signed_nonce, github="Ada-GH", gitlab="ada_gl", teams=["cnv-qe"])
            t_ack0 = time.monotonic()
            await asyncio.gather(view_handler(ack_fast, b_ok, client, v_ok), view_handler(AsyncMock(), b_ok, client, v_ok))
            assert (time.monotonic() - t_ack0) < 0.5
            ack_fast.assert_awaited_once_with(); await sc.stop()
            assert bb.create_event.await_count == 1 and set(sc._dm_context["evt-slack-1"].keys()) == {"channel", "thread_ts", "user_id", "team_id", "_last_status_at"} and client.views_publish.await_count >= 1
            await sc.broadcast_handler({"type": "brain_thinking", "event_id": "evt-slack-1", "thoughts": "Thinking..."})

            orig_resolve = sc._resolve_slack_principal
            async def _slow_resolve(cl, uid): await asyncio.sleep(2.0); return await orig_resolve(cl, uid)
            sc._resolve_slack_principal = _slow_resolve; client.views_open.reset_mock()
            assert await slack_onboarding.admit_slack_user(sc, client, "U_ADA", "D_ADA", kind="slash", text="slow", trigger_id="trig-slow") is False
            assert client.views_open.await_count == 0 and "darwin_open_onboarding" in str(client.chat_postMessage.await_args_list[-1])
            sc._resolve_slack_principal = orig_resolve
            p_ada = await repo.fetch_principal("ada@example.com")
            assert p_ada is not None and p_ada.github_username == "Ada-GH" and p_ada.gitlab_username == "ada_gl"

            n_mention = await stash_pending_prompt(redis, user_id="U_ADA", payload={"kind": "mention", "text": "check pod", "channel_id": "C_PUB", "thread_ts": "10.1", "event_ts": "10.1"})
            await captured["action:darwin_open_onboarding"](AsyncMock(), {"user": {"id": "U_ADA"}, "channel": {"id": "C_PUB"}, "actions": [{"value": slack_signing.sign_onboarding_token({"u": "U_ADA", "n": n_mention})}]}, client, AsyncMock())
            await sc.stop(); assert bb.create_event.await_count == 2
            n_dm = await stash_pending_prompt(redis, user_id="U_ADA", payload={"kind": "dm", "text": "dm prompt", "channel_id": "D_ADA", "channel_type": "im", "thread_ts": "20.1", "event_ts": "20.1"})
            await sc.replay_stashed_prompt(n_dm, "U_ADA", client=client); assert bb.create_event.await_count == 3

            await sc.replay_stashed_prompt("missing-nonce", "U_ADA", client=client)
            assert "expired" in str(client.chat_postMessage.await_args_list[-1]).lower()
            n_err = await stash_pending_prompt(redis, user_id="U_ADA", payload={"kind": "dm", "text": "fail", "channel_id": "D_ADA", "channel_type": "im"})
            orig_create = bb.create_event; bb.create_event = AsyncMock(side_effect=RuntimeError("redis://:s3cr3t@h:6379"))
            await sc.replay_stashed_prompt(n_err, "U_ADA", client=client)
            assert "replaying your prompt failed" in str(client.chat_postMessage.await_args_list[-1]).lower() and "s3cr3t" not in str(client.chat_postMessage.await_args_list[-1])
            bb.create_event = orig_create

            n_slow = await stash_pending_prompt(redis, user_id="U_SLOW", payload={"kind": "modal", "text": "slow modal prompt", "channel_id": "U_SLOW", "channel_type": "im"})
            sc._user_email_cache["U_SLOW"] = "slow@example.com"; orig_complete = repo.complete_onboarding
            async def _slow_complete(**kw): await asyncio.sleep(3.0); return await orig_complete(**kw)
            repo.complete_onboarding = _slow_complete
            b_slow, v_slow = _view_submission_body("U_SLOW", slack_signing.sign_onboarding_token({"u": "U_SLOW", "n": n_slow}))
            ack_slow = AsyncMock(); t_s0 = time.monotonic(); await view_handler(ack_slow, b_slow, client, v_slow)
            assert 2.0 <= (time.monotonic() - t_s0) <= 2.5
            ack_slow.assert_awaited_once_with(); await sc.stop(); assert bb.create_event.await_count == 4

            for exc in (IAMDatabaseUnavailableError("db down"), RuntimeError("redis://:s3cr3t@h:6379")):
                async def _slow_fail(**kw): await asyncio.sleep(2.4); raise exc
                repo.complete_onboarding = _slow_fail
                b_f, v_f = _view_submission_body("U_SLOW2", slack_signing.sign_onboarding_token({"u": "U_SLOW2", "n": "nf"}))
                sc._user_email_cache["U_SLOW2"] = "slow2@example.com"
                await view_handler(AsyncMock(), b_f, client, v_f); await sc.stop()
                last_msg = str(client.chat_postMessage.await_args_list[-1])
                assert "darwin_open_onboarding" in last_msg and "s3cr3t" not in last_msg
            repo.complete_onboarding = orig_complete; await sc.stop()
        finally:
            await redis.aclose(); reset_iam_runtime()

    @pytest.mark.asyncio
    async def test_m2_m5_l1_l4_stash_failure_claim_recovery_ephemeral_and_email_ttl(self, monkeypatch):
        from src.channels import slack_onboarding, slack_signing
        from src.channels.slack_stash import claim_stash, stash_pending_prompt
        from src.iam.cache import RedisAuthzCache
        from src.iam.memory_repo import InMemoryIAMRepository
        from src.iam.reconciler import JITIdentityReconciler
        from src.iam.runtime import reset_iam_runtime, set_iam_runtime

        monkeypatch.setattr(auth, "DEX_ENABLED", True); monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        monkeypatch.setenv("IAM_ENABLED", "true"); monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true")
        redis, repo = fakeredis.aioredis.FakeRedis(decode_responses=True), InMemoryIAMRepository()
        pool = SimpleNamespace(is_healthy=True, health_snapshot=lambda: {"healthy": True})
        set_iam_runtime(pool=pool, repo=repo, cache=RedisAuthzCache(redis, JITIdentityReconciler(repo), pool=pool, ttl_s=60, micro_ttl_s=5.0))
        bb = _make_bb(redis)
        sc, captured, client = _make_slack_harness(bb, email_by_uid={"U_SF": "sf@example.com", "U_REP": "rep@example.com"})
        client.chat_postEphemeral, client.chat_postMessage, client.views_publish = AsyncMock(), AsyncMock(), AsyncMock()

        try:
            orig_set = redis.set; redis.set = AsyncMock(side_effect=RuntimeError("redis set boom"))
            assert await slack_onboarding.admit_slack_user(sc, client, "U_SF", "D_SF", kind="dm", text="lost prompt") is False
            cta_kw = client.chat_postMessage.await_args.kwargs
            assert "could not be saved" in cta_kw["text"] and "re-send" in cta_kw["text"]
            cta_tok = cta_kw["blocks"][1]["elements"][0]["value"]
            assert slack_signing.verify_onboarding_token(cta_tok)["f"] == 1
            redis.set = orig_set

            b_sf, v_sf = _view_submission_body("U_SF", cta_tok)
            client.chat_postMessage.reset_mock(); await captured["view:darwin_onboarding_modal"](AsyncMock(), b_sf, client, v_sf); await sc.stop()
            sf_msg = client.chat_postMessage.await_args.kwargs["text"]
            assert "could not be saved — please re-send it" in sf_msg and sf_msg != ":white_check_mark: Onboarding complete!"

            assert await slack_onboarding.admit_slack_user(sc, client, "U_REP", "D_REP", kind="dm", text="first") is False
            client.chat_postMessage.reset_mock()
            assert await slack_onboarding.admit_slack_user(sc, client, "U_REP", "D_REP", kind="dm", text="second") is False
            assert "replaced your earlier pending prompt" in client.chat_postMessage.await_args.kwargs["text"]

            n_own = await stash_pending_prompt(redis, user_id="U_OWNER", payload={"kind": "dm", "text": "mine", "channel_id": "D1"})
            assert await claim_stash(redis, n_own, user_id="U_INTRUDER") == ("forbidden", None) and await redis.get(f"darwin:iam:stash_claim:{n_own}") is None
            st, pl = await claim_stash(redis, n_own, user_id="U_OWNER")
            assert st == "claimed" and pl is not None and pl["text"] == "mine"

            n_err2 = await stash_pending_prompt(redis, user_id="U_ERR2", payload={"kind": "dm", "text": "err", "channel_id": "D2"})
            orig_get2 = redis.get; redis.get = AsyncMock(side_effect=RuntimeError("get boom"))
            with pytest.raises(RuntimeError, match="get boom"): await claim_stash(redis, n_err2, user_id="U_ERR2")
            assert await orig_get2(f"darwin:iam:stash_claim:{n_err2}") is None
            client.chat_postMessage.reset_mock(); await sc.replay_stashed_prompt(n_err2, "U_ERR2", client=client)
            assert "re-send" in client.chat_postMessage.await_args.kwargs["text"].lower()
            redis.get = orig_get2

            bb.redis = None; client.chat_postMessage.reset_mock()
            await sc.replay_stashed_prompt("non-empty-nonce", "U_ERR2", client=client)
            assert "re-send" in client.chat_postMessage.await_args.kwargs["text"].lower()
            bb.redis = redis

            client.chat_postEphemeral = AsyncMock(side_effect=RuntimeError("channel_not_found")); client.chat_postMessage.reset_mock()
            await sc._post_onboarding_notice(client, "U_L1", "Notice", channel_id="C_PUB", thread_ts="10.1")
            dm_kw = client.chat_postMessage.await_args.kwargs
            assert dm_kw["channel"] == "U_L1" and "thread_ts" not in dm_kw

            sc._user_name_cache.pop("U_L4", None); sc._user_email_cache["U_L4"] = "old@example.com"; sc._user_email_ts = {"U_L4": time.time()}
            client.users_info = AsyncMock(return_value={"user": {"real_name": "L4 User", "profile": {"display_name": "L4", "email": ""}}})
            await sc._resolve_display_name(client, "U_L4")
            assert sc._get_cached_email("U_L4") == ""
            sc._user_email_ts["U_L4"] = time.time() - (sc._USER_CACHE_TTL + 5)
            assert sc._get_cached_email("U_L4") is None
        finally:
            await redis.aclose(); reset_iam_runtime()


class TestT14SlackIamNotifierAndCardFreezing:
    """Layer 1: T-14 — bg fan-out, 60s NX cooldown, escaped unredacted identities, post-reload t+15d freeze, prod secret guard."""

    @pytest.mark.asyncio
    async def test_t14_notifier_fanout_cooldown_escape_reload_freeze_and_prod_secret(self, monkeypatch, caplog):
        from src.channels import slack_signing
        from src.channels.slack_iam_blocks import _identity_line, build_join_request_card_blocks, format_frozen_join_card_blocks
        from src.channels.slack_iam_notifier import SlackIamNotifier
        from src.iam.cache import RedisAuthzCache
        from src.iam.memory_repo import InMemoryIAMRepository
        from src.iam.onboarding_models import OnboardingInput
        from src.iam.reconciler import JITIdentityReconciler
        from src.iam.records import AssistanceRequestRecord, JoinRequestRecord, UserRecord
        from src.iam.runtime import reset_iam_runtime, set_iam_runtime

        for var in ("DARWIN_ONBOARDING_HMAC_SECRET", "SLACK_SIGNING_SECRET", "SLACK_BOT_TOKEN", "SLACK_APP_TOKEN", "DARWIN_ALLOW_EPHEMERAL_SLACK_HMAC", "PYTEST_CURRENT_TEST"):
            monkeypatch.delenv(var, raising=False)
        with pytest.raises(RuntimeError): slack_signing.sign_card_token({"k": "join", "id": "jr-1", "act": "member", "u": "U1"})
        monkeypatch.setenv("SLACK_SIGNING_SECRET", "prod-signing-secret-v1")

        assert _identity_line("bob@example.com", "*Alice* (admin@example.com) <!channel>") == "*Alice [admin@example.com] &lt;!channel&gt;* (bob@example.com)"
        assert _identity_line("bob@example.com", "_~`*") == "*bob@example.com*"

        jr = JoinRequestRecord(id="jr-1", team_slug="cnv-qe", requester_email="ada@example.com", requested_role="member", message="<!channel> <https://evil|x>")
        txt = str(build_join_request_card_blocks(jr, requester_display_name="<!channel> Ada", token_fn=lambda act: f"tok-{act}"))
        assert "ada@example.com" in txt and "&lt;!channel&gt; Ada" in txt and "<!channel>" not in txt
        frozen_txt = str(format_frozen_join_card_blocks(jr, actor_email="pa@example.com", requester_display_name="<!channel> Ada"))
        assert "ada@example.com" in frozen_txt and "&lt;!channel&gt; Ada" in frozen_txt and "pa@example.com" in frozen_txt

        redis, mock_client = fakeredis.aioredis.FakeRedis(decode_responses=True), AsyncMock()
        mock_client.users_lookupByEmail = AsyncMock(side_effect=lambda email: {"admin1@example.com": {"user": {"id": "U_A1"}}, "admin2@example.com": {"user": {"id": "U_A2"}}, "pa@example.com": {"user": {"id": "U_PA"}}}[email])
        mock_client.conversations_open = AsyncMock(side_effect=lambda users: {"U_A1": {"channel": {"id": "D111"}}, "U_A2": {"channel": {"id": "D222"}}, "U_PA": {"channel": {"id": "D333"}}}[users])
        post_counter = 0
        async def _post_dm(**kw): nonlocal post_counter; post_counter += 1; return {"channel": kw["channel"], "ts": f"100.{post_counter}"}
        mock_client.chat_postMessage, mock_client.chat_update = AsyncMock(side_effect=_post_dm), AsyncMock()
        notifier = SlackIamNotifier(MagicMock(_app=MagicMock(client=mock_client)), redis)

        mock_client.chat_postMessage = AsyncMock(side_effect=RuntimeError("slack down"))
        jr_cd = JoinRequestRecord(id="jr-cd", team_slug="cnv-qe", requester_email="cd@example.com", requested_role="member")
        await notifier.notify_join_request_created(jr_cd, ["admin1@example.com"], requester_display_name="CD"); await notifier.close()
        assert await redis.get("darwin:iam:notify_cd:join:cd@example.com:cnv-qe") is None
        mock_client.chat_postMessage = AsyncMock(side_effect=_post_dm)
        await notifier.notify_join_request_created(jr_cd, ["admin1@example.com"], requester_display_name="CD"); await notifier.close()
        assert mock_client.chat_postMessage.await_count == 1

        async def _bg_fail(): raise RuntimeError("bg boom")
        with caplog.at_level(logging.WARNING): notifier._spawn(_bg_fail()); await notifier.close()
        assert "IAM notifier task failed" in caplog.text

        mock_client.chat_postMessage.reset_mock()
        await notifier.notify_join_request_created(jr, ["admin1@example.com", "admin2@example.com"], requester_display_name="<!channel> Ada")
        await notifier.notify_join_request_created(jr, ["admin1@example.com", "admin2@example.com"], requester_display_name="<!channel> Ada")
        await notifier.close(); assert mock_client.chat_postMessage.await_count == 2

        jr_decided = JoinRequestRecord(id="jr-1", team_slug="cnv-qe", requester_email="ada@example.com", requested_role="member", status="approved", decided_by="pa@example.com")
        await notifier.notify_join_request_decided(jr_decided); await notifier.close()
        assert mock_client.chat_update.await_count == 2 and all("&lt;!channel&gt; Ada" in str(c.kwargs["blocks"]) for c in mock_client.chat_update.await_args_list)

        tok_u2 = slack_signing.sign_card_token({"k": "join", "id": "jr-1", "act": "reject", "u": "U_A2"})
        reloaded = importlib.reload(slack_signing)
        verified = reloaded.verify_card_token(tok_u2, now=time.time() + 15 * 86400)
        assert verified["id"] == "jr-1" and verified["u"] == "U_A2"

        await redis.delete("darwin:iam:cards:join:jr-1")
        repo = InMemoryIAMRepository()
        await repo.upsert_jit_user(email="admin2@example.com", display_name="Admin2", full_name="Admin2", is_platform_admin=True, is_platform_admin_source="manual")
        await repo.complete_onboarding(email="admin2@example.com", data=OnboardingInput(display_name="Admin2", ai_governance_ack=True))
        await repo.upsert_jit_user(email="ta@example.com", display_name="TA", full_name="TA")
        await repo.complete_onboarding(email="ta@example.com", data=OnboardingInput(display_name="TA", ai_governance_ack=True))
        await repo.create_team(slug="cnv-qe", name="CNV QE", actor_email="system")
        await repo.upsert_membership(team_slug="cnv-qe", user_email="ta@example.com", role="team_admin", source="manual", actor_email="system")
        repo._store.users["ada@example.com"] = UserRecord(email="ada@example.com", display_name="<!channel> Ada", full_name="Ada")
        repo._store.join_requests["jr-1"] = jr_decided
        repo._store.assistance_requests["ar-1"] = AssistanceRequestRecord(id="ar-1", requester_email="ada@example.com", message="help")

        pool = SimpleNamespace(is_healthy=True, health_snapshot=lambda: {"healthy": True})
        set_iam_runtime(pool=pool, repo=repo, cache=RedisAuthzCache(redis, JITIdentityReconciler(repo), pool=pool, ttl_s=60, micro_ttl_s=5.0), notifier=notifier)
        monkeypatch.setenv("IAM_ENABLED", "true"); monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true"); monkeypatch.setattr(auth, "DEX_ENABLED", True)

        from src.channels.slack_iam_actions import register_iam_action_handlers
        sc, cap, _ = _make_slack_harness(_make_bb(redis), email_by_uid={"U_A2": "admin2@example.com", "U_TA": "ta@example.com"})
        register_iam_action_handlers(sc._app, sc)
        assist_tok = reloaded.sign_card_token({"k": "assist", "id": "ar-1", "act": "resolve", "u": "U_TA"})
        try:
            mock_client.chat_update.reset_mock()
            await cap["action:darwin_iam_join_reject"](AsyncMock(), {"user": {"id": "U_A2"}, "channel": {"id": "D222"}, "message": {"ts": "100.2"}, "actions": [{"value": tok_u2}]}, mock_client)
            assert mock_client.chat_update.await_count == 1
            upd_txt = str(mock_client.chat_update.await_args.kwargs["blocks"])
            assert "approved" in upd_txt and "pa@example.com" in upd_txt and "admin2@example.com" not in upd_txt and "&lt;!channel&gt; Ada" in upd_txt

            await cap["action:darwin_iam_assist_resolve"](AsyncMock(), {"user": {"id": "U_TA"}, "channel": {"id": "D333"}, "message": {"ts": "300.1"}, "actions": [{"value": assist_tok}]}, mock_client)
            assert ":no_entry_sign:" in str(mock_client.chat_postEphemeral.await_args_list[-1]) and (await repo.get_assistance_request("ar-1")).status == "pending"

            entered_fan, release_fan = asyncio.Event(), asyncio.Event()
            async def _racy_post(**kw): nonlocal post_counter; entered_fan.set(); await release_fan.wait(); post_counter += 1; return {"channel": kw["channel"], "ts": f"200.{post_counter}"}
            mock_client.chat_postMessage = AsyncMock(side_effect=_racy_post); mock_client.chat_update.reset_mock()
            jr_race = JoinRequestRecord(id="jr-race", team_slug="cnv-qe", requester_email="ada-race@example.com", requested_role="member")
            await notifier.notify_join_request_created(jr_race, ["admin1@example.com", "admin2@example.com"], requester_display_name="<!channel> Ada")
            await entered_fan.wait()
            await notifier.notify_join_request_decided(JoinRequestRecord(id="jr-race", team_slug="cnv-qe", requester_email="ada-race@example.com", requested_role="member", status="approved", decided_by="pa@example.com"))
            await asyncio.sleep(0.05); release_fan.set(); await notifier.close()
            assert {c.kwargs["channel"] for c in mock_client.chat_update.await_args_list} == {"D111", "D222"}
        finally:
            await notifier.close(); await redis.aclose(); reset_iam_runtime()
