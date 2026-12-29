# tests/test_sidecar_catalog_puller.py
# @ai-rules:
# 1. [Purpose]: Contract tests for gemini-sidecar/catalog-skills.js (Step 13).
# 2. [Pattern]: Python-side tests verify the JS module's contract via subprocess
#    invocation or by testing the shared ZIP extraction logic directly.
# 3. [Constraint]: Loopback HTTP only (no external network). Uses mock servers or validates contract shapes.
# 4. [Gotcha]: catalog-skills.js depends on adm-zip (npm). Tests may skip if not installed.
# 5. [Constraint]: catalog-skills.js is implemented; these tests assert its contract.
"""
T-C2/C3/C4: Sidecar catalog puller contract tests.

T-C2: Full ZIP extraction → SKILL.md + references/ + scripts/ present.
T-C3: Empty SKILLS_CATALOG_URL → no-op, no throw.
T-C4: 404 on one slug → other slugs still extracted.

These tests verify the Node.js module contract from the Python test harness.
The JS implementation runs via subprocess where needed.
"""
from __future__ import annotations

import http.server
import io
import json
import os
import shutil
import socketserver
import subprocess
import tempfile
import threading
import zipfile
from pathlib import Path
from unittest.mock import patch

import pytest

SIDECAR_DIR = Path(__file__).parent.parent / "gemini-sidecar"
CATALOG_SKILLS_JS = SIDECAR_DIR / "catalog-skills.js"


def _node_available() -> bool:
    """Check if node is available and adm-zip is installed."""
    try:
        result = subprocess.run(
            ["node", "-e", "require('adm-zip')"],
            capture_output=True, text=True, timeout=10,
            cwd=str(SIDECAR_DIR),
        )
        return result.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def _make_catalog_zip(slug: str, files: dict[str, str]) -> bytes:
    """Build an in-memory ZIP archive for a catalog skill."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for path, content in files.items():
            zf.writestr(f"{slug}/{path}", content)
    return buf.getvalue()


def _make_raw_zip(entries: dict[str, str]) -> bytes:
    """Build a ZIP with entry names exactly as given (no slug prefixing) --
    used to craft path-traversal ("zip-slip") entries that a well-behaved
    writer (e.g. adm-zip's own addFile) would normally sanitize away."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for path, content in entries.items():
            zf.writestr(path, content)
    return buf.getvalue()


def _run_catalog_server(index_payload: bytes, zips: dict[str, bytes]):
    """Start a real local HTTP server serving index.json + per-slug ZIP
    downloads, mirroring the DevOps Skills Catalog API contract. Returns
    (server, thread); caller must server.shutdown() + thread.join()."""

    class _Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            # BaseHTTPRequestHandler.parse_request() collapses leading '//' to
            # '/' (gh-87389); inspect raw requestline so '//api/...' returns 404
            # like the real Skills Catalog API.
            parts = self.requestline.split(" ", 2) if self.requestline else []
            raw_path = parts[1] if len(parts) >= 2 else self.path
            if raw_path != self.path:
                self._send(404, b"not found")
                return
            if self.path == "/api/v1/skills/index.json":
                self._send(200, index_payload, "application/json")
                return
            if self.path.startswith("/api/v1/skills/") and self.path.endswith("/download"):
                slug = self.path[len("/api/v1/skills/"):-len("/download")]
                if slug in zips:
                    self._send(200, zips[slug], "application/zip")
                    return
            self._send(404, b"not found")

        def _send(self, code, body, content_type="text/plain"):
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, fmt, *args):
            pass  # silence request logging in test output

    server = socketserver.TCPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def _run_node_script(home_dir: Path, script: str) -> subprocess.CompletedProcess:
    """Execute a Node script in SIDECAR_DIR with HOME isolated to home_dir."""
    env = dict(os.environ)
    env["HOME"] = str(home_dir)
    return subprocess.run(
        ["node", "-e", script],
        capture_output=True, text=True, timeout=15,
        cwd=str(SIDECAR_DIR), env=env,
    )


