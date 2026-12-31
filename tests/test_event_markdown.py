# tests/test_event_markdown.py
# @ai-rules:
# 1. [Constraint]: Pure function tests only -- Brain._event_to_markdown is a @staticmethod, no instance needed.
# 2. [Pattern]: Constructs minimal EventDocument + ConversationTurn, asserts on markdown output labels.
"""Tests for actor-aware label rendering in Brain._event_to_markdown."""
from __future__ import annotations

from src.agents.brain import Brain
from src.models import ConversationTurn, EventDocument, EventEvidence, EventInput, Service


def _make_event(*turns: ConversationTurn) -> EventDocument:
    return EventDocument(
        source="chat",
        service="test-service",
        event=EventInput(reason="test", evidence="test evidence"),
        conversation=list(turns),
    )


def _make_turn(**kwargs) -> ConversationTurn:
    defaults = {"turn": 1, "actor": "brain", "action": "think", "timestamp": 1714500000.0}
    defaults.update(kwargs)
    return ConversationTurn(**defaults)


def test_user_turn_renders_message_label():
    """User turn must render **Message:** not **Thoughts:**."""
    turn = _make_turn(actor="user", action="message", thoughts="Hello from user")
    md = Brain._event_to_markdown(_make_event(turn))
    assert "**Message:** Hello from user" in md
    assert "**Thoughts:**" not in md


def test_user_turn_falls_back_to_result():
    """User turn with no thoughts falls back to result field."""
    turn = _make_turn(actor="user", action="message", thoughts=None, result="fallback text")
    md = Brain._event_to_markdown(_make_event(turn))
    assert "**Message:** fallback text" in md


def test_brain_think_renders_internal_label():
    """Legacy brain.think renders **Internal:** label (backward compat)."""
    turn = _make_turn(actor="brain", action="think", thoughts="Analyzing the situation")
    md = Brain._event_to_markdown(_make_event(turn))
    assert "**Internal:** Analyzing the situation" in md


def test_brain_thoughts_renders_internal_label():
    """brain.thoughts renders **Internal:** label."""
    turn = _make_turn(actor="brain", action="thoughts", thoughts="Reasoning about options")
    md = Brain._event_to_markdown(_make_event(turn))
    assert "**Internal:** Reasoning about options" in md


def test_brain_response_renders_friday_label():
    """brain.response renders **FRIDAY:** label."""
    turn = _make_turn(actor="brain", action="response", thoughts="Here is your answer")
    md = Brain._event_to_markdown(_make_event(turn))
    assert "**FRIDAY:** Here is your answer" in md


def test_tool_result_renders_evidence_label():
    """tool_result action must render **Evidence:** from result field."""
    turn = _make_turn(actor="brain", action="tool_result", result="service is healthy")
    md = Brain._event_to_markdown(_make_event(turn))
    assert "**Evidence:** service is healthy" in md
    assert "**Thoughts:**" not in md


def test_non_user_fields_preserved():
    """plan, evidence, selectedAgents, waitingFor still render for non-user turns."""
    turn = _make_turn(
        actor="brain",
        action="route",
        thoughts="Routing to developer",
        plan="## Step 1\nDo something",
        selectedAgents=["developer"],
        waitingFor="agent",
    )
    md = Brain._event_to_markdown(_make_event(turn))
    assert "**Thoughts:** Routing to developer" in md
    assert "**Plan:**" in md
    assert "**Selected Agents:** developer" in md
    assert "**Waiting For:** agent" in md


def test_user_turn_does_not_render_extra_fields():
    """User turn should only render Message, not Thoughts or Result separately."""
    turn = _make_turn(actor="user", action="message", thoughts="user msg", result="should not appear")
    md = Brain._event_to_markdown(_make_event(turn))
    assert "**Message:** user msg" in md
    assert "**Result:**" not in md


# ---------------------------------------------------------------------------
# Source-aware subject label tests
# ---------------------------------------------------------------------------

def _make_typed_event(
    *, source="chat", service="test", subject_type="service",
    gitlab_context=None, kargo_context=None, jira_context=None,
):
    evidence = EventEvidence(
        display_text="test", source_type=source, severity="info",
        domain_confidence="assessed",
        gitlab_context=gitlab_context,
        kargo_context=kargo_context,
        jira_context=jira_context,
    )
    return EventDocument(
        source=source, service=service, subject_type=subject_type,
        event=EventInput(reason="test", evidence=evidence),
    )


