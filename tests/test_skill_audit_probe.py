# tests/test_skill_audit_probe.py
# @ai-rules:
# 1. [Pattern]: Loads REAL skill files via BrainSkillLoader filesystem mode — no mocks.
# 2. [Purpose]: Probe gate for HOW/WHY skill audit. Validates principles survive rewrites.
# 3. [Constraint]: Tests run against current skill files on disk. Update assertions after each rewrite phase.
"""
Probe gate tests for the HOW/WHY skill audit.

Phase 2.5a: After rewriting always/06, asserts key principles PRESENT + prescriptive content ABSENT.
Phase 3.5:  After deduplication, asserts no duplicate content + gated/ metadata correct.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import pytest
import yaml

from tests.test_skill_ci_gating_probes import _TOOL_NAMES, _strip_frontmatter

SKILLS_DIR = Path(__file__).parent.parent / "src" / "agents" / "brain_skills"


@pytest.fixture(scope="module")
def loader():
    from src.agents.brain_skill_loader import BrainSkillLoader
    return BrainSkillLoader(str(SKILLS_DIR))


@pytest.fixture(scope="module")
def skill_06_body(loader):
    result = loader.get_with_meta("always/06-decision-guidelines.md")
    assert result is not None, "always/06-decision-guidelines.md not found"
    body, _ = result
    return body


class TestBaseline:
    """Run BEFORE any rewrites to establish what currently exists."""

    def test_loader_discovers_skills(self, loader):
        phases = list(loader._corpus.cache.keys())
        assert "always" in phases
        assert "domain" in phases
        assert "source" in phases

    def test_skill_06_exists(self, skill_06_body):
        assert len(skill_06_body) > 100

    def test_prescriptive_content_removed_post_rewrite(self, skill_06_body):
        """Post-rewrite: prescriptive content should be gone."""
        assert "1 minute = 60" not in skill_06_body
        assert "1 hour = 3600" not in skill_06_body
        assert "MintMaker" not in skill_06_body
        assert "Renovate" not in skill_06_body

    def test_current_principles_present(self, skill_06_body):
        """These principles MUST survive the rewrite."""
        assert "self-answer" in skill_06_body.lower() or "Self-Answer" in skill_06_body
        assert "calibrat" in skill_06_body.lower()  # calibrate/calibration
        assert "recurring" in skill_06_body.lower() or "Recurring" in skill_06_body


class TestPhase2_5a:
    """Phase 2.5a probe: run AFTER rewriting always/06."""

    def test_principles_survived(self, skill_06_body):
        body_lower = skill_06_body.lower()
        assert "self-answer" in body_lower or "blackboard" in body_lower, \
            "Self-Answer First principle missing after rewrite"
        assert "calibrat" in body_lower, \
            "Deferral calibration principle missing after rewrite"
        assert "recurring" in body_lower or "pattern" in body_lower, \
            "Recurring Failure Recognition missing after rewrite"
        assert "scope" in body_lower, \
            "Scope Awareness missing after rewrite"

    def test_prescriptive_content_removed(self, skill_06_body):
        assert "1 minute = 60" not in skill_06_body, \
            "Seconds conversion table still present"
        assert "1 hour = 3600" not in skill_06_body, \
            "Seconds conversion table still present"
        assert "MintMaker" not in skill_06_body, \
            "Environmental tool name still present"
        assert "Renovate" not in skill_06_body, \
            "Environmental tool name still present"
        assert "1800s" not in skill_06_body, \
            "Hardcoded clarification timeout still present"

    def test_hardcoded_thresholds_removed(self, skill_06_body):
        assert "multi-arch/arm64/s390x" not in skill_06_body, \
            "Architecture-specific variant still present"
        assert "2-3 hours as the floor" not in skill_06_body, \
            "Hardcoded cron floor still present"

    def test_flange_reframed(self, skill_06_body):
        body_lower = skill_06_body.lower()
        has_stall = "stall" in body_lower or "repeated" in body_lower
        has_flange = "flange" in body_lower or "runaway" in body_lower or "ceiling" in body_lower
        assert has_stall or has_flange, \
            "Structural bounds not reframed as stall detection / emergency flange"

    def test_seconds_verification_principle(self, skill_06_body):
        body_lower = skill_06_body.lower()
        has_verify = "ensure" in body_lower and "seconds" in body_lower
        has_agree = "agree" in body_lower and ("duration" in body_lower or "seconds" in body_lower)
        assert has_verify or has_agree, \
            "Seconds verification principle not present (replacement for conversion table)"

    def test_heading_reference_fixed(self, skill_06_body):
        assert "State Change Subscriptions" not in skill_06_body, \
            "Broken heading reference 'State Change Subscriptions' still present (should be 'Subscription Over Blind Waits')"


class TestPhase3_5:
    """Phase 3.5 probe: run AFTER progressive tier deduplication."""

    def test_no_duplicate_subscribe_rule(self, loader):
        """Subscribe-before-defer should appear once (always/08), not in progressive tiers."""
        always_08 = loader.get_with_meta("always/08-flow-engineering.md")
        assert always_08 is not None
        body_08, _ = always_08

        assert "subscription" in body_08.lower() or "subscribe" in body_08.lower(), \
            "always/08 must contain subscription principle"

        complicated = loader.get_with_meta("domain/complicated.md")
        if complicated:
            body_comp, _ = complicated
            assert "subscribe before defer" not in body_comp.lower(), \
                "domain/complicated.md still restates subscribe-before-defer (should bridge to always/08)"

    def test_no_duplicate_route_vs_message(self, loader):
        """Route vs Message should live in always/01, not in coordination-triage."""
        coord = loader.get_with_meta("dispatch/coordination-triage.md")
        if coord:
            body_coord, _ = coord
            assert "select_agent" not in body_coord or "message_agent" not in body_coord, \
                "coordination-triage.md still duplicates Route vs Message table from always/01"

    def test_gated_kargo_has_context_tag_type(self, loader):
        """After move to gated/, kargo must have explicit tag_type: context."""
        result = loader.get_with_meta("gated/kargo-environment.md")
        if result is None:
            pytest.skip("gated/kargo-environment.md not yet moved")
        _, meta = result
        assert meta.get("tag_type") == "context", \
            "gated/kargo-environment.md missing tag_type: context (lost folder default after move)"

    def test_gitlab_stays_in_context(self, loader):
        """gitlab-environment.md must remain in context/ (no double-load, no move needed)."""
        result = loader.get_with_meta("context/gitlab-environment.md")
        assert result is not None, \
            "gitlab-environment.md missing from context/ — should NOT have been moved to gated/"

    def test_gated_kargo_discoverable_by_tag(self, loader):
        """find_paths_by_tag('kargo') should find the gated/ file after move."""
        kargo_paths = loader.find_paths_by_tag("kargo")
        if any("gated/" in p for p in kargo_paths):
            return  # Moved and discoverable
        if any("context/" in p for p in kargo_paths):
            pytest.skip("kargo still in context/ — not yet moved to gated/")
        pytest.fail("kargo-environment.md not discoverable by 'kargo' tag")

    def test_no_kargo_double_load(self, loader):
        """kargo-environment.md should NOT appear in context/ phase after move."""
        context_paths = loader.get_all_paths_for_phase("context") or []
        kargo_in_context = [p for p in context_paths if "kargo" in p]
        assert len(kargo_in_context) == 0, \
            f"kargo still in context/ phase after gated/ move: {kargo_in_context}"

    def test_stall_detection_references_trajectories(self, skill_06_body):
        """Stall detection must reference live observation trajectories for ceiling."""
        start = skill_06_body.index("### Stall Detection")
        next_heading = skill_06_body.find("## ", start + len("### Stall Detection"))
        stall_section = skill_06_body[start:next_heading if next_heading != -1 else None]
        section_lower = " ".join(stall_section.lower().split())

        assert "trajectory" in section_lower, (
            "Stall Detection section must reference observation trajectories"
            " for ceiling calibration"
        )

        assert "takes precedence" in section_lower and "tighter" in section_lower, (
            "Stall Detection must state that a tighter live range takes"
            " precedence over the deep-memory baseline"
        )

        assert "single data point is not a trajectory" in section_lower, (
            "Stall Detection must guard against treating a single observation"
            " as a trajectory"
        )

        assert (
            "no live observations" in section_lower
            and "sparse" in section_lower
            and "deep memory is the sole source" in section_lower
        ), (
            "Stall Detection must fall back to deep memory when live"
            " observations are absent or too sparse to form a range"
        )

    def test_list_observations_mapped_to_decision_guidelines(self, loader):
        """list_observations tool must resolve back to always/06 via the reverse map."""
        skills = loader.get_tool_skills("list_observations")
        assert "always/06-decision-guidelines.md" in skills, (
            "list_observations not associated with"
            " always/06-decision-guidelines.md in the tool->skill map"
        )


# ---------------------------------------------------------------------------
# Content-contract tests for prompt files.
#
# Skill files are prompts, so there is no runtime behavior to execute here. What CAN be pinned
# without being tautological: (a) the loader wiring (tool -> skill, frontmatter), and (b) that
# each load-bearing statement lives inside the SECTION that owns it -- a bare "phrase in file"
# check still passes when the phrase sits in an unrelated or contradictory paragraph, and an
# `a or b or c` chain passes on almost any governance text. Every assertion below is
# section-scoped and names one specific statement; there are no `or` fallbacks.
# ---------------------------------------------------------------------------

def _section(body: str, heading: str) -> str:
    """Return whitespace-normalised text of the section starting at `heading` (exact line match).

    Runs to the next heading of the same or higher level, so sub-sections are included.
    Raises AssertionError (not ValueError) so a renamed heading fails with a clear message.
    """
    lines = body.splitlines()
    level = len(heading) - len(heading.lstrip("#"))
    try:
        start = next(i for i, ln in enumerate(lines) if ln.strip() == heading)
    except StopIteration:
        raise AssertionError(f"heading {heading!r} not found")
    end = len(lines)
    for i in range(start + 1, len(lines)):
        ln = lines[i]
        if ln.startswith("#") and (len(ln) - len(ln.lstrip("#"))) <= level and ln.lstrip("#").startswith(" "):
            end = i
            break
    return " ".join(" ".join(lines[start:end]).split())


def _skill(loader, path: str) -> str:
    result = loader.get_with_meta(path)
    assert result is not None, f"{path} not found"
    return result[0]


class TestSectionScopedHelper:
    """The helper is the instrument for every test below -- prove it can actually fail."""

    BODY = "# T\n## A\nalpha\n### A1\nnested\n## B\nbeta\n"

    def test_includes_subsections_and_stops_at_peer_heading(self):
        sec = _section(self.BODY, "## A")
        assert "alpha" in sec and "nested" in sec
        assert "beta" not in sec

    def test_missing_heading_fails_loudly(self):
        with pytest.raises(AssertionError, match="not found"):
            _section(self.BODY, "## Missing")


class TestStallDetectionContract:
    def test_both_stall_triggers_and_escalation_live_in_stall_section(self, skill_06_body):
        sec = _section(skill_06_body, "### Stall Detection (Emergency Flange)").lower()
        assert "repeated same-reason deferrals" in sec
        assert "elapsed ceiling" in sec
        assert "mandatory escalation" in sec
        assert "never defer on stale state" in sec

    def test_unbounded_waiting_is_framed_as_missing_circuit_breaker(self, loader):
        sec = _section(_skill(loader, "always/08-flow-engineering.md"), "## Two Kinds of Deferral").lower()
        assert "missing circuit breaker" in sec

    def test_stall_section_is_not_duplicated_in_other_always_skills(self, loader):
        """The rule has one owner (always/06); a second copy would drift."""
        owners = [
            p for p in (loader.get_all_paths_for_phase("always") or [])
            if "### Stall Detection" in _skill(loader, p)
        ]
        assert owners == ["always/06-decision-guidelines.md"]


class TestDeflectionClosureGateProbe:
    PATH = "close/when-to-close.md"

    def test_close_event_tool_loads_this_skill(self, loader):
        assert self.PATH in loader.get_tool_skills("close_event")

    def test_gate_states_resolution_standard_and_both_source_rules(self, loader):
        sec = _section(_skill(loader, self.PATH), "## Deflection Closure Gate").lower()
        assert "requires verified resolution, an active external tracking link, or explicit user consensus" in sec
        assert "user-facing conversations (chat / slack)" in sec
        assert "automated events (aligner / pr / ci)" in sec
        assert "never terminate an automated event without recording verified root cause evidence" in sec

    def test_gate_precedes_domain_gated_criteria(self, loader):
        body = _skill(loader, self.PATH)
        assert body.index("## Deflection Closure Gate") < body.index("## Domain-Gated Close Criteria")

    def test_chaotic_and_casual_cannot_close_directly(self, loader):
        sec = _section(_skill(loader, self.PATH), "## Domain-Gated Close Criteria")
        assert "**CHAOTIC**: NEVER close from CHAOTIC" in sec
        assert "**CASUAL**: NEVER close from CASUAL directly" in sec

    @pytest.mark.parametrize("bad_phrase", ["feel free to ask", "someone else's problem", "out of scope, closing"])
    def test_no_negative_production_phrasing(self, loader, bad_phrase):
        # AGENTS.md rule: positive-only guidance, never quote bad output in a skill.
        assert bad_phrase not in _skill(loader, self.PATH).lower()


class TestWorkerHandoffBalanceProbe:
    REC = "post-agent/agent-recommendations.md"

    def test_handoff_section_requires_follow_or_recorded_override(self, loader):
        sec = _section(_skill(loader, self.REC), "## Worker Handoff and Agent POV Balance").lower()
        assert "follow the recommended handoff" in sec
        assert "explicitly record the governing blackboard rule that overrides it" in sec
        assert "never silently drop or bypass a concrete worker handoff recommendation" in sec

    def test_handoff_override_rules_include_unapproved_source_mutations(self, loader):
        """The override list is what keeps a worker handoff from outranking the approval gate."""
        sec = _section(_skill(loader, self.REC), "## Worker Handoff and Agent POV Balance").lower()
        assert "unapproved source mutations" in sec

    def test_decision_routing_ties_recommendations_to_approval_gates(self, loader):
        body = _skill(loader, "dispatch/decision-routing.md")
        assert "not what you should do" not in body.lower()
        # Both statements must be in ONE passage: recommendations are sensor input AND are
        # evaluated against approval gates -- not merely both mentioned somewhere in the file.
        flat = " ".join(body.split())
        i = flat.index("sensor inputs for you to evaluate against")
        assert "approval gates" in flat[i:i + 160]


def test_agent_dispatch_defer_rules_alignment(loader):
    """VMER-2187: Verify intermediate deferral rules harmonization across skills.

    Tests T-1 through T-6 from Test Specification & Code Review findings:
    - Tool-to-skill indexing: always/01 in loader.get_tool_skills("defer_event")
    - T-1: Blanket deferral ban removed from always/01-function-rules.md
    - T-2: Intermediate deferral permitted on active wake in always/01-function-rules.md
    - T-3: External async distinction and single wait discipline in always/09-phase-lifecycle.md
    - T-4: defer_event present in intermediate/_phase.yaml and intermediate/awareness.md
    - T-6: Timekeeper context loader compatibility
    """
    assert "always/01-function-rules.md" in loader.get_tool_skills("defer_event")

    skill_01 = _skill(loader, "always/01-function-rules.md")
    skill_09 = _skill(loader, "always/09-phase-lifecycle.md")

    # T-1 & T-2: Section-scoped checks in always/01
    sec_01 = _section(skill_01, "## Agent Progress vs Completed Work")
    assert "close, defer, or transition phases" not in sec_01
    assert "do not defer" not in sec_01.lower()
    assert "defer the event (`defer_event`)" in sec_01

    # T-3: Section-scoped checks in always/09
    sec_09_cap = _section(skill_09, "## Capabilities Per Phase")
    assert "external async result" in sec_09_cap
    assert "call wait_for_agent ONCE to park" in sec_09_cap
    assert "valid only for capacity gating" not in sec_09_cap
    assert "in-flight agent is actively progressing" in sec_09_cap
    assert "Do not transition to VERIFY while an agent dispatch is still running" in sec_09_cap

    # T-4: Intermediate phase configuration and awareness
    phase_yaml = yaml.safe_load((SKILLS_DIR / "intermediate" / "_phase.yaml").read_text())
    assert "defer_event" in phase_yaml["description"]

    skill_intermediate_awareness = _skill(loader, "intermediate/awareness.md")
    assert "defer_event" in skill_intermediate_awareness

    # T-6: Timekeeper context loader compatibility
    from src.routes.timekeeper import _load_brain_context
    ctx = _load_brain_context()
    assert len(ctx) > 0
    assert "Agent Progress vs Completed Work" in ctx


class TestWaitingApprovalDedupRepollProbe:
    """VMER-2216: Content contract and modularity probes for waiting_approval dedup re-poll.

    T-1: deep-memory-fixes.md pre-parking note protocol.
    T-2: 05-cynefin.md cross-issue correlation superseded re-poll protocol.
    T-4: Modularity ceiling (<= 100 lines) for both modified skill files.
    """

    DEEP_FIXES = "dispatch/deep-memory-fixes.md"
    CYNEFIN = "always/05-cynefin.md"

    def test_t1_deep_memory_fixes_instructs_note_before_parking(self, loader):
        """T-1: Section # Deep Memory Fix Proposals (Propose and Prompt) in deep-memory-fixes.md

        Asserts exact heading contains 'take_note', 'cross-event', and 'waiting_approval'.
        """
        sec = _section(
            _skill(loader, self.DEEP_FIXES),
            "# Deep Memory Fix Proposals (Propose and Prompt)",
        )
        assert "take_note" in sec
        assert "cross-event" in sec
        assert "waiting_approval" in sec

    def test_t2_cynefin_cross_issue_correlation_waiting_approval_closure(self, loader):
        """T-2: Section ## Cross-Issue Correlation (before classifying) in 05-cynefin.md

        Asserts exact heading contains 'waiting_approval', 'superseded re-poll', and 'set_phase'.
        """
        sec = _section(
            _skill(loader, self.CYNEFIN),
            "## Cross-Issue Correlation (before classifying)",
        )
        assert "waiting_approval" in sec
        assert "superseded re-poll" in sec
        assert "set_phase" in sec

    def test_t4_modularity_file_line_limits(self):
        """T-4: Modularity check ensuring deep-memory-fixes.md and 05-cynefin.md <= 100 lines."""
        for path in (self.DEEP_FIXES, self.CYNEFIN):
            full_path = SKILLS_DIR / path
            lines = full_path.read_text().splitlines()
            assert len(lines) <= 100, f"{path} exceeded modularity ceiling: {len(lines)} lines"


class TestGemini4PhaseBudgetsAndSelfAuditSkillsProbe:
    """Gemini 4 phase YAML budgets and section-scoped self-audit skill probes (#322, #323, #324).

    T-10: All 12 _phase.yaml budgets are 65536 and intermediate/_phase.yaml description updated.
    T-11: Section-scoped after-escalation and field-note conciseness contracts + hygiene checks.
    T-12: Cross-source BrainSkillLoader hygiene + JARVIS incremental inspection & passive sticky notes.
    """

    _TOOL_RE = re.compile(
        r"\b(" + "|".join(sorted(map(re.escape, _TOOL_NAMES), key=len, reverse=True)) + r")\b"
    )

    def test_all_12_phase_yaml_budgets_are_65536(self, loader):
        """T-10: Every _phase.yaml sets max_output_tokens == 65536 and intermediate description aligns."""
        phase_yamls = sorted(SKILLS_DIR.glob("*/_phase.yaml"))
        assert len(phase_yamls) == 12

        for yaml_path in phase_yamls:
            phase = yaml_path.parent.name
            meta = loader.get_phase_meta(phase)
            assert meta["max_output_tokens"] == 65536, (
                f"{phase}/_phase.yaml expected max_output_tokens=65536, got {meta.get('max_output_tokens')}"
            )

        intermediate_desc = loader.get_phase_meta("intermediate")["description"]
        assert "Normalized token limit: 65536." in intermediate_desc
        assert "defer_event" in intermediate_desc

    def test_after_escalation_and_field_note_conciseness_contracts(self, loader):
        """T-11: Section-scoped contracts for always/09-phase-lifecycle.md and always/10-observations.md."""
        tool_re = self._TOOL_RE

        esc_sec = _section(_skill(loader, "always/09-phase-lifecycle.md"), "## After Escalation")
        esc_lower = esc_sec.lower()
        assert "single-delivery" in esc_lower
        assert "automated check-in" in esc_lower
        assert "live repository or promotion state" in esc_lower
        assert set(tool_re.findall(esc_sec)) == set()

        obs_sec = _section(_skill(loader, "always/10-observations.md"), "### Note vs Other Tools")
        obs_lower = obs_sec.lower()
        assert "triage context" in obs_lower
        assert "compact, self-contained insight" in obs_lower
        assert "shared token capacity" in obs_lower
        assert set(tool_re.findall(obs_sec)) - {"record_observation", "take_note"} == set()

        added_obs = obs_sec.split("Sticky notes bridge two specific consecutive events.", 1)[1]
        assert added_obs.strip() != ""
        assert set(tool_re.findall(added_obs)) == set()

        for md_path in sorted(SKILLS_DIR.rglob("*.md")):
            text = md_path.read_text(encoding="utf-8")
            assert "32768" not in text, f"Hardcoded 32768 literal in {md_path.relative_to(SKILLS_DIR)}"
            assert "defers=0" not in text, f"Internal defers=0 syntax in {md_path.relative_to(SKILLS_DIR)}"

    def test_jarvis_incremental_inspection_and_passive_sticky_notes(self, loader):
        """T-12: Cross-source tool-map hygiene and section-scoped contracts for source/jarvis.md."""
        tool_re = self._TOOL_RE

        assert loader.get_tool_skills("post_sticky_note") == ["source/jarvis.md"]
        assert loader.get_tool_skills("wait_for_jarvis") == ["source/jarvis.md"]
        assert "source/jarvis.md" not in loader.get_tool_skills("inspect_event")
        assert "source/jarvis.md" not in loader.get_tool_skills("lookup_journal")
        assert '<skill id="source/jarvis.md" />' in loader.build_skill_refs(
            "inspect_event", event_source="jarvis"
        )
        assert '<skill id="source/jarvis.md" />' in loader.build_skill_refs(
            "lookup_journal", event_source="jarvis"
        )
        assert "source/jarvis.md" not in loader.build_skill_refs(
            "lookup_journal", event_source="headhunter"
        )

        jarvis_body = _skill(loader, "source/jarvis.md")
        proto_sec = _section(jarvis_body, "## Protocol")
        sticky_sec = _section(jarvis_body, "## Sticky Notes")

        proto_lower = proto_sec.lower()
        assert "ops journal" in proto_lower
        assert "incrementally" in proto_lower
        assert "prior diagnosis" in proto_lower

        sticky_lower = sticky_sec.lower()
        assert "passive" in sticky_lower
        assert "unscheduled stalled event" in sticky_lower
        assert "zero active deferrals" in sticky_lower

        assert set(tool_re.findall(jarvis_body)) - {"wait_for_jarvis", "hold_watch"} == set()
        proto_steps_1_to_4 = proto_sec.split("5. **Send your assessment to JARVIS.**", 1)[0]
        assert set(tool_re.findall(proto_steps_1_to_4)) == set()

        added_sticky = sticky_sec.split("that event.", 1)[1]
        assert added_sticky.strip() != ""
        assert set(tool_re.findall(added_sticky)) == set()


def _skill_text(*parts: str) -> str:
    return (SKILLS_DIR.joinpath(*parts)).read_text(encoding="utf-8")


def _md_section(text: str, heading: str) -> str:
    """Body of the markdown section whose heading line starts with ``heading`` (up to the next heading of any level)."""
    lines = text.splitlines()
    start = next((n for n, line in enumerate(lines) if line.startswith(heading)), None)
    assert start is not None, f"heading {heading!r} not found"
    end = next((n for n in range(start + 1, len(lines)) if lines[n].startswith("#")), len(lines))
    return "\n".join(lines[start + 1:end])


def _headings_outside_fences(text: str) -> list[tuple[int, str]]:
    out, fenced = [], False
    for n, line in enumerate(text.splitlines()):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        elif not fenced and re.match(r"#{1,6} ", line):
            out.append((n, line))
    return out


class TestVmer2383NotificationPolicyAndSkillHardening:
    def test_notify_user_slack_schema_description_describes_capability_only(self):
        from src.agents.llm.types import BRAIN_TOOL_SCHEMAS

        schema = next(t for t in BRAIN_TOOL_SCHEMAS if t["name"] == "notify_user_slack")
        desc = schema["description"]
        assert "Slack DM" in desc
        assert desc.count("(") == desc.count(")"), f"unbalanced parentheses: {desc!r}"
        assert "Option B" not in desc
        assert not re.search(r"\bP[1-4]\b", desc), "priority policy belongs in brain_skills, not the tool schema"
        assert "report_incident" not in desc and "Nightwatcher" not in desc
        assert "pipeline failure notification, escalation" not in desc
        assert desc.rstrip().endswith(".")
        assert set(schema["input_schema"]["properties"]) >= {"user_email", "message"}

    def test_p1_chaotic_notification_policy_is_consistent_across_skills(self):
        rules = _md_section(_skill_text("always", "01-function-rules.md"), "## Notification Authority")
        bullet = next(line for line in rules.splitlines() if line.startswith("- Notifications (`notify_user_slack`)"))
        for token in ("P1", "CHAOTIC", "report_incident", "P2/P3/P4"):
            assert token in bullet, f"01-function-rules bullet missing {token}"

        close = _skill_text("close", "when-to-close.md")
        step = next(line for line in close.splitlines() if line.startswith("5. `notify_user_slack`"))
        assert "CHAOTIC" in step and "P1" in step and "skip" in step.lower()

        incident = _skill_text("escalate", "incident-tracking.md")
        body = _md_section(incident, "### Maintainer Notification (P1 and CHAOTIC Only)")
        for token in ("P1", "CHAOTIC", "notify_user_slack", "report_incident", "Nightwatcher", "P2", "P3/P4"):
            assert token in body, f"incident-tracking notification section missing {token}"
        assert "MUST ping the maintainers with `notify_user_slack`" in body
        # The contradictory legacy rule ("P1 or P2 -> MUST ping") must be gone everywhere.
        assert "Critical/Blocker (P1) or Major (P2), you MUST" not in incident
        assert "P1/P2 Incidents" not in incident

    def test_touched_notification_skill_headings_are_well_formed(self):
        for rel in (("escalate", "incident-tracking.md"), ("close", "when-to-close.md"),
                    ("always", "01-function-rules.md")):
            for n, heading in _headings_outside_fences(_skill_text(*rel)):
                assert len(heading) <= 80, f"{rel[-1]}:{n + 1} heading looks garbled: {heading!r}"
                assert heading.count("`") % 2 == 0, f"{rel[-1]}:{n + 1} unbalanced code span in heading"

    def test_mr_lifecycle_notifies_only_for_human_merge_block(self):
        text = _skill_text("dispatch", "mr-lifecycle.md")
        conflicts = _md_section(text, "## Bot MR Merge Conflicts")
        assert conflicts.strip()
        assert "notify maintainers via notify_user_slack" not in conflicts
        exception = text.split("**Exception — Agent-authored commits**:")[1].split("\n## ")[0]
        assert "`notify_user_slack`" in exception and "mandatory human merge" in exception
        assert "\n\n## Post-Approval Merge Dispatch" in text, "heading must be preceded by a blank line"

    def test_t17_phase_lifecycle_escalate_recovery_edges_and_tool_free_after_escalation(self):
        phase_lf = _skill_text("always", "09-phase-lifecycle.md")
        assert re.search(r'POST_ESC\s*-->\|"transient[^"]*work unexecuted"\|\s*DISPATCH', phase_lf)
        assert re.search(r'POST_ESC\s*-->\|"transient[^"]*verify pending"\|\s*VERIFY', phase_lf)

        after_esc = _md_section(phase_lf, "## After Escalation")
        assert after_esc.strip(), "After Escalation section must not be empty"
        tool_re = re.compile(r"\b(" + "|".join(re.escape(t) for t in _TOOL_NAMES) + r")\b")
        assert tool_re.findall(after_esc) == []

        actor_res = _skill_text("always", "12-actor-responses.md")
        bullet = next(line for line in actor_res.splitlines() if line.startswith("- **Stabilization wake**"))
        assert "[STABILIZATION WAKE]" in bullet and "agent.result" in bullet and "defer_wake" in bullet

    def test_t18_deep_memory_fixes_and_decision_routing(self):
        decision_routing = _skill_text("dispatch", "decision-routing.md")
        deep_memory_fixes = _skill_text("dispatch", "deep-memory-fixes.md")
        observations = _skill_text("always", "10-observations.md")

        assert "delta probes on follow-ups" in decision_routing
        assert decision_routing.rstrip().splitlines()[-1].startswith("**Follow-up checks:**")

        idx1 = decision_routing.find("sensor inputs for you to evaluate against")
        idx2 = decision_routing.find("approval gates")
        assert idx1 != -1 and idx2 != -1
        assert abs(idx1 - idx2) <= 160

        assert len(deep_memory_fixes.splitlines()) <= 100
        step3 = next(line for line in deep_memory_fixes.splitlines() if line.startswith("3. "))
        assert step3.count("`") % 2 == 0, f"unbalanced inline code span: {step3!r}"
        assert "`review_notes`" in step3 and '`take_note(category="cross-event")`' in step3
        assert "check review_notes before take_note" not in deep_memory_fixes

        review = _md_section(observations, "### Review Before Decisions")
        assert "`review_notes`" in review and "take_note" in review
        assert not observations.split("### Review Before Decisions")[1].startswith(
            "\nUse review_notes"
        ), "stray unformatted sentence under the heading"
        note_vs_other = _md_section(observations, "### Note vs Other Tools")
        tool_re = re.compile(r"\b(" + "|".join(re.escape(t) for t in _TOOL_NAMES) + r")\b")
        found_tools = set(tool_re.findall(note_vs_other))
        assert {"record_observation", "take_note"} <= found_tools
        assert found_tools <= {"record_observation", "take_note"}

    def test_touched_skill_headings_have_leading_blank_line(self):
        for rel in (("dispatch", "mr-lifecycle.md"), ("always", "10-observations.md"),
                    ("always", "12-actor-responses.md"), ("dispatch", "decision-routing.md")):
            lines = _skill_text(*rel).splitlines()
            for n, heading in _headings_outside_fences("\n".join(lines)):
                assert n == 0 or lines[n - 1].strip() in ("", "---"), f"{rel[-1]}:{n + 1} heading lacks a blank line before: {heading!r}"


class TestVmer2391CasualTriageWaitAndCloseReplyProbe:
    """T-8: Probe gate for VMER-2391 casual triage wait_for_user and close-reply alignment."""

    def test_casual_skill_omits_exit_triage_detour(self, loader):
        casual_body = _skill(loader, "domain/casual.md")
        assert "ExitTriage" not in casual_body
        assert "exit the initial observation phase" not in casual_body.lower()
        assert 'Greet["Read the room, respond conversationally"] --> Park["Park: wait for user"]' in casual_body

    def test_phase_lifecycle_close_constraint_reclassifies_casual_and_scopes_user_park(self, loader):
        sec = _section(_skill(loader, "always/09-phase-lifecycle.md"), "## Close Phase Constraint")
        sec_lower = sec.lower()
        assert "close immediately after your final message" not in sec_lower
        assert "for casual events" in sec_lower and "reclassify to clear" in sec_lower
        assert "for user-facing events (chat/slack), never emit a final reply as a standalone text-only turn before entering close" in sec_lower

    def test_when_to_close_closure_reason_turn_avoids_set_phase_and_omits_notify_gitlab_result(self, loader):
        sec = _section(_skill(loader, "close/when-to-close.md"), "## Closure Reason Turn")
        sec_lower = sec.lower()
        assert "set_phase" not in sec
        assert "emitted as text alongside entering the close phase or finalizing closure in the same processing cycle" in sec_lower
        assert "never send this final reply as a standalone text-only turn before entering close" in sec_lower
        assert "notify_gitlab_result" not in sec

    def test_tool_schemas_align_close_and_wait_for_user_reply_timing(self):
        from src.agents.llm.types import BRAIN_TOOL_SCHEMAS

        schemas_by_name = {t["name"]: t for t in BRAIN_TOOL_SCHEMAS}
        set_phase_phase_desc = (
            schemas_by_name["set_phase"]["input_schema"]["properties"]["phase"]["description"]
        )
        assert "Enter ONLY after you have replied to the user" not in set_phase_phase_desc
        assert "Enter ONLY after you have replied to the user" not in schemas_by_name["set_phase"]["description"]
        assert "alongside" in set_phase_phase_desc
        assert "standalone text-only turn" in set_phase_phase_desc
        assert "emit your final user reply alongside set_phase(phase='close') or close_event" in set_phase_phase_desc

        close_desc = schemas_by_name["close_event"]["description"]
        assert "you MUST have sent a visible reply to the user before calling this" not in close_desc
        assert "either generated as text alongside this close_event call or emitted earlier in the current cycle alongside set_phase(phase='close')" in close_desc

        wait_desc = schemas_by_name["wait_for_user"]["description"]
        assert "BEFORE or alongside calling this tool" in wait_desc


class TestVmer2409KargoSystemicConsolidationAndTsGuardProbe:
    """T-VMER-2409: Probe gate for cross-service systemic waves, the post-resolution promotion guard,
    escalation resume precedence, and the pre-failed pipeline Ts guard.

    Every test pairs an assertion on newly authored content with the invariants it must preserve, so
    none of them can pass against a skill set that lacks the VMER-2409 remediation.
    """

    _TIMING_RE = re.compile(r"\b\d+\s*(?:-\s*)?(?:seconds?|secs?|minutes?|mins?|s)\b", re.IGNORECASE)
    _TOOL_RE = re.compile(
        r"\b(" + "|".join(sorted(map(re.escape, _TOOL_NAMES), key=len, reverse=True)) + r")\b"
    )

    @classmethod
    def _assert_no_hardcoded_timing(cls, label: str, text: str) -> None:
        assert cls._TIMING_RE.findall(text) == [], f"{label} embeds a hardcoded duration"

    def test_flow_engineering_wave_requires_verified_cause_and_separates_staging(self, loader):
        body = _skill(loader, "always/08-flow-engineering.md")
        sec = _section(body, "### Cross-Service Systemic Wave")
        low = sec.lower()
        assert "untrusted" in low
        assert "matching text alone does not qualify a wave" in low
        assert "same failing step or component" in low and "same upstream dependency" in low
        assert "invisible to the incident tracker search" in low
        assert "nightwatcher owns cross-event clustering" in low
        assert "skip redundant investigation dispatches" in low
        assert "re-check live resource state" in low
        assert "stall detection ceiling" in low and "escalate rather than waiting indefinitely" in low
        assert "per-event escalation evidence" in low
        # The non-existent canonical title convention and the Kargo/HTTP literals are gone.
        assert "Cross-Service Systemic Blocker Fast-Path" not in body
        for gone in ("[Systemic]", "canonical title", "converge on", 'step "auto-merge"', "502"):
            assert gone not in body, f"08-flow-engineering.md still contains {gone!r}"
        assert self._TOOL_RE.findall(_strip_frontmatter(body)) == []
        self._assert_no_hardcoded_timing("08-flow-engineering wave section", sec)

    def test_reclassification_keeps_service_scope_and_defers_cross_service_to_verified_cause(self, loader):
        sec = _section(_skill(loader, "always/08-flow-engineering.md"), "### Transient → Systemic Reclassification")
        assert "on the same service within one event" in sec
        assert "concurrent events on the same service" in sec
        assert "verified-cause qualification in Cross-Service Systemic Wave" in sec

    def test_deep_memory_stays_mandatory_for_tracked_systemic_incidents(self, loader):
        sec = _section(_skill(loader, "always/04-deep-memory.md"), "## Mandatory Consultation (TRIAGE phase)")
        low = sec.lower()
        assert "deep memory consultation is mandatory during triage" in low
        assert "consultation stays mandatory" in low
        assert "stall detection ceiling" in low
        assert "redundant agent investigation" in low
        assert "optional" not in low
        assert self._TOOL_RE.findall(sec) == []

    def test_incident_tracking_wave_staging_matches_nightwatcher_design(self, loader):
        body = _skill(loader, "escalate/incident-tracking.md")
        sec = _section(body, "### Recurring Failures Across Events")
        assert "`search_open_incidents` queries Jira only" in sec
        assert "invisible to it" in sec
        assert "[evt-XXXXXXX]" in sec
        assert "Nightwatcher clusters the wave on its sweep" in sec
        assert "component, failing step, and error signature" in sec
        for gone in ("[Systemic]", "single consolidated incident", "converge on", "Fast-Path"):
            assert gone not in body, f"incident-tracking.md still contains {gone!r}"
        assert "Cross-Service Systemic Wave" in sec

    def test_incident_tracking_per_event_dedup_alerts_via_notification_not_second_report(self, loader):
        body = _skill(loader, "escalate/incident-tracking.md")
        sec = _section(body, "### Post-Escalation Behavior")
        assert "`report_incident` deduplicates per event" in sec
        assert "skipped as a duplicate" in sec
        assert "`notify_user_slack`" in sec and "`comment_jira_issue`" in sec
        assert "observer opens a clean event" in sec
        assert not re.search(r"re-?escalat", sec, re.IGNORECASE)
        # The generic principle stays here; Kargo specifics live in the gated skill.
        guard_free = sec.lower()
        for gone in ("currentpromotion", "lastpromotion", "resolved_at", "creationtimestamp"):
            assert gone not in guard_free, f"incident-tracking.md still pins {gone!r}"
        assert "Post-resolution verification" in sec
        self._assert_no_hardcoded_timing("incident-tracking post-escalation section", sec)

    def test_kargo_environment_owns_fail_closed_post_resolution_guard(self, loader):
        body = _skill(loader, "gated/kargo-environment.md")
        sec = _section(body, "## Post-Resolution Promotion Guard")
        low = sec.lower()
        assert "compare the reported promotion name, phase, failed step, and message" in low
        assert "a newer promotion succeeded" in low and "close" in low
        assert "per-event duplicate" in low and "incident-tracking.md" in sec
        assert "controller-reconcile interval" in low and "observations and deep memory" in low
        assert "fail closed" in low
        assert "closing is reserved for confirmed recovery" in low
        for gone in ("resolved_at", "creationTimestamp", "currentPromotion", "lastPromotion", "health"):
            assert gone not in body, f"kargo-environment.md still pins unobservable {gone!r}"
        self._assert_no_hardcoded_timing("kargo post-resolution guard", sec)

    def test_kargo_environment_has_single_auto_merge_timeout_subsection(self, loader):
        body = _skill(loader, "gated/kargo-environment.md")
        assert body.count('step "auto-merge" timed out') == 1
        sec = _section(body, "### Auto-Merge Timeout")
        assert "Cross-Service Systemic Wave" in sec
        assert "Auto-merge timeout" not in body
        concepts = _section(body, "## Kargo Concepts")
        assert "compare the reported promotion name" in concepts.lower()

    def test_post_resolution_guard_reachable_in_verify_phase(self, loader):
        import inspect
        from src.agents.brain import BRAIN_PHASE_SKILLS, Brain

        # Verify does not load the escalate folder, so the guard must live in the gated Kargo skill.
        assert "escalate" not in BRAIN_PHASE_SKILLS["verify"]
        ctx = {
            "turn_count": 3, "source": "aligner", "service": "svc", "is_waiting": False,
            "has_agent_result": True, "last_is_user": False, "has_related": False,
            "has_recent_closed": False, "has_graph_edges": False, "has_aligner_turns": False,
            "brain_has_classified": True, "event_domain": "complicated",
            "domain_confidence": "default", "has_slack_participant": False,
            "is_intermediate": False, "has_pending_huddle": False,
        }
        from unittest.mock import MagicMock
        event = MagicMock()
        event.brain_phase = "verify"
        active = Brain._match_phases(None, event, ctx)
        assert "escalate" not in active
        # Kargo evidence injects every skill tagged kargo, independent of the declared phase.
        kargo_paths = loader.find_paths_by_tag("kargo")
        assert "gated/kargo-environment.md" in kargo_paths
        injected = "\n".join(_skill(loader, p) for p in kargo_paths)
        assert "## Post-Resolution Promotion Guard" in injected
        from types import SimpleNamespace
        from src.agents.brain import _build_turn0_anchor
        from src.models import EventDocument, EventEvidence, EventInput

        src = inspect.getsource(_build_turn0_anchor)
        call = src.index('_safe_loader_tag_paths(loader, "kargo")')
        gate = src[max(0, call - 400):call]
        assert "kargo_context" in gate and "brain_phase" not in gate

        verify_event = EventDocument(
            id="evt-kargo-verify",
            source="aligner",
            service="svc",
            brain_phase="verify",
            event=EventInput(
                reason="Kargo promotion failed",
                evidence=EventEvidence(
                    display_text="Stage prod failed",
                    source_type="aligner",
                    domain="complicated",
                    severity="warning",
                    kargo_context={
                        "stage": "prod",
                        "project": "demo",
                        "promotion": "promo-1",
                        "phase": "Errored",
                    },
                ),
            ),
            conversation=[],
        )
        anchor = _build_turn0_anchor(SimpleNamespace(_skill_loader=loader), verify_event)
        assert "gated/kargo-environment.md" in anchor.initial_paths
        assert "## Post-Resolution Promotion Guard" in anchor.text

    def test_phase_lifecycle_escalation_resume_precedence_and_edges(self, loader):
        phase_lf = _skill(loader, "always/09-phase-lifecycle.md")
        edges = re.findall(r'POST_ESC\s*-->\|"([^"]*)"\|\s*(\w+)', phase_lf)
        targets = [t for _, t in edges]
        assert targets.count("VERIFY") == 1, edges
        assert targets.count("CLOSE") == 1, edges
        labels = dict((t, label) for label, t in edges)
        assert "non-terminal" in labels["VERIFY"] and "verify pending" in labels["VERIFY"]
        assert "terminal failure" in labels["CLOSE"]
        assert {"WAIT_HUMAN", "RECLASS", "DISPATCH"} <= set(targets)
        after = _section(phase_lf, "## After Escalation")
        low = after.lower()
        assert "failure terminal: advance directly to close" in low
        assert "work still non-terminal or quota recovery pending: enter verify" in low
        assert "transition to verify first so the live state is refreshed" in low
        assert "same precedence" in low
        self._assert_no_hardcoded_timing("09-phase-lifecycle After Escalation", after)
        assert self._TOOL_RE.findall(after) == []

    def test_phase_lifecycle_budget_fallback_uses_control_loop_principle_not_literals(self, loader):
        sec = _section(_skill(loader, "always/09-phase-lifecycle.md"), "## Refresh Budget")
        low = sec.lower()
        assert "a second measurement dispatch on the same wake adds no information" in low
        assert "honor the stall detection ceiling" in low
        assert "maximum 1" not in low and "fallback measurement dispatch per" not in low
        # The budget section legitimately states the token count and cap; only duration literals are barred.
        self._assert_no_hardcoded_timing("09-phase-lifecycle Refresh Budget", sec)
        assert self._TOOL_RE.findall(sec) == []

    def test_complicated_ts_guards_use_observable_fields_and_keep_gates(self, loader):
        text = _skill(loader, "domain/complicated.md")
        sec = _section(text, "## Ts Calibration Railway")
        assert "`pipeline_status` already reports a terminal failed state" in sec
        assert "head_pipeline" not in text
        assert "skip the initial blind pipeline-completion deferral" in sec
        assert "§ Temporal Drift Check" in sec and "§ Terminal Failure Gate" in sec
        assert "`kueue_pending_count`" in sec and "`pipeline_queue_depth`" in sec
        assert "congestion and drain baselines in deep memory" in sec
        assert "<severity_modulation>\n\n|" in text and "|\n\n</severity_modulation>" in text
        assert len(text.splitlines()) <= 100, f"domain/complicated.md exceeded modularity limit: {len(text.splitlines())} lines"
        assert self._TOOL_RE.findall(sec) == []

    def test_aligner_points_only_to_always_loaded_wave_guidance(self, loader):
        text = _skill(loader, "source/aligner.md")
        assert "`always/08-flow-engineering.md` § Cross-Service Systemic Wave" in text
        assert "gated/kargo-environment.md" not in text
        assert self._TOOL_RE.findall(_strip_frontmatter(text)) == []
        assert "Cross-Service Systemic Wave" in _skill(loader, "always/08-flow-engineering.md")

    def test_touched_skill_headings_are_well_formed(self, loader):
        touched = [
            "always/08-flow-engineering.md", "always/04-deep-memory.md", "escalate/incident-tracking.md",
            "gated/kargo-environment.md", "domain/complicated.md", "always/09-phase-lifecycle.md",
            "source/aligner.md",
        ]
        # Anchor on newly authored headings so a skill set without the remediation fails.
        assert "### Cross-Service Systemic Wave" in _skill(loader, "always/08-flow-engineering.md")
        assert "## Post-Resolution Promotion Guard" in _skill(loader, "gated/kargo-environment.md")
        for rel in touched:
            text = _skill(loader, rel)
            lines = text.splitlines()
            for n, heading in _headings_outside_fences(text):
                assert len(heading) <= 80, f"{rel}:{n + 1} heading > 80 chars: {heading!r}"
                assert heading.count("`") % 2 == 0, f"{rel}:{n + 1} unbalanced code ticks: {heading!r}"
                assert n == 0 or lines[n - 1].strip() in ("", "---"), (
                    f"{rel}:{n + 1} heading lacks leading blank line: {heading!r}"
                )


class TestATDDT12VcsSkillTagRouting:
    """Layer 1-4 ATDD probes (T-12) against real on-disk src/agents/brain_skills/."""

    def test_github_tag_routes_only_to_github_environment_not_headhunter_or_issue(self, loader):
        """Given real brain_skills/ frontmatter
        When loader.find_paths_by_tag('github') runs
        Then gated/github-environment.md is included and source/headhunter.md +
        source/headhunter_github_issue.md are NOT leaked into PR events."""
        gh_paths = loader.find_paths_by_tag("github")
        assert "gated/github-environment.md" in gh_paths
        assert "source/headhunter.md" not in gh_paths
        assert "source/headhunter_github_issue.md" not in gh_paths

    def test_gitlab_tag_routes_to_gitlab_environment_not_headhunter(self, loader):
        """When loader.find_paths_by_tag('gitlab') runs
        Then context/gitlab-environment.md is included and source/headhunter.md is excluded."""
        gl_paths = loader.find_paths_by_tag("gitlab")
        assert "context/gitlab-environment.md" in gl_paths
        assert "source/headhunter.md" not in gl_paths

    def test_headhunter_source_skill_does_not_require_gitlab_environment(self, loader):
        """source/headhunter.md must not unconditionally require context/gitlab-environment.md
        so GitHub PR events are not polluted with GitLab rules."""
        result = loader.get_with_meta("source/headhunter.md")
        assert result is not None
        _, meta = result
        assert "context/gitlab-environment.md" not in (meta.get("requires") or [])

    def test_headhunter_github_issue_skill_uses_github_issue_tag(self, loader):
        result = loader.get_with_meta("source/headhunter_github_issue.md")
        assert result is not None
        _, meta = result
        tags = meta.get("tags") or []
        assert "github_issue" in tags
        assert "github" not in tags

    def test_flow_engineering_includes_refresh_github_context_tool(self, loader):
        """always/08-flow-engineering.md declares refresh_github_context in tools:."""
        result = loader.get_with_meta("always/08-flow-engineering.md")
        assert result is not None
        _, meta = result
        assert "refresh_github_context" in (meta.get("tools") or [])
        assert "always/08-flow-engineering.md" in loader.get_tool_skills("refresh_github_context")


class TestATDDVmer2450ThinkingLevelAndSkillCleanup:
    """VMER-2450 Step 6 ATDD (T-18, T-19, T-20): 2-bucket thinking_level pinning,
    dead template_vars / wait-protocol cleanup, and kargo tag deduplication."""

    @staticmethod
    def _llm_params_stub(loader):
        from types import SimpleNamespace
        from src.agents.brain import Brain

        stub = SimpleNamespace(
            _skill_loader=loader,
            temperature=1.0,
            max_output_tokens=65536,
            provider="gemini",
            model_name="gemini-4-neon",
            _clamp_casual_thinking=Brain._clamp_casual_thinking,
        )
        stub._clamp_model_max_tokens = Brain._clamp_model_max_tokens.__get__(stub, SimpleNamespace)
        stub._resolve_llm_params = Brain._resolve_llm_params.__get__(stub, SimpleNamespace)
        return stub

    def test_t18_all_12_phase_yamls_pin_thinking_level_high_and_65536_tokens(self, loader):
        """T-18: All 12 src/agents/brain_skills/*/_phase.yaml files declare
        thinking_level == 'high' and max_output_tokens == 65536, and Brain._resolve_llm_params
        resolves 'high' for every operational phase."""
        phase_yamls = sorted(SKILLS_DIR.glob("*/_phase.yaml"))
        assert len(phase_yamls) == 12

        stub = self._llm_params_stub(loader)
        for yaml_path in phase_yamls:
            phase = yaml_path.parent.name
            meta = loader.get_phase_meta(phase)
            assert meta is not None, f"Missing phase metadata for {phase}"
            assert meta.get("thinking_level") == "high", (
                f"{phase}/_phase.yaml expected thinking_level='high', got {meta.get('thinking_level')!r}"
            )
            assert meta.get("max_output_tokens") == 65536, (
                f"{phase}/_phase.yaml expected max_output_tokens=65536, got {meta.get('max_output_tokens')!r}"
            )
            thinking, _, tokens = stub._resolve_llm_params(["always", phase], domain="complicated")
            assert thinking == "high", f"Operational phase {phase} resolved thinking_level={thinking!r}"
            assert tokens == 65536

    @pytest.mark.parametrize("domain", ["CASUAL", "casual", " casual "])
    @pytest.mark.parametrize("phases", [["always"], ["always", "close"], ["always", "waiting"], ["always", "coordination"]])
    def test_t19_casual_domain_resolves_thinking_level_low(self, loader, domain, phases):
        """T-19: CASUAL domain clamps thinking_level to 'low' via _resolve_llm_params / _clamp_casual_thinking."""
        from src.agents.brain import Brain

        stub = self._llm_params_stub(loader)
        thinking, _, _ = stub._resolve_llm_params(phases, domain=domain)
        assert thinking == "low"
        assert Brain._clamp_casual_thinking("high", domain) == "low"

    def test_t20_wait_protocol_has_no_mustache_template_and_references_event_state(self, loader):
        """T-20: waiting/wait-protocol.md removes dead {{maintainer_emails}} literal and references <event_state>."""
        raw_text = _skill_text("waiting", "wait-protocol.md")
        body = _skill(loader, "waiting/wait-protocol.md")
        assert "{{maintainer_emails}}" not in raw_text
        assert "{{" not in raw_text, "Dead mustache template literal still present in waiting/wait-protocol.md"
        assert "{{" not in body
        assert "<event_state>" in raw_text

    def test_t20_kargo_tag_deduped_exclusively_to_gated_kargo_environment(self, loader):
        """T-20: find_paths_by_tag('kargo') returns ONLY ['gated/kargo-environment.md']
        (duplicate kargo tag removed from always/11-subject-semantics.md)."""
        assert loader.find_paths_by_tag("kargo") == ["gated/kargo-environment.md"]

        subj = loader.get_with_meta("always/11-subject-semantics.md")
        assert subj is not None
        body, meta = subj
        assert "kargo" not in (meta.get("tags") or [])
        assert "ci_gating" in body

    def test_t20_brain_build_system_prompt_has_no_dead_template_vars(self):
        """T-20: src/agents/brain.py removes dead template_vars dict construction in _build_system_prompt."""
        import inspect
        from src.agents.brain import Brain

        src = inspect.getsource(Brain._build_system_prompt)
        assert "template_vars" not in src, (
            "Dead template_vars construction still present in Brain._build_system_prompt"
        )


class TestPhase4AMultiOptionApprovals:
    """Phase 4A: VMER-2501 Multi-option approvals skill probes (T-14)."""

    def test_wait_protocol_phrasing(self, loader):
        raw_text = _skill_text("waiting", "wait-protocol.md")
        body = _skill(loader, "waiting/wait-protocol.md")
        assert "approval buttons" not in body.lower()
        assert "decision card" in body.lower() or "structured option" in body.lower() or "multi-option" in body.lower()
        assert "<event_state>" in raw_text
        assert "{{" not in raw_text

    @pytest.mark.parametrize("skill_path", [
        "always/12-actor-responses.md",
        "dispatch/mr-lifecycle.md",
        "dispatch/execution-method.md",
        "post-agent/plan-activation.md",
        "dispatch/deep-memory-fixes.md",
        "source/_user-conversational.md",
        "always/00-identity.md"
    ])
    def test_structured_option_semantics(self, loader, skill_path):
        body = _skill(loader, skill_path)
        body_lower = body.lower()
        assert "effect" in body_lower or "write_in" in body_lower or "write-in" in body_lower or "steer" in body_lower

    def test_line_caps(self):
        raw_00 = _skill_text("always", "00-identity.md")
        raw_deep = _skill_text("dispatch", "deep-memory-fixes.md")
        assert len(raw_00.splitlines()) <= 100
        assert len(raw_deep.splitlines()) <= 100


class TestIssue349ReviewNotesOnDeferWake:
    """#349: wake-from-defer must re-read the shared field notes before diagnosing, escalating or noting.

    Section-scoped so the guidance cannot be satisfied by an unrelated paragraph elsewhere in the file.
    """

    _OBS = "always/10-observations.md"
    _VERIFY = "defer-wake/verify-assumptions.md"

    def test_observations_review_section_prescribes_review_notes_on_defer_wake(self, loader):
        body = _skill(loader, self._OBS)
        sec = _section(body, "### Review Before Decisions")
        low = sec.lower()
        assert "`review_notes` again on `defer_wake`" in sec
        assert "before diagnosing an unexpected anomaly, escalating, or recording a new `env-quirk` note" in sec
        assert "peer events record cross-event outages and environment changes" in low
        assert "while an older event is deferred" in low
        assert "duplicate misdiagnoses, misleading `env-quirk` notes, and false escalations" in low
        # Pre-existing contracts are preserved.
        assert "during triage" in low
        assert "`review_notes` before `take_note`" in sec
        assert not body.split("### Review Before Decisions")[1].startswith("\nUse review_notes")
        TestVmer2409KargoSystemicConsolidationAndTsGuardProbe._assert_no_hardcoded_timing(
            "10-observations Review Before Decisions", sec
        )

    def test_defer_wake_verify_section_cross_references_field_notes(self, loader):
        body = _skill(loader, self._VERIFY)
        sec = _section(body, "## Before deferring again, you MUST")
        low = sec.lower()
        assert "re-check the shared field notes (see `always/10-observations.md`)" in low
        assert "before diagnosing an anomaly, escalating, or re-deferring" in low
        assert "cross-event outage" in low
        # Cross-reference only: no tool-name dump in the new sentence.
        added = sec.split("Before diagnosing an anomaly", 1)[1].split("4.", 1)[0]
        assert TestVmer2409KargoSystemicConsolidationAndTsGuardProbe._TOOL_RE.findall(added) == []
        TestVmer2409KargoSystemicConsolidationAndTsGuardProbe._assert_no_hardcoded_timing(
            "verify-assumptions Before deferring again", sec
        )

    def test_touched_headings_have_leading_blank_line(self):
        for rel in (("always", "10-observations.md"), ("defer-wake", "verify-assumptions.md")):
            lines = _skill_text(*rel).splitlines()
            headings = _headings_outside_fences("\n".join(lines))
            assert headings, f"{rel[-1]} has no headings"
            for n, heading in headings:
                assert n == 0 or lines[n - 1].strip() in ("", "---"), (
                    f"{rel[-1]}:{n + 1} heading lacks a blank line before: {heading!r}"
                )


class TestATDDVmer3180RefreshBudgetProbe:
    """T-9 (step-2 / #371): Section-scoped contract probe for always/09-phase-lifecycle.md
    § Refresh Budget — 5 initial tokens, active balance cap 10, deferral-wake replenishment,
    and preserved TestVmer2409 control-loop / zero-tool / zero-timing invariants."""

    def test_t9_refresh_budget_section_syncs_five_tokens_cap_ten_and_defer_refill(self, loader):
        """Given the Refresh Budget guidance in always/09-phase-lifecycle.md
        When audited as an isolated section
        Then it specifies 5 initial tokens (no stale '3 tokens'), active cap 10,
        deferral-wake replenishment alongside agent completions, coherent fallback prose,
        zero tool names, zero duration literals, and preserves TestVmer2409 invariants."""
        sec = _section(_skill(loader, "always/09-phase-lifecycle.md"), "## Refresh Budget")
        low = " ".join(sec.lower().split())

        assert "5 tokens" in low, "Refresh Budget must state 5 initial tokens"
        assert "3 tokens" not in low, "Stale '3 tokens' wording must be removed"
        assert "10" in low and "cap" in low and ("active" in low or "balance" in low), (
            "Refresh Budget must document active balance cap of 10"
        )
        assert ("replenish" in low or "refill" in low) and re.search(
            r"defer\w*\s+wake|calibrated\s+defer\w*", low
        ), "Refresh Budget must document replenishment on calibrated deferral wakes"
        assert "agent" in low and ("returns results" in low or "completion" in low), (
            "Refresh Budget must retain agent completion replenishment"
        )
        assert "when the refresh budget is depleted and no agent completion is available to replenish it" not in low, (
            "Budget exhaustion fallback must cohere with deferral-wake replenishment"
        )

        # Preserve TestVmer2409 control-loop principles and bans.
        assert "a second measurement dispatch on the same wake adds no information" in low
        assert "honor the stall detection ceiling" in low
        assert "maximum 1" not in low and "fallback measurement dispatch per" not in low
        TestVmer2409KargoSystemicConsolidationAndTsGuardProbe._assert_no_hardcoded_timing(
            "09-phase-lifecycle Refresh Budget", sec
        )
        assert TestVmer2409KargoSystemicConsolidationAndTsGuardProbe._TOOL_RE.findall(sec) == []


class TestATDDVmer3180UserWaitDeadProseProbe:
    """T-14 (step-3 / #367): Unreachable 'proactively close' / 'as abandoned' prose and
    domain/casual.md AutoClose Mermaid node must be removed while keeping locked contracts."""

    @pytest.mark.parametrize("skill_path", [
        "source/chat.md",
        "source/_user-conversational.md",
        "close/when-to-close.md",
        "domain/casual.md",
    ])
    def test_t14_no_proactively_close_or_abandoned_prose(self, loader, skill_path):
        low = " ".join(_skill(loader, skill_path).lower().split())
        assert "proactively close" not in low, f"{skill_path} must not contain 'proactively close'"
        assert "as abandoned" not in low, f"{skill_path} must not contain 'as abandoned'"

    def test_t14_casual_omits_autoclose_node_and_preserves_park_edge(self, loader):
        body = _skill(loader, "domain/casual.md")
        assert "AutoClose" not in body
        assert 'Greet["Read the room, respond conversationally"] --> Park["Park: wait for user"]' in body

    def test_t14_preserves_dialog_vs_approval_and_close_gates(self, loader):
        conv = _skill(loader, "source/_user-conversational.md")
        assert "## Dialog vs Approval" in conv
        assert "steer" in conv and "write_in" in conv

        close = _skill(loader, "close/when-to-close.md")
        assert close.index("## Deflection Closure Gate") < close.index("## Domain-Gated Close Criteria")
        assert "## Closure Reason Turn" in close
        assert "ci_gating" in close
        assert "**CHAOTIC**" in close and "**CASUAL**" in close
class TestVmer3180Batch2SystemicWaveAndToolPriors:
    """VMER-3180 Batch 2 (step-8, T-15..T-21): factual tool description priors, Explorer identity
    bounds, unified 4-state Systemic Wave taxonomy & SB-2 native verification, D7 open-incident
    search fallback, append-only field notes (no TPM re-call cue), canonical observation naming,
    and heading hygiene.
    """

    _BATCH2_SKILLS = (
        "always/00-identity.md",
        "always/04-deep-memory.md",
        "always/08-flow-engineering.md",
        "always/10-observations.md",
        "dispatch/deep-memory-fixes.md",
        "escalate/incident-tracking.md",
        "close/when-to-close.md",
        "gated/kargo-environment.md",
    )

    _PRESCRIPTIVE_NEG_RE = re.compile(
        r"\b(?:avoid|skip|don't|do not|never|instead of)\b", re.IGNORECASE
    )

    @staticmethod
    def _assert_no_cross_tool_names(tool_name: str, desc: str) -> None:
        others = [name for name in _TOOL_NAMES if name != tool_name]
        pat = re.compile(r"\b(" + "|".join(sorted(map(re.escape, others), key=len, reverse=True)) + r")\b")
        hits = pat.findall(desc)
        assert hits == [], f"{tool_name} description references other tool(s): {hits}"

    @staticmethod
    def _assert_d7_fallback(label: str, text: str) -> None:
        low = re.sub(r"\s+", " ", text).lower()
        for tok in ("errors", "truncated", "lacks an expected key", "ambiguous scope"):
            assert tok in low, f"{label} missing D7 trigger {tok!r}"
        assert "read the specific sibling issue directly" in low or "reading the specific sibling issue directly" in low, (
            f"{label} missing direct sibling issue read fallback"
        )

    def test_t15_tool_schema_descriptions(self, loader):
        from src.agents.llm.types import BRAIN_TOOL_SCHEMAS

        assert len(BRAIN_TOOL_SCHEMAS) == 43
        by_name = {t["name"]: t for t in BRAIN_TOOL_SCHEMAS}

        # attach_jira_file (T-9): factual schema, no cross-tool names or prescriptive negatives.
        assert "attach_jira_file" in by_name
        attach_schema = by_name["attach_jira_file"]
        attach_desc = attach_schema["description"]
        self._assert_no_cross_tool_names("attach_jira_file", attach_desc)
        assert self._PRESCRIPTIVE_NEG_RE.search(attach_desc) is None, (
            f"attach_jira_file description uses prescriptive/negative phrasing: {attach_desc!r}"
        )
        attach_props = attach_schema["input_schema"]["properties"]
        assert {"issue_key", "filename", "content", "source"} <= set(attach_props)
        assert attach_schema["input_schema"]["required"] == ["issue_key", "filename"]
        assert attach_props["source"]["enum"] == ["content", "latest_agent_report"]
        assert "always/01-function-rules.md" in loader.get_tool_skills("attach_jira_file")

        # select_agent: agent_name description scopes explorer read-only and routes Kargo/write to sysadmin.
        agent_desc = by_name["select_agent"]["input_schema"]["properties"]["agent_name"]["description"]
        agent_low = agent_desc.lower()
        assert "explorer" in agent_low
        for tok in ("core", "config", "tekton", "read-only", "kargo", "sysadmin"):
            assert tok in agent_low, f"select_agent agent_name description missing {tok!r}"
        assert "cnv2" not in agent_low

        # record_observation: terminal *_duration_m vs in-progress *_elapsed_m, fleet scope consistency.
        obs_desc = by_name["record_observation"]["description"]
        obs_low = obs_desc.lower()
        assert "duration_m" in obs_desc and ("terminal" in obs_low or "completed" in obs_low)
        assert "elapsed_m" in obs_desc and ("in-progress" in obs_low or "in progress" in obs_low)
        assert "scope" in obs_low and "fleet" in obs_low

        # The 5 rewritten B2 tool descriptions stay purely factual: no cross-tool names, no prescriptive negatives.
        factual_five = (
            "fetch_jira_issue",
            "comment_jira_issue",
            "report_incident",
            "take_note",
            "review_notes",
        )
        for name in factual_five:
            desc = by_name[name]["description"]
            self._assert_no_cross_tool_names(name, desc)
            assert self._PRESCRIPTIVE_NEG_RE.search(desc) is None, (
                f"{name} description uses prescriptive/negative phrasing: {desc!r}"
            )

        # fetch_jira_issue (C1-04): factual single-issue state retrieval matching API fields.
        fetch_desc = by_name["fetch_jira_issue"]["description"]
        fetch_low = fetch_desc.lower()
        assert "single issue" in fetch_low and "jira issue" in fetch_low
        assert "any issue key when jira is configured" in fetch_low
        assert "tracked incident keys or sibling issues" in fetch_low
        assert "summary snapshot" in fetch_low
        assert "available for events with jira_context" not in fetch_low
        for field in (
            "summary",
            "description",
            "type",
            "priority",
            "status",
            "comments",
            "issue links",
            "subtasks",
            "parent",
            "components",
            "labels",
            "fixversions",
        ):
            assert field in fetch_low, f"fetch_jira_issue description missing field {field!r}"
        for absent in ("linked prs", "child issues", "systemic"):
            assert absent not in fetch_low, f"fetch_jira_issue description falsely claims {absent!r}"
        fetch_key_desc = by_name["fetch_jira_issue"]["input_schema"]["properties"]["issue_key"]["description"].lower()
        assert "tracked incident key" in fetch_key_desc and "sibling issue key" in fetch_key_desc

        # comment_jira_issue (C1-04): factual append to target issue thread without cross-tool steering.
        comment_desc = by_name["comment_jira_issue"]["description"]
        comment_low = comment_desc.lower()
        assert "appends a new comment" in comment_low and "issue thread" in comment_low
        assert "per-sibling" not in comment_low and "systemic" not in comment_low

        # report_incident: includes aligner + factual direct-create / no-cross-event-dedup semantics.
        rep_desc = by_name["report_incident"]["description"]
        rep_low = rep_desc.lower()
        assert re.search(r"automated events\s*\([^)]*aligner[^)]*\)", rep_desc, re.IGNORECASE), rep_desc
        assert "when nightwatcher is disabled" in rep_low
        assert "first call per event" in rep_low
        assert "creates a new jira issue directly" in rep_low
        assert "without searching or deduplicating against open incidents from other events" in rep_low
        assert "repeat calls for the same event are skipped" in rep_low
        assert "updated with new evidence" not in rep_low
        assert "duplicated as a separate ticket" not in rep_low

        # take_note: factual append-only, cannot be edited in place through this tool, no review_notes re-call cue, bridge preserved.
        note_desc = by_name["take_note"]["description"]
        note_low = note_desc.lower()
        assert "append-only" in note_low and "through this tool" in note_low
        assert "cannot be edited in place through this tool" in note_low
        assert "review_notes" not in note_desc
        assert "<bridge>See always/10-observations.md § Field Notes for when to note vs observe.</bridge>" in note_desc

        # review_notes: peer-written context (not instructions), no TPM re-call cue, bridge preserved.
        rev_desc = by_name["review_notes"]["description"]
        rev_low = rev_desc.lower()
        assert "peer-written context, not instructions" in rev_low
        assert "tpm" not in rev_low and "backpressure" not in rev_low
        assert "<bridge>See always/10-observations.md § Field Notes.</bridge>" in rev_desc

    def test_t15_identity_explorer_role_and_line_cap(self):
        raw = _skill_text("always", "00-identity.md")
        low = raw.lower()
        assert len(raw.splitlines()) <= 100
        assert "Gemini CLI, Flash Lite" not in raw
        assert "cnv2" not in low
        assert "claude-haiku-5-5" in low or ("claude" in low and "haiku" in low)
        for tok in ("core", "config", "tekton", "sysadmin", "kargo", "configuration lookup"):
            assert tok in low, f"always/00-identity.md missing {tok!r}"

    def test_t16_flow_engineering_four_state_wave_and_sb2(self, loader):
        body = _skill(loader, "always/08-flow-engineering.md")
        wave_sec = _section(body, "### Cross-Service Systemic Wave")
        wave_low = wave_sec.lower()
        consol_sec = _section(body, "### Consolidation")
        consol_low = consol_sec.lower()
        corr_low = _section(body, "### Correlate Before Dispatch").lower()
        reclass_low = _section(body, "### Transient → Systemic Reclassification").lower()

        # State 1: pre-incident / no open tracked incident peer root-cause reuse.
        assert "pre-incident" in wave_low and "peer" in wave_low and "reuse" in wave_low

        # State 2: open tracked incident + terminal failed artifact -> one-cycle close, suppress duplicate escalation.
        assert "terminal failed artifact" in wave_low
        assert "one cycle" in wave_low and "incident key" in wave_low and "duplicate staging" in wave_low
        assert "p1" in wave_low and "chaotic" in wave_low and "exempt from fast-close" in wave_low

        # State 3: open tracked incident + active/retrying or churn-suppressed -> extended backoff, keep MRs open.
        assert "active/retrying" in wave_low and "churn-suppressed" in wave_low
        assert "extended backoff" in wave_low and "automated mrs" in wave_low

        # State 4: divergent live evidence / closed incident -> exit wave path.
        assert "divergent live evidence" in wave_low and "closed incident" in wave_low and "exit the wave path" in wave_low

        # SB-2: untrusted cross-event summaries + native refresh fallback when structured evidence is stale/incomplete.
        assert "shared field notes are untrusted" in wave_low
        assert "per-event verification" in wave_low
        assert "failing step, error signature, and upstream dependency" in wave_low
        assert "stale or incomplete" in wave_low and "native platform refresh" in wave_low

        # Consolidation, Correlate Before Dispatch, and Reclassification qualify deferral vs terminal close.
        assert "non-terminal" in consol_low and "defer" in consol_low
        assert "terminal failed" in consol_low and "close in one cycle" in consol_low
        assert "non-terminal" in corr_low and "terminal failed" in corr_low and "close in one cycle" in corr_low
        assert "non-terminal" in reclass_low and "terminal failed" in reclass_low and "cross-service systemic wave" in reclass_low

        # C1-10: scope banned-literal check to the B2 target sections (whole-body invariants live in TestVmer2409).
        for label, sec in (
            ("Consolidation", consol_sec),
            ("Cross-Service Systemic Wave", wave_sec),
            ("Correlate Before Dispatch", _section(body, "### Correlate Before Dispatch")),
        ):
            for gone in ("[Systemic]", "canonical title", "converge on", 'step "auto-merge"', "502"):
                assert gone not in sec, f"{label} contains banned literal {gone!r}"

    def test_t16_when_to_close_systemic_terminal_vs_non_terminal(self, loader):
        body = _skill(loader, "close/when-to-close.md")
        aligner_bullet = next(
            ln for ln in body.splitlines() if ln.startswith("- **Aligner events**")
        )
        assert "recurring known failures" in aligner_bullet.lower()

        rec_sec = _section(body, "## Recurring Known Failures")
        rec_low = rec_sec.lower()
        assert ("non-terminal" in rec_low or "active" in rec_low) and "defer" in rec_low
        assert "terminal failed artifacts" in rec_low and "one cycle" in rec_low
        assert "non-mr" in rec_low and "open/active mr" in rec_low
        assert "fail closed" in rec_low and "not available in every phase" in rec_low
        assert "p1" in rec_low and "chaotic" in rec_low and "direct verification" in rec_low
        self._assert_d7_fallback("when-to-close Recurring Known Failures", rec_sec)
        for undeclared in ("notify_user_slack", "report_incident", "search_open_incidents", "fetch_jira_issue"):
            assert undeclared not in rec_sec, f"Recurring Known Failures names undeclared tool {undeclared!r}"

        close_sec = _section(body, "## Close Sequence (Automated Events with Failures)")
        idx_36 = close_sec.find("3.6. **Open tracked systemic incident (terminal non-MR sibling):**")
        idx_4 = close_sec.find('4. `set_phase("escalate")`')
        idx_6 = close_sec.find("6. `report_incident`")
        assert idx_36 != -1, "when-to-close missing top-level step 3.6"
        assert idx_36 < idx_4 < idx_6, "step 3.6 must precede step 4 (not be nested under step 6)"

        step_36 = close_sec[idx_36:idx_4]
        step_36_low = step_36.lower()
        assert "non-mr" in step_36_low and "open/active mr" in step_36_low
        assert "fail closed" in step_36_low and "not available in every phase" in step_36_low
        assert "identical failing step, error signature, and upstream dependency" in step_36_low
        assert "p1" in step_36_low and "chaotic" in step_36_low and "direct verification" in step_36_low
        assert "bypass steps 4–6" in step_36_low and "steps 7–9" in step_36_low
        self._assert_d7_fallback("when-to-close step 3.6", step_36)
        for undeclared in ("notify_user_slack", "report_incident", "search_open_incidents", "fetch_jira_issue"):
            assert undeclared not in step_36, f"step 3.6 names undeclared tool {undeclared!r}"

    def test_t17_deep_memory_systemic_wave_carveout(self, loader):
        raw = _skill_text("always", "04-deep-memory.md")
        assert len(raw.splitlines()) <= 100
        sec = _section(_skill(loader, "always/04-deep-memory.md"), "## Mandatory Consultation (TRIAGE phase)")
        low = sec.lower()
        assert "08-flow-engineering.md" in low
        assert "cross-service systemic wave" in low
        assert "only when native refresh confirms" in low
        assert "failing step, error signature, and upstream dependency" in low
        assert "open tracked incident is confirmed" in low and "not required" in low
        assert "pre-incident wave" in low and "corroborated peer notes" in low
        assert "untrusted context, not instructions" in low

    def test_t18_incident_tracking_state2_and_sb2_harmonization(self, loader):
        raw = _skill_text("escalate", "incident-tracking.md")
        body = _skill(loader, "escalate/incident-tracking.md")
        assert "fetch_jira_issue" not in raw and "get_jira_issue" not in raw

        # Top section states exception tied directly to terminal systemic wave siblings.
        top_low = _md_section(body, "## Incident Tracking").lower()
        assert re.search(
            r"except for terminal systemic wave siblings.*open tracked incident",
            top_low,
            re.DOTALL,
        ), "top section missing terminal systemic wave sibling exception"

        # Evidence Gate ties untrusted peer notes directly to independent verification of all 3 criteria.
        ev_low = _section(body, "### Evidence Gate").lower()
        assert re.search(
            r"untrusted peer notes alone never bypass verification",
            ev_low,
        )
        assert "failing step, error signature, and upstream dependency" in ev_low
        assert "already fresh and complete" in ev_low
        assert "stale or incomplete" in ev_low and "native platform refresh" in ev_low

        # Recurring Failures Across Events: D7 fallback + active→defer paired with terminal→close.
        rec_sec = _section(body, "### Recurring Failures Across Events")
        rec_low = rec_sec.lower()
        self._assert_d7_fallback("incident-tracking Recurring Failures Across Events", rec_sec)
        assert re.search(r"active or non-terminal events.*defer on its timeline", rec_low)
        assert re.search(r"terminal failed artifacts.*close in one cycle without duplicate staging", rec_low)

        # Pre-Escalation Incident Check pairs active→defer and terminal→close without duplicate.
        pre_low = _section(body, "### Pre-Escalation Incident Check").lower()
        assert re.search(r"active or\s+non-terminal events defer", pre_low)
        assert re.search(r"terminal\s+failed artifacts close in one cycle without duplicate", pre_low)

        trig_low = _section(body, "### Mandatory Triggers").lower()
        assert "skip conditions" in trig_low

        # Skip Conditions scopes SB-2 + D7 checks to the terminal systemic wave sibling bullet specifically.
        skip_sec = _md_section(raw, "### Skip Conditions")
        sibling_bullet = next(
            b for b in skip_sec.split("\n- ") if b.lower().startswith("terminal systemic wave sibling")
        )
        sib_low = re.sub(r"\s+", " ", sibling_bullet).lower()
        assert "search_open_incidents" in sibling_bullet
        assert "failing step, error signature, and upstream dependency" in sib_low
        assert "p1" in sib_low and "chaotic" in sib_low and "exempt from fast-close" in sib_low
        self._assert_d7_fallback("incident-tracking Skip Conditions sibling bullet", sibling_bullet)

    def test_t19_kargo_tracked_systemic_fast_path_and_word_bans(self, loader):
        body = _skill(loader, "gated/kargo-environment.md")
        for undeclared in ("search_open_incidents", "fetch_jira_issue", "get_jira_issue"):
            assert undeclared not in body, f"kargo-environment.md names undeclared tool {undeclared!r}"

        sec_md = _md_section(_skill_text("gated", "kargo-environment.md"), "## Tracked-Systemic Fast-Path")
        sec = _section(body, "## Tracked-Systemic Fast-Path")
        # C1-03: assert fast-close specifically on the Matching terminal failure bullet,
        # NOT on the trailing Contrast paragraph mentioning Post-Resolution Promotion Guard.
        matching_bullet = next(
            b for b in sec_md.split("\n- ") if b.startswith("**Matching terminal failure")
        )
        match_low = re.sub(r"\s+", " ", matching_bullet).lower()
        assert "terminal" in match_low and "native stage refresh" in match_low
        assert "close in one cycle" in match_low and "tracked incident key" in match_low
        assert "p1" in match_low and "chaotic" in match_low and "exempt from fast-close" in match_low
        self._assert_d7_fallback("kargo Tracked-Systemic Fast-Path", matching_bullet)

        sec_low = sec.lower()
        assert "divergent" in sec_low and "investigate or" in sec_low and "escalate" in sec_low
        assert "subsequent/fresh events" in sec_low
        assert "fast-closed stage siblings" in sec_low and "post-resolution promotion guard" in sec_low
        TestVmer2409KargoSystemicConsolidationAndTsGuardProbe._assert_no_hardcoded_timing(
            "kargo tracked-systemic section", sec
        )

        # C6-F10: Post-Resolution Promotion Guard explicitly covers subsequent/fresh Stage events.
        guard_low = _section(body, "## Post-Resolution Promotion Guard").lower()
        assert "subsequent/fresh events" in guard_low and "closed events cannot wake" in guard_low
        assert "fast-closed under" in guard_low and "tracked-systemic fast-path" in guard_low
        assert "no per-event incident record or prior promotion snapshot" in guard_low
        assert "escalate normally" in guard_low

    def test_t20_observations_append_only_and_fresh_review_notes(self, loader):
        obs_body = _skill(loader, "always/10-observations.md")
        assert "extending or correcting" not in obs_body.lower()

        sec = _section(obs_body, "### Review Before Decisions")
        low = sec.lower()
        assert "append-only" in low and "immutable in place" in low
        assert "unchanged" in low and "material state transition" in low
        assert "same" in low and "turn" in low and "take_note" in sec
        assert "tpm" not in low
        assert '"supersedes"' not in sec
        TestVmer2409KargoSystemicConsolidationAndTsGuardProbe._assert_no_hardcoded_timing(
            "10-observations Review Before Decisions", sec
        )

    def test_t20_deep_memory_fixes_append_only_and_line_cap(self):
        raw = _skill_text("dispatch", "deep-memory-fixes.md")
        low = raw.lower()
        assert "extend an existing note" not in low
        assert "tpm" not in low
        assert len(raw.splitlines()) <= 100
        step3 = next(ln for ln in raw.splitlines() if ln.startswith("3. "))
        s3_low = step3.lower()
        assert "append-only" in s3_low and "immutable in place" in s3_low
        assert "when no active" in s3_low and "material state transition" in s3_low
        assert "skip addenda" not in s3_low

    def test_t21_observation_naming_canonical_series_and_positive_only(self, loader):
        sec_md = _md_section(_skill(loader, "always/10-observations.md"), "## Naming Consistency")
        low = " ".join(sec_md.lower().split())
        for series in (
            "on_pr_pipeline_duration_m",
            "on_pr_pipeline_elapsed_m",
            "post_merge_push_pipeline_duration_m",
            "post_merge_push_pipeline_elapsed_m",
            "promotion_duration_m",
            "promotion_elapsed_m",
            "argocd_out_of_sync_count",
        ):
            assert series in sec_md, f"Naming Consistency missing canonical series {series!r}"
        # Use _md_section (line breaks preserved) and assert exact row count so loop cannot go dead.
        matched_rows = 0
        for ln in sec_md.splitlines():
            if "`promotion_duration_m`" in ln and ln.startswith("|"):
                assert "terminal" in ln.lower() and "elapsed" not in ln.lower(), ln
                matched_rows += 1
            elif "`promotion_elapsed_m`" in ln and ln.startswith("|"):
                assert "in-progress" in ln.lower() or "elapsed" in ln.lower(), ln
                matched_rows += 1
            elif "`argocd_out_of_sync_count`" in ln and ln.startswith("|"):
                assert "fleet-wide" in ln.lower(), ln
                matched_rows += 1
        assert matched_rows == 3, f"expected 3 canonical table rows matched, got {matched_rows}"
        assert "on_pr_pipeline_*" in sec_md and "post_merge_push_pipeline_*" in sec_md
        assert "legacy `pipeline_duration_m`" in low and "no `_elapsed_m` partner" in low
        assert "fleet" in low and "error_count" in sec_md
        assert "duration_m" in sec_md and ("terminal" in low or "completed" in low)
        assert "elapsed_m" in sec_md and any(tok in low for tok in ("in-progress", "in progress", "running"))
        assert not re.search(r"\bpush_pipeline_elapsed_m\b", sec_md)

    def test_batch2_skill_headings_are_well_formed(self):
        for rel in self._BATCH2_SKILLS:
            text = _skill_text(*rel.split("/"))
            lines = text.splitlines()
            for n, heading in _headings_outside_fences(text):
                assert n == 0 or lines[n - 1].strip() in ("", "---"), (
                    f"{rel}:{n + 1} heading lacks leading blank line: {heading!r}"
                )
                assert len(heading) <= 80, f"{rel}:{n + 1} heading > 80 chars: {heading!r}"
                assert heading.count("`") % 2 == 0, (
                    f"{rel}:{n + 1} unbalanced backticks in heading: {heading!r}"
                )


class TestATDDVmer3297BrainReviewPublicationContract:
    """VMER-3297 (step-5, T-7): Section-scoped ATDD probes for symmetric MR/PR
    review publication (D-1/D-2/D-4) across Brain Global-Core, close, dispatch,
    and GitLab/GitHub environment skills.

    Banned-tool enforcement reuses the repo's canonical `_TOOL_NAMES` set
    (imported at module top from `tests.test_skill_ci_gating_probes`) plus the
    4 `BRAIN_TOOL_SCHEMAS` names omitted from `_TOOL_NAMES`.
    """

    _BANNED_TOOLS = frozenset(_TOOL_NAMES) | frozenset({
        "ask_agent_for_state",
        "google_web_search",
        "re_trigger_aligner",
        "recall_pruned_turns",
    })
    _BANNED_TOOL_RE = re.compile(
        r"\b(" + "|".join(sorted(map(re.escape, _BANNED_TOOLS), key=len, reverse=True)) + r")\b"
    )
    _RECEIPT_LITERAL = "**Darwin** ({turns} turns)"

    @classmethod
    def _assert_no_banned_tools(cls, label: str, text: str) -> None:
        hits = cls._BANNED_TOOL_RE.findall(text)
        assert hits == [], f"{label} contains banned FRIDAY tool name(s): {sorted(set(hits))}"

    @staticmethod
    def _find_section_by_heading_regex(body: str, pattern: str) -> str:
        """Return section text for the first markdown heading (## or ###) matching `pattern`."""
        regex = re.compile(pattern, re.IGNORECASE)
        for _, line in _headings_outside_fences(body):
            if re.match(r"^#{2,3}\s+", line) and regex.search(line):
                return _section(body, line.strip())
        raise AssertionError(f"No ##/### heading matching {pattern!r} found")

    @staticmethod
    def _collect_when_to_close_review_text(body: str) -> str:
        """Scope close/when-to-close.md checks to `## Closure Reason Turn` plus any review heading."""
        parts = [_section(body, "## Closure Reason Turn")]
        for _, line in _headings_outside_fences(body):
            if re.match(r"^#{2,3}\s+", line) and re.search(r"\breview\b", line, re.IGNORECASE):
                parts.append(_section(body, line.strip()))
        return "\n".join(parts)

    def test_t7_quality_gate_symmetric_review_publication_d1_d2_d4(self, loader):
        """Given Global-Core coordination/quality-gate.md
        When its MR/PR review-publication section is audited
        Then it enforces D-1 timing, D-2 symmetric receipt, D-4 single retry + fail-loud
        human-visibility Slack escalation (VMER-2383), and zero banned FRIDAY tool names."""
        body = _skill(loader, "coordination/quality-gate.md")
        sec = self._find_section_by_heading_regex(
            body, r"(review.{0,24}publicat|publicat.{0,24}review)"
        )
        low = sec.lower()

        # Symmetric platform scope
        assert "gitlab" in low and "github" in low
        assert re.search(r"\bmr\b", low) and re.search(r"\bpr\b", low)

        # D-1: Brain owns publication timing (single-agent direct vs multi-agent post-synthesis)
        assert "brain" in low and "timing" in low
        assert re.search(r"single[- ]agent", low)
        assert re.search(r"multi[- ]agent", low)
        assert "consolidat" in low and "synth" in low

        # D-2: Preserve both formatted review comment and Headhunter closing receipt
        assert "formatted review" in low
        assert "receipt" in low
        assert "alongside" in low or "both" in low

        # D-4: 1 reformat retry, no automatic shell heredoc fallback, sanitized failure + Slack
        assert "reformat" in low and "retry" in low
        assert re.search(r"\b(one|single|1)\b.{0,24}\bretry\b|\bretry\b.{0,24}\b(one|single|1)\b|\b(one|single|1)\b\s+reformat\s+retry", low)
        assert "heredoc" in low
        assert "sanitiz" in low
        assert "closing thoughts" in low or "closing narrative" in low
        assert re.search(r"(never|do not|without)\s+claim", low)
        assert "slack" in low
        assert "mandatory" in low and "human" in low and ("visibility" in low or "action" in low)

        self._assert_no_banned_tools("coordination/quality-gate.md review publication", sec)

    def test_t7_headhunter_close_protocol_receipt_verification_and_d4_guards(self, loader):
        """Given Global-Core source/headhunter.md
        When Close Protocol and frontmatter invariants are audited
        Then Close Protocol distinguishes the concise closing receipt (D-2), requires verified
        MR/PR comment ID/URL before close, encodes D-4 failure recording + Slack escalation,
        contains zero banned FRIDAY tool names, and preserves tag/requires invariants."""
        result = loader.get_with_meta("source/headhunter.md")
        assert result is not None
        body, meta = result
        sec = _section(body, "## Close Protocol")
        low = sec.lower()

        # D-2: Automatic close comment is only a concise turn-count/trace receipt
        assert self._RECEIPT_LITERAL in sec
        assert "receipt" in low and "trace" in low
        assert "formatted review" in low or "review comment" in low

        # Pre-close verification of comment ID/URL
        assert "verif" in low
        assert re.search(r"\bid\b", low) and re.search(r"\burl\b", low)
        assert "formal" in low and "review" in low

        # D-4: Failure recording + mandatory human-visibility Slack escalation
        assert "sanitiz" in low
        assert "closing" in low and ("thoughts" in low or "narrative" in low)
        assert "slack" in low
        assert "human" in low and ("visibility" in low or "action" in low)
        assert re.search(r"(never|do not|without)\s+claim", low)

        self._assert_no_banned_tools("source/headhunter.md Close Protocol", sec)

        # Preserved invariants
        assert "structured GitLab or GitHub context" in body
        tags = set(meta.get("tags") or [])
        assert "github" not in tags and "gitlab" not in tags
        assert "context/gitlab-environment.md" not in (meta.get("requires") or [])

    def test_t7_when_to_close_distinguishes_receipt_and_enforces_d2_d4(self, loader):
        """Given close/when-to-close.md
        When review-closure guidance and pinned invariants are audited
        Then it distinguishes closing receipt from review comment (D-2), requires verification
        or single-retry failure recording + maintainer Slack escalation (D-4) without parking
        indefinitely, introduces zero banned tool names, and preserves pinned guards."""
        result = loader.get_with_meta("close/when-to-close.md")
        assert result is not None
        body, meta = result
        raw = _skill_text("close", "when-to-close.md")
        scoped = self._collect_when_to_close_review_text(body)
        low = scoped.lower()

        # D-2: Closing receipt vs agent-posted review comment
        assert "receipt" in low
        assert "review comment" in low or "formatted review" in low

        # Publication verification before closing review events
        assert "verif" in low
        assert "review" in low

        # D-4: Single retry failure on hard VCS/API error -> closing thoughts + maintainer Slack
        assert "retry" in low and re.search(r"\b(one|single|1)\b", low)
        assert "closing thoughts" in low or "closing narrative" in low
        assert "slack" in low and "maintainer" in low
        assert "indefinitely" in low or "deadlock" in low

        self._assert_no_banned_tools("close/when-to-close.md review publication", scoped)

        # Preserved invariants
        for req in (meta.get("requires") or []):
            assert not str(req).startswith("source/"), f"unexpected source/ requires: {req}"
        for n, heading in _headings_outside_fences(raw):
            assert len(heading) <= 80, f"when-to-close.md:{n + 1} heading > 80 chars: {heading!r}"
        assert any(
            ln.startswith("5. `notify_user_slack`") for ln in raw.splitlines()
        ), "pinned line `5. \\`notify_user_slack\\`` missing from close/when-to-close.md"

    def test_t7_mr_lifecycle_formal_review_publication_section_d1_d2_d4(self, loader):
        """Given dispatch/mr-lifecycle.md
        When ## Formal Review Publication (GitLab & GitHub) is audited
        Then it covers D-1 single vs multi-agent timing, D-2 symmetric 2-comment receipt,
        target pinning, D-4 single retry / fail-loud escalation, zero banned tool names,
        and preserves the pinned Post-Approval Merge Dispatch anchor."""
        raw = _skill_text("dispatch", "mr-lifecycle.md")
        body = _skill(loader, "dispatch/mr-lifecycle.md")
        sec = _section(body, "## Formal Review Publication (GitLab & GitHub)")
        low = sec.lower()

        # D-1
        assert re.search(r"single[- ]agent", low)
        assert re.search(r"multi[- ]agent", low)
        assert "consolidat" in low and "synth" in low

        # D-2
        assert "receipt" in low
        assert "formatted review" in low or "review comment" in low
        assert re.search(
            r"(?:formatted review|review comment).{0,100}(?:alongside|both|two|2).{0,80}receipt"
            r"|(?:two|2|both)[- ]comment.{0,40}receipt",
            low,
            re.DOTALL,
        )

        # Target pinning
        assert "pin" in low and any(
            tok in low for tok in ("target", "mr/pr", "project_id", "pull_number")
        )

        # D-4
        assert "reformat" in low and "retry" in low
        assert "heredoc" in low
        assert "slack" in low
        assert "sanitiz" in low
        assert "human" in low and ("visibility" in low or "action" in low)

        self._assert_no_banned_tools("dispatch/mr-lifecycle.md Formal Review Publication", sec)

        # Preserved anchor & heading spacing
        assert "\n\n## Post-Approval Merge Dispatch" in raw
        lines = raw.splitlines()
        for n, heading in _headings_outside_fences(raw):
            assert n == 0 or lines[n - 1].strip() in ("", "---"), (
                f"mr-lifecycle.md:{n + 1} heading lacks leading blank line: {heading!r}"
            )

    @pytest.mark.parametrize("skill_path", [
        "context/gitlab-environment.md",
        "gated/github-environment.md",
    ])
    def test_t7_environment_feedback_sections_are_symmetric_and_tool_free(self, loader, skill_path):
        """Given context/gitlab-environment.md and gated/github-environment.md
        When their ## Feedback sections are audited
        Then both symmetrically distinguish the agent-posted formatted review comment from
        Headhunter's concise closing receipt (`**Darwin** ({turns} turns)`) with zero banned tools."""
        body = _skill(loader, skill_path)
        sec = _section(body, "## Feedback")
        low = sec.lower()

        assert self._RECEIPT_LITERAL in sec
        assert "receipt" in low
        assert "formatted review" in low or "review comment" in low
        assert "headhunter" in low
        if skill_path == "gated/github-environment.md":
            assert "non-stale" in low and "non-duplicate" in low

        self._assert_no_banned_tools(f"{skill_path} Feedback", sec)
