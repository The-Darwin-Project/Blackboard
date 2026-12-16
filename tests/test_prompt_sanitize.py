# tests/test_prompt_sanitize.py
"""Tests for prompt sanitization."""
import pytest
from src.memory.knowledge_graph import _sanitize
import time

def test_strip_all_xml_tags():
    from src.utils.prompt_sanitize import strip_all_xml_tags
    assert strip_all_xml_tags("<script>alert(1)</script>") == "alert(1)"
    assert strip_all_xml_tags("text <foo") == "text "
    assert strip_all_xml_tags("nested <scr<script>ipt>") == "nested ipt>"
    # 512-char tags
    huge_tag = "<" + "A" * 513 + ">"
    assert strip_all_xml_tags("test " + huge_tag + " text") == "test  text"
    assert strip_all_xml_tags("plain text 123 !@#") == "plain text 123 !@#"

def test_strip_all_xml_tags_linear_performance():
    from src.utils.prompt_sanitize import strip_all_xml_tags
    payload = "<" * 50_000
    start = time.perf_counter()
    res = strip_all_xml_tags(payload)
    elapsed = time.perf_counter() - start
    assert elapsed < 0.1
    assert res == ""

def test_kg_sanitize():
    assert "alert(1)" in _sanitize("<script>alert(1)</script>")
    # redact PII
    assert "user@redhat.com" not in _sanitize("email user@redhat.com please")
    # defangs [!call:foo]
    assert "[!call:foo]" not in _sanitize("test [!call:foo] data")
    assert "[!call" not in _sanitize("test [!call:foo] data")