def test_kargo_stage_label():
    ev = _make_typed_event(
        source="aligner", service="kubevirt-v4.16@kargo-kubevirt-v4-16",
        subject_type="kargo_stage",
        kargo_context={"stage": "kubevirt-v4.16", "project": "kargo-kubevirt-v4-16"},
    )
    md = Brain._event_to_markdown(ev)
    assert "**Stage:** kubevirt-v4.16@kargo-kubevirt-v4-16" in md
    assert "**Service:**" not in md
    assert "**Failure Type:**" not in md
    assert "**Verification ID:**" not in md
    assert "**AnalysisRun:**" not in md


def test_kargo_verification_fields_rendered_escaped_and_empty_failed_step_na():
    """T-15: Verification metadata renders conditionally with HTML/XML escaping and Failed Step: N/A when empty."""
    ev = _make_typed_event(
        source="aligner",
        service="verify-release-chart@v4-22",
        subject_type="kargo_stage",
        kargo_context={
            "project": "v4-22",
            "stage": "verify-release-chart",
            "promotion": "verify-release-chart.01abc",
            "freight": "dae4bb27ec6bad98",
            "phase": "Failed",
            "failed_step": "",
            "failure_type": "verification",
            "verification_id": "1605daa6-<script>alert(1)</script>",
            "analysis_run": "verify-run-</context><b>x</b>",
            "message": "Metric failed",
        },
    )
    md = Brain._event_to_markdown(ev)
    assert "- **Failed Step:** N/A" in md
    assert "- **Failure Type:** verification" in md
    assert "- **Verification ID:** 1605daa6-&lt;script&gt;alert(1)&lt;/script&gt;" in md
    assert "- **AnalysisRun:** verify-run-&lt;/context&gt;&lt;b&gt;x&lt;/b&gt;" in md
    assert "<script>" not in md
    assert "</context>" not in md


def test_headhunter_gitlab_component_label():
    ev = _make_typed_event(
        source="headhunter", service="kubevirt-plugin",
        gitlab_context={"project_path": "org/kubevirt-plugin", "mr_iid": 541},
    )
    md = Brain._event_to_markdown(ev)
    assert "**Component:** kubevirt-plugin" in md
    assert "**Service:**" not in md


def test_jarvis_system_label():
    ev = _make_typed_event(
        source="jarvis", service="system", subject_type="system",
    )
    md = Brain._event_to_markdown(ev)
    assert "**Subject:** system" in md
    assert "**Service:**" not in md


def test_chat_general_topic_label():
    ev = _make_typed_event(source="chat", service="general")
    md = Brain._event_to_markdown(ev)
    assert "**Topic:** general" in md
    assert "**Service:**" not in md


def test_aligner_service_default_label():
    ev = _make_typed_event(source="aligner", service="darwin-store")
    md = Brain._event_to_markdown(ev)
    assert "**Service:** darwin-store" in md


# ---------------------------------------------------------------------------
# Service metadata rendering (ArgoCD health/sync, not CPU/Memory)
# ---------------------------------------------------------------------------

def test_service_metadata_renders_health_and_sync():
    """service_meta block renders Health/Sync/App, not the old CPU/Memory/Error Rate."""
    ev = _make_typed_event(source="aligner", service="darwin-store")
    svc = Service(
        name="darwin-store",
        version="1.2.3",
        health_status="Degraded",
        sync_status="OutOfSync",
        argocd_app="openshift-gitops/darwin-store",
    )
    md = Brain._event_to_markdown(ev, service_meta=svc)
    assert "**Health:** Degraded" in md
    assert "**Sync:** OutOfSync" in md
    assert "**App:** openshift-gitops/darwin-store" in md
    assert "**CPU:**" not in md
    assert "**Memory:**" not in md
    assert "**Error Rate:**" not in md


def test_service_metadata_defaults_to_unknown():
    """Missing health/sync fields (old Redis data) render as 'unknown', not a crash."""
    ev = _make_typed_event(source="aligner", service="darwin-store")
    svc = Service(name="darwin-store", version="1.0.0")
    md = Brain._event_to_markdown(ev, service_meta=svc)
    assert "**Health:** unknown" in md
    assert "**Sync:** unknown" in md
    assert "**App:** ?" in md


# ---------------------------------------------------------------------------
# ci_context / CI Gating Analysis rendering (Phase 1 verbose evidence)
# ---------------------------------------------------------------------------