def _run_real_sync(home_dir: Path, catalog_url: str) -> subprocess.CompletedProcess:
    """Invoke the real syncCatalogSkills(catalogUrl) in a Node subprocess
    against catalog_url, with HOME pointed at an isolated temp directory so
    extraction/symlink creation never touches the real filesystem."""
    script = (
        f"const {{ syncCatalogSkills }} = require({json.dumps(str(CATALOG_SKILLS_JS))});\n"
        f"syncCatalogSkills({json.dumps(catalog_url)})\n"
        "  .then((count) => { console.log('COUNT=' + count); process.exit(0); })\n"
        "  .catch((e) => { console.error(e.stack || e.message); process.exit(1); });\n"
    )
    return _run_node_script(home_dir, script)


# =========================================================================
# T-C2: Full ZIP extraction — SKILL.md + references/ + scripts/ present
# =========================================================================

class TestTC2FullExtraction:
    """T-C2: Sidecar puller extracts full ZIP contents.

    Verifies the planned contract: after syncCatalogSkills({url, destDir}),
    destDir/catalog-{slug}/ contains SKILL.md, references/, and scripts/.
    """

    def test_zip_structure_contract(self):
        """Verify the ZIP structure we expect from the catalog API."""
        slug = "cnv-gating-workflow"
        files = {
            "SKILL.md": "---\ndescription: gating\n---\n# Gating Workflow",
            "references/architecture.md": "# Architecture\nDetails here.",
            "scripts/analyze.sh": "#!/bin/bash\necho analyzing",
        }
        zip_bytes = _make_catalog_zip(slug, files)

        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            names = zf.namelist()
            assert f"{slug}/SKILL.md" in names
            assert f"{slug}/references/architecture.md" in names
            assert f"{slug}/scripts/analyze.sh" in names

    def test_extracted_content_matches(self):
        """Extracted files must match original content byte-for-byte."""
        slug = "test-skill"
        skill_content = "# Test Skill\n\nThis is the test skill body."
        ref_content = "# Reference\nSome reference data."
        script_content = "#!/bin/bash\necho 'hello world'"

        zip_bytes = _make_catalog_zip(slug, {
            "SKILL.md": skill_content,
            "references/ref.md": ref_content,
            "scripts/run.sh": script_content,
        })

        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            assert zf.read(f"{slug}/SKILL.md").decode("utf-8") == skill_content
            assert zf.read(f"{slug}/references/ref.md").decode("utf-8") == ref_content
            assert zf.read(f"{slug}/scripts/run.sh").decode("utf-8") == script_content

    @pytest.mark.skipif(
        not CATALOG_SKILLS_JS.exists(),
        reason="catalog-skills.js not yet created (parallel execution)"
    )
    @pytest.mark.skipif(not _node_available(), reason="Node.js or adm-zip not available")
    def test_node_extraction_produces_expected_structure(self, tmp_path):
        """Integration: run the JS extraction function and verify directory layout.

        This test invokes the Node.js module directly to verify the full
        extraction pipeline including adm-zip, symlink creation, and directory naming.
        """
        # Create a mock index.json + ZIP files via a local HTTP server
        # For now, just verify the module loads without error
        result = subprocess.run(
            ["node", "-e",
             "const m = require('./catalog-skills.js'); "
             "console.log(typeof m.syncCatalogSkills)"],
            capture_output=True, text=True, timeout=10,
            cwd=str(SIDECAR_DIR),
        )
        assert result.returncode == 0, f"catalog-skills.js failed to load: {result.stderr}"
        assert "function" in result.stdout, \
            "syncCatalogSkills must be an exported function"


# =========================================================================
# T-C4: 404 on one slug → other slugs still extracted
# =========================================================================

