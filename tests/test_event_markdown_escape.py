# BlackBoard/tests/test_event_markdown_escape.py
# @ai-rules:
# 1. [Constraint]: Tests for title HTML-escaping in event_markdown.py (T-SEC-4).
# 2. [Security]: Verifies script tags and HTML in event.title are escaped with _esc().
"""Tests for title escaping in event_to_markdown."""
from __future__ import annotations

from src.models import EventDocument, EventEvidence, EventInput, Service
from src.utils.event_markdown import event_to_markdown


def test_event_title_escaped_in_markdown():
    """T-SEC-4: Title containing HTML/script tags is escaped via _esc to prevent stored XSS."""
    malicious_title = "<script>alert('XSS')</script>"
    event = EventDocument(
        id="evt-xss01",
        source="chat",
        service="security-test",
        title=malicious_title,
        title_source="user",
        event=EventInput(
            reason="testing title escape",
            evidence=EventEvidence(
                display_text="clean evidence",
                source_type="chat",
                domain="clear",
                severity="info",
            ),
        ),
    )

    md = event_to_markdown(event)

    # Must contain HTML-escaped script tags
    assert "&lt;script&gt;alert(&#x27;XSS&#x27;)&lt;/script&gt;" in md or "&lt;script&gt;alert('XSS')&lt;/script&gt;" in md
    # Must NOT contain raw unescaped script tags
    assert "<script>" not in md
    assert "</script>" not in md


def test_step6_event_reason_and_fallback_evidence_escaped():
    """S-2/T-12: reason and fallback string evidence (non-EventEvidence) are HTML-escaped via _esc()."""
    raw_input = EventInput.model_construct(
        reason="<script>alert(1)</script>",
        evidence="<img onerror=x src=y>",
        timeDate="2026-12-31T12:00:00Z",
    )
    event = EventDocument.model_construct(
        id="evt-xss02",
        source="chat",
        service="security-test",
        subject_type="service",
        status=EventDocument.model_fields["status"].default,
        event=raw_input,
        conversation=[],
    )

    md = event_to_markdown(event)

    assert "<script>" not in md
    assert "<img " not in md
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in md
    assert "&lt;img onerror=x src=y&gt;" in md


def test_step6_jira_context_fields_escaped():
    """S-2/T-12: subject_type='jira' renders ## Jira Context with all fields HTML-escaped."""
    event = EventDocument(
        id="evt-jira01",
        source="headhunter",
        service="proj",
        subject_type="jira",
        event=EventInput(
            reason="Jira mission <script>alert(1)</script>",
            evidence=EventEvidence(
                display_text="Mission ticket",
                source_type="headhunter",
                domain="complicated",
                severity="info",
                jira_context={
                    "issue_key": "PROJ-123",
                    "issue_url": "https://jira.example.com/browse/PROJ-123?<script>",
                    "summary": "Summary <img onerror=x>",
                    "status": "To Do <script>s</script>",
                    "priority": "Critical <img onerror=p>",
                    "components": ["comp<script>1</script>", "comp & 2"],
                    "labels": ["darwin", "lbl<img onerror=l>"],
                    "mission_label": "mission<script>m</script>",
                    "target_service": "billing<img onerror=ts>",
                    "target_repo": "org/billing<script>tr</script>",
                },
            ),
        ),
    )

    md = event_to_markdown(event)

    assert "- **Jira Issue:** PROJ-123" in md
    assert "## Jira Context" in md
    assert "<script>" not in md
    assert "<img " not in md
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in md
    assert "https://jira.example.com/browse/PROJ-123?&lt;script&gt;" in md
    assert "Summary &lt;img onerror=x&gt;" in md
    assert "To Do &lt;script&gt;s&lt;/script&gt;" in md
    assert "Critical &lt;img onerror=p&gt;" in md
    assert "comp&lt;script&gt;1&lt;/script&gt;, comp &amp; 2" in md
    assert "darwin, lbl&lt;img onerror=l&gt;" in md
    assert "mission&lt;script&gt;m&lt;/script&gt;" in md
    assert "billing&lt;img onerror=ts&gt;" in md
    assert "org/billing&lt;script&gt;tr&lt;/script&gt;" in md


def test_step6_jira_subject_falls_back_to_escaped_service():
    """S-2/T-12: subject_type='jira' without issue_key falls back to escaped event.service."""
    event = EventDocument(
        id="evt-jira02",
        source="headhunter",
        service="proj<script>svc</script>",
        subject_type="jira",
        event=EventInput(
            reason="plain",
            evidence=EventEvidence(
                display_text="clean",
                source_type="headhunter",
                domain="clear",
                severity="info",
            ),
        ),
    )

    md = event_to_markdown(event)

    assert "<script>" not in md
    assert "- **Jira Issue:** proj&lt;script&gt;svc&lt;/script&gt;" in md