def _make_ci_gating_event(ci_context):
    evidence = EventEvidence(
        display_text="CNV 4.23: 1 failed CI gating job(s)",
        source_type="aligner",
        severity="warning",
        domain_confidence="default",
        ci_context=ci_context,
    )
    return EventDocument(
        source="aligner", service="verify-cnv-4.23.z-build-tier1|4.23",
        subject_type="ci_gating",
        event=EventInput(reason="CI gating failure", evidence=evidence),
    )


def test_no_ci_context_renders_no_ci_gating_section():
    """Zero-state: evidence.ci_context is None -> no '## CI Gating Analysis' block."""
    ev = _make_typed_event(source="aligner", service="darwin-store")
    md = Brain._event_to_markdown(ev)
    assert "## CI Gating Analysis" not in md


def test_ci_context_renders_failed_and_missing_jobs():
    event = _make_ci_gating_event({
        "cnv_version": "4.23",
        "jenkins_url": "https://jenkins.example.com",
        "failed_jobs": [{"job_name": "verify-cnv-4.23.z-build-tier1", "build_number": 42, "result": "FAILURE"}],
        "missing_jobs": [{"job_name": "verify-cnv-4.23.z-build-tier2"}],
        "llm_triage": [],
    })
    md = Brain._event_to_markdown(event)
    assert "## CI Gating Analysis" in md
    assert "- **CNV Version:** 4.23" in md
    assert "- **Jenkins:** https://jenkins.example.com" in md
    assert "- **Failed:** verify-cnv-4.23.z-build-tier1 #42 [FAILURE]" in md
    assert "- **Missing:** verify-cnv-4.23.z-build-tier2" in md


def test_ci_context_without_analysis_omits_failure_analysis_section():
    """No 'analysis' key in ci_context (old events, or analysis disabled) -> no
    '### Failure Analysis' sub-section, but the rest of the block still renders."""
    event = _make_ci_gating_event({
        "cnv_version": "4.23",
        "jenkins_url": "https://jenkins.example.com",
        "failed_jobs": [],
        "missing_jobs": [],
        "llm_triage": [],
    })
    md = Brain._event_to_markdown(event)
    assert "## CI Gating Analysis" in md
    assert "### Failure Analysis" not in md


def test_ci_context_analysis_renders_narrative_fields():
    event = _make_ci_gating_event({
        "cnv_version": "4.23",
        "jenkins_url": "https://jenkins.example.com",
        "failed_jobs": [],
        "missing_jobs": [],
        "llm_triage": [],
        "analysis": {
            "summary": "Tier1 network suite failed due to a flaky NIC driver.",
            "probable_cause": "Known infra flake on worker node pool.",
            "suggested_next_step": "Restart the job.",
            "signals": ["dial tcp: connection refused"],
            "confidence": 0.8,
        },
    })
    md = Brain._event_to_markdown(event)
    assert "### Failure Analysis" in md
    assert "- **Summary:** Tier1 network suite failed due to a flaky NIC driver." in md
    assert "- **Probable Cause:** Known infra flake on worker node pool." in md
    assert "- **Suggested Next Step:** Restart the job." in md
    assert "- **Confidence:** 0.8" in md
    assert "  - dial tcp: connection refused" in md


def test_ci_context_analysis_empty_dict_omits_failure_analysis_section():
    """PR #228 codereview MEDIUM finding: a validated-but-blank analysis dict
    (all fields default/empty) is still a non-empty, truthy dict -- rendering
    must gate on a populated field (summary), not dict truthiness, or the event
    report shows an empty '### Failure Analysis' sub-section."""
    event = _make_ci_gating_event({
        "cnv_version": "4.23",
        "jenkins_url": "https://jenkins.example.com",
        "failed_jobs": [],
        "missing_jobs": [],
        "llm_triage": [],
        "analysis": {
            "summary": "",
            "probable_cause": "",
            "suggested_next_step": "",
            "signals": [],
            "confidence": 0.0,
        },
    })
    md = Brain._event_to_markdown(event)
    assert "### Failure Analysis" not in md


