# scripts/probe_cache_control.py
# @ai-rules:
# 1. [Constraint]: Standalone read-only probe script. Zero imports from BlackBoard/src.
# 2. [Security]: Standard ADC auth only; never read/commit SA key files or log secrets/URLs/paths.
# 3. [Safety]: Strict anchored arg validation, fixed 1-token prompt, max_output_tokens=8, timeout<=30s, call cap<=16.
"""
Probe: Vertex AI top-level cacheControl wire schema and raise point (VMER-2548).

Tests whether Vertex AI accepts top-level ``cacheControl: {"mode": "OFF"|"off"}``
via ``HttpOptions.extra_body`` across unary and streaming transports, and
distinguishes ``stream_open`` vs ``first_anext`` failure raise points.

Usage:
    GCP_PROJECT=<project> GCP_LOCATION=global \\
        python3 -B scripts/probe_cache_control.py --models gemini-4-argon,gemini-4-carbon --modes OFF,off
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
from typing import Any

PROJECT_RE = re.compile(r"^[a-z][a-z0-9-]{4,62}$")
LOCATION_RE = re.compile(r"^(global|[a-z]+-[a-z]+[0-9]+)$")
MODEL_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
ALLOWED_MODES = frozenset({"OFF", "off"})
TRANSPORTS = ("unary", "stream")

FIXED_PROMPT = "hi"
MAX_OUTPUT_TOKENS = 8
MAX_TIMEOUT_SEC = 30.0
MAX_TOTAL_CALLS = 16
MAX_EXCERPT_LEN = 256

_ANSI_RE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b[@-Z\\-_]")
_CTRL_RE = re.compile(r"[\r\n\t\x00-\x1f\x7f]+")
_BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")
_OAUTH_RE = re.compile(r"\bya29\.[A-Za-z0-9._-]+")
_URL_RE = re.compile(r"https?://[^\s'\"<>]+", re.IGNORECASE)
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PATH_RE = re.compile(r"(?:[A-Za-z]:\\[^\s'\"]+|(?<!\w)(?:\x7e/|/)[^\s'\"<>:,)]+|[\w.-]+\.(?:json|pem|key|crt)\b)")
_WS_RE = re.compile(r" {2,}")


def sanitize_error_excerpt(raw: str, max_len: int = MAX_EXCERPT_LEN) -> str:
    """Strip ANSI/CRLF/control chars, redact secrets/URLs/emails/paths, and cap length."""
    text = _ANSI_RE.sub("", raw or "")
    text = _CTRL_RE.sub(" ", text)
    text = _BEARER_RE.sub("Bearer [REDACTED]", text)
    text = _OAUTH_RE.sub("[REDACTED_TOKEN]", text)
    text = _URL_RE.sub("[REDACTED_URL]", text)
    text = _EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    text = _PATH_RE.sub("[REDACTED_PATH]", text)
    text = _WS_RE.sub(" ", text).strip()
    return text[:max_len]


def _parse_csv(raw: str, label: str) -> list[str]:
    items = [item.strip() for item in raw.split(",") if item.strip()]
    if not items:
        raise ValueError(f"{label} must contain at least one value")
    return items


def validate_inputs(
    project: str,
    location: str,
    models_raw: str,
    modes_raw: str,
    timeout_sec: float,
) -> tuple[str, str, list[str], list[str], float]:
    """Validate env vars and CLI arguments with strict anchored regexes and hard caps."""
    if not PROJECT_RE.fullmatch(project):
        raise ValueError("Invalid GCP_PROJECT: must match ^[a-z][a-z0-9-]{4,62}$")
    if not LOCATION_RE.fullmatch(location):
        raise ValueError("Invalid GCP_LOCATION: must match ^(global|[a-z]+-[a-z]+[0-9]+)$")
    models = _parse_csv(models_raw, "--models")
    for model in models:
        if not MODEL_RE.fullmatch(model):
            raise ValueError(f"Invalid model identifier in --models: {sanitize_error_excerpt(model, 64)}")
    modes = _parse_csv(modes_raw, "--modes")
    for mode in modes:
        if mode not in ALLOWED_MODES:
            raise ValueError("Invalid mode in --modes: allowlist is OFF,off")
    if not (0.0 < timeout_sec <= MAX_TIMEOUT_SEC):
        raise ValueError(f"--timeout must be in (0, {int(MAX_TIMEOUT_SEC)}]")
    total_calls = len(models) * len(modes) * len(TRANSPORTS)
    if total_calls > MAX_TOTAL_CALLS:
        raise ValueError(f"Planned call count {total_calls} exceeds hard cap of {MAX_TOTAL_CALLS}")
    return project, location, models, modes, timeout_sec


def _classify_exception(exc: BaseException) -> str:
    if isinstance(exc, (TimeoutError, asyncio.TimeoutError)):
        return "timeout"
    code = getattr(exc, "code", None)
    status = str(getattr(exc, "status", "") or "").upper()
    if code == 400 or status == "INVALID_ARGUMENT":
        return "rejected_400"
    return "error"


def _extract_error_text(exc: BaseException) -> str:
    msg = getattr(exc, "message", None)
    if isinstance(msg, str) and msg.strip():
        return msg
    return str(exc)


def _record(
    model: str,
    mode: str,
    transport: str,
    outcome: str,
    raise_point: str | None,
    error_excerpt: str,
) -> dict[str, Any]:
    sanitized = sanitize_error_excerpt(error_excerpt)
    record = {
        "model": model,
        "mode": mode,
        "transport": transport,
        "outcome": outcome,
        "raise_point": raise_point,
        "error_excerpt": sanitized,
    }
    if outcome == "rejected_400":
        record["predicate_matched"] = error_excerpt.startswith('Invalid JSON payload received. Unknown name "cacheControl"')
    return record


async def _probe_unary(client: Any, types: Any, model: str, mode: str, timeout_sec: float) -> dict[str, Any]:
    cfg = types.GenerateContentConfig(
        max_output_tokens=MAX_OUTPUT_TOKENS,
        http_options=types.HttpOptions(
            timeout=int(timeout_sec * 1000),
            retry_options=types.HttpRetryOptions(attempts=1),
            extra_body={"cacheControl": {"mode": mode}},
        ),
    )
    try:
        await asyncio.wait_for(
            client.aio.models.generate_content(model=model, contents=FIXED_PROMPT, config=cfg),
            timeout=timeout_sec,
        )
        return _record(model, mode, "unary", "accepted", None, "")
    except Exception as exc:  # noqa: BLE001
        return _record(model, mode, "unary", _classify_exception(exc), "unary_call", _extract_error_text(exc))


async def _probe_stream(client: Any, types: Any, model: str, mode: str, timeout_sec: float) -> dict[str, Any]:
    cfg = types.GenerateContentConfig(
        max_output_tokens=MAX_OUTPUT_TOKENS,
        http_options=types.HttpOptions(
            timeout=int(timeout_sec * 1000),
            retry_options=types.HttpRetryOptions(attempts=1),
            extra_body={"cacheControl": {"mode": mode}},
        ),
    )
    stream_iter = None
    raise_point = "stream_open"
    try:
        stream = await asyncio.wait_for(
            client.aio.models.generate_content_stream(model=model, contents=FIXED_PROMPT, config=cfg),
            timeout=timeout_sec,
        )
        stream_iter = stream.__aiter__()
        raise_point = "first_anext"
        try:
            await asyncio.wait_for(stream_iter.__anext__(), timeout=timeout_sec)
        except StopAsyncIteration:
            pass
        return _record(model, mode, "stream", "accepted", None, "")
    except Exception as exc:  # noqa: BLE001
        return _record(model, mode, "stream", _classify_exception(exc), raise_point, _extract_error_text(exc))
    finally:
        if stream_iter is not None:
            aclose = getattr(stream_iter, "aclose", None)
            if callable(aclose):
                try:
                    await aclose()
                except Exception:  # noqa: BLE001
                    pass


async def run_probes(
    project: str,
    location: str,
    models: list[str],
    modes: list[str],
    timeout_sec: float,
) -> list[dict[str, Any]]:
    """Execute bounded read-only probes using standard Vertex AI ADC auth."""
    from google import genai
    from google.genai import types

    client = genai.Client(
        vertexai=True,
        project=project,
        location=location,
        http_options=types.HttpOptions(
            timeout=int(timeout_sec * 1000),
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )
    results: list[dict[str, Any]] = []
    for model in models:
        for mode in modes:
            results.append(await _probe_unary(client, types, model, mode, timeout_sec))
            results.append(await _probe_stream(client, types, model, mode, timeout_sec))
    return results


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Read-only Vertex AI cacheControl wire-schema probe (reads GCP_PROJECT, GCP_LOCATION, ADC)."
    )
    parser.add_argument(
        "--models",
        default="gemini-4-argon,gemini-4-carbon",
        help="Comma-separated model IDs (each ^[a-z0-9][a-z0-9._-]{0,63}$).",
    )
    parser.add_argument(
        "--modes",
        default="OFF,off",
        help="Comma-separated cacheControl modes (allowlist: OFF,off).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=MAX_TIMEOUT_SEC,
        help="Per-call timeout in seconds (must be in (0, 30]).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    project = os.environ.get("GCP_PROJECT", "")
    location = os.environ.get("GCP_LOCATION", "")
    try:
        project, location, models, modes, timeout_sec = validate_inputs(
            project, location, args.models, args.modes, args.timeout
        )
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    results = asyncio.run(run_probes(project, location, models, modes, timeout_sec))
    for row in results:
        print(json.dumps(row, sort_keys=True))
    if results and all(r["outcome"] != "accepted" for r in results):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