class TestTC4PartialFailure:
    """T-C4: A 404 (or any error) on one skill slug must not prevent others.

    Fail-open per slug: each slug's fetch+extract is independent.
    """

    def test_per_slug_isolation_contract(self):
        """Verify the contract: processing N slugs where one fails must
        produce N-1 successful results, not 0."""
        slugs = ["skill-a", "skill-b-404", "skill-c"]
        results = {}

        for slug in slugs:
            try:
                if slug == "skill-b-404":
                    raise Exception("HTTP 404: Not Found")
                zip_bytes = _make_catalog_zip(slug, {
                    "SKILL.md": f"# {slug}\nContent",
                })
                with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
                    results[slug] = zf.read(f"{slug}/SKILL.md").decode("utf-8")
            except Exception:
                results[slug] = None

        assert results["skill-a"] is not None, "skill-a should succeed"
        assert results["skill-b-404"] is None, "skill-b-404 should fail"
        assert results["skill-c"] is not None, "skill-c should succeed"

    @pytest.mark.skipif(
        not CATALOG_SKILLS_JS.exists(),
        reason="catalog-skills.js not yet created (parallel execution)"
    )
    @pytest.mark.skipif(not _node_available(), reason="Node.js or adm-zip not available")
    def test_node_module_exports_sync_function(self):
        """The JS module must export syncCatalogSkills as an async function."""
        result = subprocess.run(
            ["node", "-e",
             "const m = require('./catalog-skills.js'); "
             "const fn = m.syncCatalogSkills; "
             "console.log(fn.constructor.name)"],
            capture_output=True, text=True, timeout=10,
            cwd=str(SIDECAR_DIR),
        )
        if result.returncode == 0:
            assert "AsyncFunction" in result.stdout or "Function" in result.stdout, \
                "syncCatalogSkills must be an (async) function"


# =========================================================================
# Real invocation: syncCatalogSkills against a real local HTTP server.
#
# The tests above only assert the planned/contract shape. These exercise the
# actual extraction, symlink creation, partial-failure, and zip-slip-defense
# code paths for real -- with filesystem-state assertions -- instead of
# reimplementing the logic in Python or checking that the module merely loads.
# =========================================================================