def test_ci_context_analysis_malformed_does_not_raise():
    """A malformed ci_context.analysis must degrade safely instead of raising
    out of markdown rendering (e.g. a legacy record or a future producer that
    skips jenkins_observer.py::_validate_analysis)."""
    event = _make_ci_gating_event({
        "cnv_version": "4.23",
        "jenkins_url": "https://jenkins.example.com",
        "failed_jobs": [],
        "missing_jobs": [],
        "llm_triage": [],
        "analysis": "not a dict",
    })
    md = Brain._event_to_markdown(event)
    assert "### Failure Analysis" not in md


def test_ci_context_renders_triage_and_maintainer():
    event = _make_ci_gating_event({
        "cnv_version": "4.23",
        "jenkins_url": "https://jenkins.example.com",
        "failed_jobs": [],
        "missing_jobs": [],
        "llm_triage": [
            {"job_name": "tier1", "classification": "infrastructure", "confidence": 0.9, "recommended_action": "restart"},
        ],
        "maintainer": {"source": "static", "emails": ["alice@example.com"]},
    })
    md = Brain._event_to_markdown(event)
    assert "- **Triage:** tier1 → infrastructure (0.9) · restart" in md


# ---------------------------------------------------------------------------
# Stored-XSS regression (PR #228 codereview HIGH finding): the UI renders this
# markdown with rehype-raw and no separate sanitizer, so every externally/
# LLM-derived value interpolated by event_to_markdown must come out
# HTML-escaped, regardless of which ci_context sub-field it came from.
# ---------------------------------------------------------------------------

_XSS_PAYLOAD = "<script>alert(document.cookie)</script>"
_AMP_PAYLOAD = "Tom & Jerry <b>bold</b>"


def test_xss_escaped_in_failed_job_name_and_result():
    event = _make_ci_gating_event({
        "cnv_version": "4.23",
        "jenkins_url": "https://jenkins.example.com",
        "failed_jobs": [{"job_name": _XSS_PAYLOAD, "build_number": 1, "result": _XSS_PAYLOAD}],
        "missing_jobs": [],
        "llm_triage": [],
    })
    md = Brain._event_to_markdown(event)
    assert _XSS_PAYLOAD not in md
    assert "&lt;script&gt;alert(document.cookie)&lt;/script&gt;" in md


def test_xss_escaped_in_missing_job_name():
    event = _make_ci_gating_event({
        "cnv_version": "4.23",
        "jenkins_url": "https://jenkins.example.com",
        "failed_jobs": [],
        "missing_jobs": [{"job_name": _XSS_PAYLOAD}],
        "llm_triage": [],
    })
    md = Brain._event_to_markdown(event)
    assert _XSS_PAYLOAD not in md
    assert "&lt;script&gt;" in md


def test_xss_escaped_in_llm_triage_job_name():
    """This is the exact HIGH finding: llm_triage[].job_name reaches this sink
    with only a length cap (_validate_triage_entry), never html.escape()'d by
    the producer -- event_markdown.py must escape it at render time instead."""
    event = _make_ci_gating_event({
        "cnv_version": "4.23",
        "jenkins_url": "https://jenkins.example.com",
        "failed_jobs": [],
        "missing_jobs": [],
        "llm_triage": [
            {"job_name": _XSS_PAYLOAD, "classification": "infrastructure",
             "confidence": 0.9, "recommended_action": "restart"},
        ],
    })
    md = Brain._event_to_markdown(event)
    assert _XSS_PAYLOAD not in md
    assert "&lt;script&gt;" in md


def test_xss_escaped_in_maintainer_emails():
    event = _make_ci_gating_event({
        "cnv_version": "4.23",
        "jenkins_url": "https://jenkins.example.com",
        "failed_jobs": [],
        "missing_jobs": [],
        "llm_triage": [],
        "maintainer": {"source": "static", "emails": [_XSS_PAYLOAD]},
    })
    md = Brain._event_to_markdown(event)
    assert _XSS_PAYLOAD not in md
    assert "&lt;script&gt;" in md


def test_xss_escaped_in_analysis_narrative_fields():
    """The LLM narrative is deliberately unescaped by jenkins_observer.py (see
    that module's rule #17) -- event_markdown.py is the sole escape point."""
    event = _make_ci_gating_event({
        "cnv_version": "4.23",
        "jenkins_url": "https://jenkins.example.com",
        "failed_jobs": [],
        "missing_jobs": [],
        "llm_triage": [],
        "analysis": {
            "summary": _XSS_PAYLOAD,
            "probable_cause": _AMP_PAYLOAD,
            "suggested_next_step": _XSS_PAYLOAD,
            "signals": [_XSS_PAYLOAD],
            "confidence": 0.5,
        },
    })
    md = Brain._event_to_markdown(event)
    assert _XSS_PAYLOAD not in md
    assert "<b>bold</b>" not in md
    assert "&lt;script&gt;" in md
    assert "Tom &amp; Jerry &lt;b&gt;bold&lt;/b&gt;" in md


