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
    
    # Preserves ordinary bare < comparisons
    assert strip_all_xml_tags("latency < 5s and error rate > 1%") == "latency < 5s and error rate > 1%"
    assert strip_all_xml_tags("if a < b then retry") == "if a < b then retry"

def test_strip_all_xml_tags_linear_performance():
    from src.utils.prompt_sanitize import strip_all_xml_tags
    
    payload1 = "<a" * 25_000
    start = time.perf_counter()
    res1 = strip_all_xml_tags(payload1)
    elapsed1 = time.perf_counter() - start
    assert res1 == ""
    assert elapsed1 < 0.1
    
    payload2 = "<" * 50_000
    start = time.perf_counter()
    res2 = strip_all_xml_tags(payload2)
    elapsed2 = time.perf_counter() - start
    assert res2 == "<" * 50_000
    assert elapsed2 < 0.1

def test_kg_sanitize():
    assert "alert(1)" in _sanitize("<script>alert(1)</script>")
    # redact PII
    assert "user@example.com" not in _sanitize("email user@example.com please")
    # defangs [!call:foo]
    assert "[!call:foo]" not in _sanitize("test [!call:foo] data")
    assert "[!call" not in _sanitize("test [!call:foo] data")