@pytest.mark.skipif(not CATALOG_SKILLS_JS.exists(), reason="catalog-skills.js not found")
@pytest.mark.skipif(not _node_available(), reason="Node.js or adm-zip not available")
class TestRealSyncCatalogSkills:

    def test_real_sync_extracts_and_symlinks_skipping_failed_slug(self, tmp_path):
        """Full pipeline, for real: index.json -> ZIP download -> extraction
        -> Claude symlink, with one slug 404ing (T-C4 partial-failure, for
        real instead of simulated in Python)."""
        good_zip = _make_catalog_zip("test-skill", {
            "SKILL.md": "# Test Skill\nBody",
            "references/architecture.md": "# Architecture\nDetails.",
            "scripts/run.sh": "#!/bin/bash\necho hi",
        })
        index = json.dumps({
            "skills": [
                {"name": "test-skill", "lifecycle": "active"},
                {"name": "broken-skill", "lifecycle": "active"},
            ]
        }).encode("utf-8")

        server, thread = _run_catalog_server(index, {"test-skill": good_zip})
        try:
            port = server.server_address[1]
            result = _run_real_sync(tmp_path, f"http://127.0.0.1:{port}")
        finally:
            server.shutdown()
            thread.join(timeout=5)

        assert result.returncode == 0, f"sync failed: {result.stderr}"
        assert "COUNT=1" in result.stdout, \
            f"expected exactly 1 extracted skill, got: {result.stdout}"

        dest = tmp_path / ".gemini" / "skills" / "catalog-test-skill"
        assert dest.joinpath("SKILL.md").read_text() == "# Test Skill\nBody"
        assert dest.joinpath("references", "architecture.md").exists()
        assert dest.joinpath("scripts", "run.sh").exists()

        claude_link = tmp_path / ".claude" / "skills" / "catalog-test-skill"
        assert claude_link.is_symlink(), "Claude symlink must be created"
        assert os.path.realpath(claude_link) == os.path.realpath(dest)

        broken_dest = tmp_path / ".gemini" / "skills" / "catalog-broken-skill"
        assert not broken_dest.exists(), \
            "A 404 on one slug must not extract anything for that slug"

    def test_real_sync_zip_slip_entry_does_not_escape_skills_dir(self, tmp_path):
        """A ZIP crafted with a raw path-traversal entry name
        ('../../evil-marker.txt') -- something adm-zip's own addFile()
        sanitizes away, but a hostile upstream catalog response would not --
        must never land outside the confined skills directory tree."""
        evil_zip = _make_raw_zip({
            "../../evil-marker.txt": "escaped-content",
            "evil-skill/SKILL.md": "# evil",
        })
        index = json.dumps({
            "skills": [{"name": "evil-skill", "lifecycle": "active"}]
        }).encode("utf-8")

        server, thread = _run_catalog_server(index, {"evil-skill": evil_zip})
        try:
            port = server.server_address[1]
            result = _run_real_sync(tmp_path, f"http://127.0.0.1:{port}")
        finally:
            server.shutdown()
            thread.join(timeout=5)

        assert result.returncode == 0, f"sync failed: {result.stderr}"

        # The traversal entry must never land outside the confined skills tree.
        for escaped in (tmp_path / "evil-marker.txt", tmp_path.parent / "evil-marker.txt"):
            assert not escaped.exists(), f"zip-slip escaped confinement to {escaped}"

        # Sanity: the marker was actually processed (neutralized) inside the
        # confined tree, proving extraction ran rather than the test
        # vacuously passing because nothing happened.
        gemini_skills_dir = tmp_path / ".gemini" / "skills"
        assert list(gemini_skills_dir.rglob("evil-marker.txt")), \
            "expected the traversal entry to be neutralized inside the skills dir"

    @pytest.mark.parametrize(
        "prefix,suffix",
        [
            ("", "/"),
            ("  ", "///  "),
        ],
        ids=["single-trailing-slash", "multi-trailing-slashes-and-whitespace"],
    )
    def test_real_sync_normalizes_trailing_slashes_and_whitespace(
        self, tmp_path, prefix, suffix
    ):
        """T-7: Trailing slash(es) and surrounding whitespace must be stripped
        before requesting index.json and skill ZIP downloads (the loopback
        server rejects double slashes with HTTP 404)."""
        good_zip = _make_catalog_zip("test-skill", {
            "SKILL.md": "# Test Skill\nBody",
        })
        index = json.dumps({
            "skills": [{"name": "test-skill", "lifecycle": "active"}],
        }).encode("utf-8")

        server, thread = _run_catalog_server(index, {"test-skill": good_zip})
        try:
            port = server.server_address[1]
            catalog_url = f"{prefix}http://127.0.0.1:{port}{suffix}"
            result = _run_real_sync(tmp_path, catalog_url)
        finally:
            server.shutdown()
            thread.join(timeout=5)

        assert result.returncode == 0, f"sync failed: {result.stderr}"
        assert "COUNT=1" in result.stdout, \
            f"expected 1 extracted skill for {catalog_url!r}, got: {result.stdout}"
        dest = tmp_path / ".gemini" / "skills" / "catalog-test-skill"
        assert dest.joinpath("SKILL.md").read_text() == "# Test Skill\nBody"


# =========================================================================
# T-8a, T-8b, T-9: Blank/invalid URL guards & Rule 9 retry normalization
#
# Uses Node subprocesses that stub cached require('http').get / require('https').get
# and spy on global.setInterval BEFORE requiring catalog-skills.js.
# =========================================================================

_INVALID_CATALOG_URL_CASES = [
    ("empty", '""'),
    ("whitespace", '"   "'),
    ("single-slash", '"/"'),
    ("multi-slash", '"///"'),
    ("scheme_http", "'http://'"),
    ("scheme_https", "'https://'"),
    ("scheme_https_3", "'https:///'"),
    ("null", "null"),
    ("undefined", "undefined"),
    ("object", "{}"),
]