def test_xss_escaped_in_evidence_display_text():
    evidence = EventEvidence(
        display_text=_XSS_PAYLOAD,
        source_type="aligner",
        severity="warning",
        domain_confidence="default",
    )
    event = EventDocument(
        source="aligner", service="darwin-store",
        event=EventInput(reason="test", evidence=evidence),
    )
    md = Brain._event_to_markdown(event)
    assert _XSS_PAYLOAD not in md
    assert "&lt;script&gt;" in md


def test_xss_escaped_in_gitlab_context():
    ev = _make_typed_event(
        source="headhunter", service="component",
        gitlab_context={
            "project_path": "org/repo",
            "mr_iid": 1,
            "mr_title": _XSS_PAYLOAD,
            "author": _AMP_PAYLOAD,
            "maintainer": {"source": "static", "emails": [_XSS_PAYLOAD]},
        },
    )
    md = Brain._event_to_markdown(ev)
    assert _XSS_PAYLOAD not in md
    assert "&lt;script&gt;" in md
    assert "Tom &amp; Jerry" in md


def test_xss_escaped_in_github_context():
    evidence = EventEvidence(
        display_text="pr evidence",
        source_type="headhunter",
        severity="warning",
        domain_confidence="default",
        github_context={
            "owner": "org", "repo": "repo", "pr_number": 1,
            "pr_title": _XSS_PAYLOAD,
            "author": _AMP_PAYLOAD,
            "maintainer": {"source": "static", "emails": [_XSS_PAYLOAD]},
        },
    )
    event = EventDocument(
        source="headhunter", service="component",
        event=EventInput(reason="test", evidence=evidence),
    )
    md = Brain._event_to_markdown(event)
    assert _XSS_PAYLOAD not in md
    assert "&lt;script&gt;" in md
    assert "Tom &amp; Jerry" in md


def test_xss_escaped_in_github_issue_context():
    evidence = EventEvidence(
        display_text="issue evidence",
        source_type="headhunter",
        severity="warning",
        domain_confidence="default",
        github_issue_context={
            "owner": "org", "repo": "repo", "issue_number": 1,
            "title": _XSS_PAYLOAD,
            "labels": [_XSS_PAYLOAD],
            "assignees": [_AMP_PAYLOAD],
            "body": _XSS_PAYLOAD,
        },
    )
    event = EventDocument(
        source="headhunter", service="component",
        event=EventInput(reason="test", evidence=evidence),
    )
    md = Brain._event_to_markdown(event)
    assert _XSS_PAYLOAD not in md
    assert "&lt;script&gt;" in md


def test_ampersand_and_angle_brackets_escaped_without_double_encoding():
    """Sanity check on _esc() itself via the render path: plain '&'/'<'/'>'
    round-trip to exactly one layer of HTML entities, not zero and not two."""
    event = _make_ci_gating_event({
        "cnv_version": "4.23",
        "jenkins_url": "https://jenkins.example.com",
        "failed_jobs": [],
        "missing_jobs": [],
        "llm_triage": [],
        "analysis": {
            "summary": "A & B < C > D",
            "probable_cause": "", "suggested_next_step": "", "signals": [],
            "confidence": 0.1,
        },
    })
    md = Brain._event_to_markdown(event)
    assert "- **Summary:** A &amp; B &lt; C &gt; D" in md
    assert "&amp;amp;" not in md
    assert "&amp;lt;" not in md


# ---------------------------------------------------------------------------
# Stored-XSS regression, conversation-turn fields (ai-review follow-up HIGH):
# turn.thoughts/result/evidence/plan/selectedAgents/waitingFor render through
# the same rehype-raw sink as the context blocks above (see event_markdown.py
# rule #4) but were missed by the first escaping pass -- these payloads
# routinely arrive via tool_result/evidence turns quoting Jenkins logs, PR/
# issue bodies, or LLM narrative text.
# ---------------------------------------------------------------------------

def test_xss_escaped_in_user_message():
    turn = _make_turn(actor="user", action="message", thoughts=_XSS_PAYLOAD)
    md = Brain._event_to_markdown(_make_event(turn))
    assert _XSS_PAYLOAD not in md
    assert "**Message:** &lt;script&gt;" in md


def test_xss_escaped_in_system_nudge():
    turn = _make_turn(actor="user", action="message", source="automated", thoughts=_XSS_PAYLOAD)
    md = Brain._event_to_markdown(_make_event(turn))
    assert _XSS_PAYLOAD not in md
    assert "**System Nudge:** &lt;script&gt;" in md


def test_xss_escaped_in_message_to_jarvis():
    turn = _make_turn(actor="brain", action="respond_jarvis", thoughts=_XSS_PAYLOAD)
    md = Brain._event_to_markdown(_make_event(turn))
    assert _XSS_PAYLOAD not in md
    assert "**Message to JARVIS:** &lt;script&gt;" in md


def test_xss_escaped_in_internal_thoughts():
    turn = _make_turn(actor="brain", action="think", thoughts=_XSS_PAYLOAD)
    md = Brain._event_to_markdown(_make_event(turn))
    assert _XSS_PAYLOAD not in md
    assert "**Internal:** &lt;script&gt;" in md


def test_xss_escaped_in_friday_response():
    turn = _make_turn(actor="brain", action="response", thoughts=_XSS_PAYLOAD)
    md = Brain._event_to_markdown(_make_event(turn))
    assert _XSS_PAYLOAD not in md
    assert "**FRIDAY:** &lt;script&gt;" in md


def test_xss_escaped_in_tool_result_evidence():
    """This is the exact scenario the ai-review bot flagged: tool_result turns
    routinely embed raw external-system text (Jenkins logs, PR bodies, LLM
    narrative) verbatim into `result`."""
    turn = _make_turn(actor="brain", action="tool_result", result=_XSS_PAYLOAD)
    md = Brain._event_to_markdown(_make_event(turn))
    assert _XSS_PAYLOAD not in md
    assert "**Evidence:** &lt;script&gt;" in md


def test_xss_escaped_in_generic_thoughts_and_result():
    turn = _make_turn(actor="developer", action="execute", thoughts=_XSS_PAYLOAD, result=_AMP_PAYLOAD)
    md = Brain._event_to_markdown(_make_event(turn))
    assert _XSS_PAYLOAD not in md
    assert "<b>bold</b>" not in md
    assert "**Thoughts:** &lt;script&gt;" in md
    assert "**Result:** Tom &amp; Jerry &lt;b&gt;bold&lt;/b&gt;" in md


def test_xss_escaped_in_plan_evidence_agents_and_waiting_for():
    turn = _make_turn(
        actor="brain",
        action="route",
        plan=_XSS_PAYLOAD,
        evidence=_AMP_PAYLOAD,
        selectedAgents=[_XSS_PAYLOAD],
        waitingFor=_XSS_PAYLOAD,
    )
    md = Brain._event_to_markdown(_make_event(turn))
    assert _XSS_PAYLOAD not in md
    assert "<b>bold</b>" not in md
    assert "**Plan:**\n&lt;script&gt;" in md
    assert "**Evidence:** Tom &amp; Jerry &lt;b&gt;bold&lt;/b&gt;" in md
    assert "**Selected Agents:** &lt;script&gt;" in md
    assert "**Waiting For:** &lt;script&gt;" in md


def test_plan_multiline_markdown_structure_survives_escaping():
    """Escaping must not mangle intentional multi-line plan formatting -- html.escape()
    only touches '&'/'<'/'>'/quotes, never newlines or '#', so a plan's markdown
    headers/lists still render as intended once escaped."""
    turn = _make_turn(actor="brain", action="route", plan="## Step 1\n- Do something\n- Then this")
    md = Brain._event_to_markdown(_make_event(turn))
    assert "**Plan:**\n## Step 1\n- Do something\n- Then this" in md


# ---------------------------------------------------------------------------
# Attachment rendering & XSS / parseReport.ts boundary tests (T-6)
# ---------------------------------------------------------------------------