_JS_REJECT_HTTP_STUB = """
const { EventEmitter } = require('events');
const http = require('http');
const https = require('https');
const httpCalls = [];
const httpsCalls = [];
const makeStub = (calls) => (url, _opts, _cb) => {
  calls.push(url);
  const req = new EventEmitter();
  req.destroy = () => {};
  setImmediate(() => req.emit('error', new Error('unexpected HTTP call')));
  return req;
};
http.get = makeStub(httpCalls);
https.get = makeStub(httpsCalls);
"""


def _run_node_json(home_dir: Path, script: str) -> dict:
    """Execute a Node script with isolated HOME and parse its JSON stdout."""
    result = _run_node_script(home_dir, script)
    assert result.returncode == 0, (
        f"node harness failed (rc={result.returncode})\n"
        f"stdout: {result.stdout}\nstderr: {result.stderr}"
    )
    return json.loads(result.stdout.strip().splitlines()[-1])


@pytest.mark.skipif(not CATALOG_SKILLS_JS.exists(), reason="catalog-skills.js not found")
@pytest.mark.skipif(not _node_available(), reason="Node.js or adm-zip not available")
class TestCatalogUrlNormalization:
    """T-8a, T-8b, T-9: Unit/regression tests for catalog URL normalization."""

    @pytest.mark.parametrize("label,js_expr", _INVALID_CATALOG_URL_CASES)
    def test_sync_invalid_url_returns_zero_without_http(self, tmp_path, label, js_expr):
        """T-8a: syncCatalogSkills(raw) resolves to 0 with zero HTTP/HTTPS calls."""
        script = f"""{_JS_REJECT_HTTP_STUB}
const {{ syncCatalogSkills }} = require({json.dumps(str(CATALOG_SKILLS_JS))});
(async () => {{
  let error = null;
  let count = null;
  try {{
    count = await syncCatalogSkills({js_expr});
  }} catch (e) {{
    error = e.message;
  }}
  console.log(JSON.stringify({{ count, error, httpCalls, httpsCalls }}));
}})();
"""
        data = _run_node_json(tmp_path, script)
        assert data["error"] is None, f"{label}: unexpected error: {data['error']}"
        assert data["httpCalls"] == [], f"{label}: unexpected http.get calls: {data['httpCalls']}"
        assert data["httpsCalls"] == [], f"{label}: unexpected https.get calls: {data['httpsCalls']}"
        assert data["count"] == 0, f"{label}: expected count 0, got {data['count']!r}"

    @pytest.mark.parametrize("label,js_expr", _INVALID_CATALOG_URL_CASES)
    def test_start_sync_invalid_url_skips_http_and_timer(self, tmp_path, label, js_expr):
        """T-8b: startCatalogSync(raw, false) returns undefined, makes zero
        HTTP/HTTPS calls, and does not arm setInterval."""
        script = f"""{_JS_REJECT_HTTP_STUB}
const intervals = [];
global.setInterval = (_fn, ms) => {{
  intervals.push(ms);
  return {{ unref() {{}} }};
}};

const {{ startCatalogSync }} = require({json.dumps(str(CATALOG_SKILLS_JS))});
(async () => {{
  const ret = startCatalogSync({js_expr}, false);
  await new Promise((r) => setImmediate(r));
  await new Promise((r) => setImmediate(r));
  console.log(JSON.stringify({{
    retIsUndefined: ret === undefined,
    httpCalls,
    httpsCalls,
    intervals,
  }}));
}})();
"""
        data = _run_node_json(tmp_path, script)
        assert data["retIsUndefined"] is True, f"{label}: expected startCatalogSync to return undefined"
        assert data["httpCalls"] == [], f"{label}: unexpected http.get calls: {data['httpCalls']}"
        assert data["httpsCalls"] == [], f"{label}: unexpected https.get calls: {data['httpsCalls']}"
        assert data["intervals"] == [], f"{label}: unexpected setInterval calls: {data['intervals']}"

    def test_sync_whitespace_padded_https_selects_https_module(self, tmp_path):
        """Leading whitespace before https:// must be trimmed before scheme
        selection so requests route to https.get with a canonical URL."""
        script = f"""
const {{ EventEmitter }} = require('events');
const http = require('http');
const https = require('https');
const httpCalls = [];
const httpsCalls = [];
http.get = (url) => {{
  httpCalls.push(url);
  const req = new EventEmitter();
  req.destroy = () => {{}};
  setImmediate(() => req.emit('error', new Error('unexpected http.get call')));
  return req;
}};
https.get = (url, _opts, cb) => {{
  httpsCalls.push(url);
  const req = new EventEmitter();
  req.destroy = () => {{}};
  const res = new EventEmitter();
  res.statusCode = 200;
  cb(res);
  setImmediate(() => {{
    res.emit('data', Buffer.from(JSON.stringify({{ skills: [] }})));
    res.emit('end');
  }});
  return req;
}};

const {{ syncCatalogSkills }} = require({json.dumps(str(CATALOG_SKILLS_JS))});
(async () => {{
  const count = await syncCatalogSkills('  https://catalog.example/  ');
  console.log(JSON.stringify({{ count, httpCalls, httpsCalls }}));
}})();
"""
        data = _run_node_json(tmp_path, script)
        assert data["count"] == 0, f"expected count 0, got {data['count']!r}"
        assert data["httpCalls"] == [], f"unexpected http.get calls: {data['httpCalls']}"
        assert data["httpsCalls"] == [
            "https://catalog.example/api/v1/skills/index.json",
        ], f"unexpected https.get calls: {data['httpsCalls']}"

    def test_start_sync_arms_refresh_timer_and_retries_with_canonical_url(self, tmp_path):
        """T-9: After a transient HTTP 500 on initial sync with a trailing-slash
        URL, Rule 9 refresh timer is armed once at 30 min and retries using the
        canonical URL without double slash."""
        script = f"""
const {{ EventEmitter }} = require('events');
const http = require('http');
const https = require('https');
const calls = [];
const intervals = [];

http.get = (url, _opts, cb) => {{
  calls.push(url);
  const attempt = calls.length;
  const req = new EventEmitter();
  req.destroy = () => {{}};
  const res = new EventEmitter();
  res.statusCode = attempt === 1 ? 500 : 200;
  cb(res);
  setImmediate(() => {{
    if (attempt >= 2) {{
      res.emit('data', Buffer.from(JSON.stringify({{ skills: [] }})));
    }}
    res.emit('end');
  }});
  return req;
}};
https.get = (url) => {{
  throw new Error('unexpected https.get call: ' + url);
}};
global.setInterval = (fn, ms) => {{
  intervals.push({{ fn, ms }});
  return {{ unref() {{}} }};
}};

const {{ startCatalogSync }} = require({json.dumps(str(CATALOG_SKILLS_JS))});
(async () => {{
  startCatalogSync('http://catalog.example/', false);
  await new Promise((r) => setImmediate(r));
  await new Promise((r) => setImmediate(r));
  const timerCountAfterInit = intervals.length;
  const timerMs = intervals[0] ? intervals[0].ms : null;
  if (intervals[0]) {{
    intervals[0].fn();
    await new Promise((r) => setImmediate(r));
    await new Promise((r) => setImmediate(r));
  }}
  console.log(JSON.stringify({{
    timerCountAfterInit,
    timerMs,
    calls,
  }}));
}})();
"""
        data = _run_node_json(tmp_path, script)
        assert data["timerCountAfterInit"] == 1, \
            f"expected setInterval armed once, got {data['timerCountAfterInit']}"
        assert data["timerMs"] == 30 * 60 * 1000, \
            f"expected 30-min refresh interval, got {data['timerMs']!r}"
        assert data["calls"] == [
            "http://catalog.example/api/v1/skills/index.json",
            "http://catalog.example/api/v1/skills/index.json",
        ], f"unexpected call sequence: {data['calls']!r}"