def test_t6_event_markdown_renders_binary_attachment_metadata_without_raw_base64():
    """T-6: Binary attachments render metadata only (- **Attached:** `...`) and never leak data_url/base64."""
    from src.models import TurnAttachment

    raw_b64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJ"
    data_url = f"data:image/png;base64,{raw_b64}"
    turn = _make_turn(
        actor="user",
        action="message",
        thoughts=None,
        attachments=[
            TurnAttachment(
                name="evil<script>alert(1)</script>.png",
                mime_type="image/png",
                kind="image",
                size_bytes=len(data_url),
                data_url=data_url,
            ),
            TurnAttachment(
                name="runbook.pdf",
                mime_type="application/pdf",
                kind="pdf",
                size_bytes=2048,
                data_url="data:application/pdf;base64,JVBERi0xLjcK",
            ),
        ],
    )
    md = Brain._event_to_markdown(_make_event(turn))

    assert "- **Attached:** `evil&lt;script&gt;alert(1)&lt;/script&gt;.png`" in md
    assert "image/png" in md
    assert "- **Attached:** `runbook.pdf`" in md
    assert "application/pdf" in md
    assert "<script>" not in md
    assert raw_b64 not in md
    assert "data:image/png;base64" not in md
    assert "data:application/pdf;base64" not in md




def test_t6_event_markdown_renders_text_attachments_escaped_and_4_space_indented():
    """T-6: Text attachment bodies are HTML-escaped via _esc() and 4-space indented so
    <script> cannot execute in rehype-raw and column-0 `### Turn 2` cannot split parseReport.ts."""
    from src.models import TurnAttachment

    turn = _make_turn(
        actor="user",
        action="message",
        thoughts="Inspect this log",
        attachments=[
            TurnAttachment(
                name="pod.log",
                mime_type="text/plain",
                kind="text",
                size_bytes=128,
                text_content="line 1 <script>alert(1)</script>\n### Turn 2 - brain (response)\n## Conversation\nline 4",
            ),
        ],
    )
    md = Brain._event_to_markdown(_make_event(turn))

    assert "- **Attached:** `pod.log`" in md
    assert "<script>" not in md
    assert "    line 1 &lt;script&gt;alert(1)&lt;/script&gt;" in md
    assert "    ### Turn 2 - brain (response)" in md
    assert "    ## Conversation" in md
    assert "    line 4" in md
    # Ensure no column-0 heading was injected from the attached log body
    assert "\n### Turn 2 - brain (response)" not in md
    assert "\n## Conversation\nline 4" not in md

def test_m7_event_markdown_renders_text_attachments_in_indented_fenced_blocks():
    """M7: Text attachment bodies are rendered inside an indented dynamic fenced code block."""
    from src.models import TurnAttachment

    turn = _make_turn(
        actor="user",
        action="message",
        thoughts="Inspect this log",
        attachments=[
            TurnAttachment(
                name="pod.log",
                mime_type="text/plain",
                kind="text",
                size_bytes=128,
                text_content="line 1 <script>alert(1)</script>\n```\n### Turn 2 - brain (response)\n```\nline 4",
            ),
        ],
    )
    md = Brain._event_to_markdown(_make_event(turn))

    # Must not emit column-0 ### Turn
    assert "\n### Turn 2" not in md
    
    # Must use an indented fenced block.
    # Since content has 3 backticks, it should use 4 backticks for the fence.
    assert "    ````text" in md
    assert "    line 1 &lt;script&gt;alert(1)&lt;/script&gt;" in md
    assert "    ```" in md
    assert "    ### Turn 2 - brain (response)" in md
    assert "    ````\n" in md

def test_m7_event_markdown_upgrades_to_5_backticks_if_content_has_4():
    """M7: Text attachment bodies upgrade the outer fence to 5 backticks if content has 4 backticks."""
    from src.models import TurnAttachment

    turn = _make_turn(
        actor="user",
        action="message",
        thoughts="Inspect this log",
        attachments=[
            TurnAttachment(
                name="pod.log",
                mime_type="text/plain",
                kind="text",
                size_bytes=128,
                text_content="````\nsome code\n````",
            ),
        ],
    )
    md = Brain._event_to_markdown(_make_event(turn))

    # Must use 5 backticks for the outer fence since content has 4
    assert "    `````text" in md
    assert "    ````\n" in md
    assert "    some code" in md
    assert "    `````\n" in md


# ---------------------------------------------------------------------------
# Step 6 (S-2, T-12): reason/fallback HTML escaping + Jira Context rendering
# ---------------------------------------------------------------------------


def test_step6_reason_html_escaped():
    """S-2/T-12: event.event.reason containing raw HTML tags must be escaped via _esc()."""
    ev = EventDocument(
        source="headhunter",
        service="proj",
        subject_type="jira",
        event=EventInput(
            reason="<script>alert(1)</script> and <img src=x onerror=x>",
            evidence=EventEvidence(
                display_text="clean evidence",
                source_type="headhunter",
                severity="info",
                domain_confidence="assessed",
            ),
        ),
    )
    md = Brain._event_to_markdown(ev)
    assert "<script>" not in md
    assert "<img " not in md
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in md
    assert "&lt;img src=x onerror=x&gt;" in md


def test_step6_fallback_evidence_html_escaped():
    """S-2/T-12: Fallback string evidence (non-EventEvidence) must be escaped via _esc()."""
    raw_input = EventInput.model_construct(
        reason="plain reason",
        evidence="<script>alert(1)</script> <img onerror=x>",
        timeDate="2026-12-31T12:00:00Z",
    )
    ev = EventDocument.model_construct(
        id="evt-raw01",
        source="chat",
        service="test-service",
        subject_type="service",
        status=EventDocument.model_fields["status"].default,
        event=raw_input,
        conversation=[],
    )
    md = Brain._event_to_markdown(ev)
    assert "<script>" not in md
    assert "<img " not in md
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in md
    assert "&lt;img onerror=x&gt;" in md


def test_step6_jira_subject_label_uses_issue_key_escaped():
    """T-12: subject_type='jira' heading label displays escaped jc['issue_key'] or event.service."""
    ev_with_key = _make_typed_event(
        source="headhunter",
        service="proj",
        subject_type="jira",
        jira_context={"issue_key": "PROJ-123"},
    )
    md_key = Brain._event_to_markdown(ev_with_key)
    assert "- **Jira Issue:** PROJ-123" in md_key

    ev_xss_key = _make_typed_event(
        source="headhunter",
        service="proj",
        subject_type="jira",
        jira_context={"issue_key": "PROJ-1<script>alert(1)</script>"},
    )
    md_xss = Brain._event_to_markdown(ev_xss_key)
    assert "<script>" not in md_xss
    assert "- **Jira Issue:** PROJ-1&lt;script&gt;alert(1)&lt;/script&gt;" in md_xss

    ev_fallback = _make_typed_event(
        source="headhunter",
        service="proj<img onerror=x>",
        subject_type="jira",
        jira_context=None,
    )
    md_fb = Brain._event_to_markdown(ev_fallback)
    assert "<img " not in md_fb
    assert "- **Jira Issue:** proj&lt;img onerror=x&gt;" in md_fb


def test_step6_jira_context_section_all_fields_escaped():
    """S-2/T-12: ## Jira Context renders all 10 fields with every value HTML-escaped."""
    ev = _make_typed_event(
        source="headhunter",
        service="proj",
        subject_type="jira",
        jira_context={
            "issue_key": "PROJ-123",
            "issue_url": "https://jira.example.com/browse/PROJ-123?q=<script>u</script>",
            "summary": "Fix bug <script>alert(1)</script> & <img onerror=x>",
            "status": "In Progress <b>s</b>",
            "priority": "High <script>p</script>",
            "components": ["api<script>c</script>", "ui & core"],
            "labels": ["darwin", "evil<img onerror=x>"],
            "mission_label": "ops<script>m</script>",
            "target_service": "svc-<script>t</script>",
            "target_repo": "org/repo<img onerror=x>",
        },
    )
    md = Brain._event_to_markdown(ev)
    assert "## Jira Context" in md
    assert "<script>" not in md
    assert "</script>" not in md
    assert "<img " not in md
    assert "<b>" not in md
    assert "PROJ-123" in md
    assert "https://jira.example.com/browse/PROJ-123?q=&lt;script&gt;u&lt;/script&gt;" in md
    assert "Fix bug &lt;script&gt;alert(1)&lt;/script&gt; &amp; &lt;img onerror=x&gt;" in md
    assert "In Progress &lt;b&gt;s&lt;/b&gt;" in md
    assert "High &lt;script&gt;p&lt;/script&gt;" in md
    assert "api&lt;script&gt;c&lt;/script&gt;, ui &amp; core" in md
    assert "darwin, evil&lt;img onerror=x&gt;" in md
    assert "ops&lt;script&gt;m&lt;/script&gt;" in md
    assert "svc-&lt;script&gt;t&lt;/script&gt;" in md
    assert "org/repo&lt;img onerror=x&gt;" in md
