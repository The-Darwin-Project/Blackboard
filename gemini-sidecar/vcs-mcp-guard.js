// gemini-sidecar/vcs-mcp-guard.js
// @ai-rules:
// 1. [Security]: Fail-closed validation, quick-action/Prow guard, secret file checks, and token redaction.
// 2. [Constraint]: Zero npm deps (Node 22 built-ins). Delegates quick-action check to ./hooks/merge-guard-api.
'use strict';

const fs = require('fs');
const path = require('path');
const https = require('https');
const { textHasUnsafeVcsCommand } = require('./hooks/merge-guard-api');

const MAX_BODY = 65536, MAX_BYTES = 5 * 1024 * 1024, REQ_TIMEOUT_MS = 30000;
const FORBIDDEN_KEYS = new Set(['__proto__', 'constructor', 'prototype', 'tostring', 'valueof', '_default']);
const SEG_RE = /^[A-Za-z0-9_.-]+$/;
const SHA_RE = /^[0-9a-f]{40}$/i;

const isPlainObj = (v) => Boolean(v) && typeof v === 'object' && !Array.isArray(v), hasOwn = (o, k) => Object.prototype.hasOwnProperty.call(o, k);
const noCtrl = (s) => typeof s === 'string' && !/[\r\n\0]/.test(s), clipBody = (s, max = 4000) => { const t = String(s ?? ''); return t.length > max ? `${t.slice(0, max)}... [truncated]` : t; };

function assertSeg(val, label) {
  if (!noCtrl(val) || !val || val === '.' || val === '..' || !SEG_RE.test(val)) throw new Error(`Invalid ${label}`);
  return val;
}
function assertProjectId(id) {
  if (!noCtrl(id) || !id) throw new Error('Invalid project_id');
  return id.split('/').map((s) => encodeURIComponent(assertSeg(s, 'project_id segment'))).join('%2F');
}
function assertSha(sha) {
  if (!noCtrl(sha) || !SHA_RE.test(sha)) throw new Error('Invalid head_sha');
  return sha;
}
function assertPosInt(n, label) {
  if (!Number.isSafeInteger(n) || n <= 0) throw new Error(`Invalid ${label}`);
  return n;
}
const hasUnsafeVcsCommand = (text) => textHasUnsafeVcsCommand(text);
function validateCommentBody(body) {
  if (typeof body !== 'string' || !body.trim() || body.length > MAX_BODY || body.includes('\0')) throw new Error('Invalid comment body');
  if (hasUnsafeVcsCommand(body)) throw new Error('Blocked unsafe VCS quick-action or Prow command');
  return body;
}
function redactTokens(str, extra = []) {
  let out = String(str ?? '').replace(/\b(?:gh[pousr]_[A-Za-z0-9_]+|github_pat_[A-Za-z0-9_]+|glpat-[A-Za-z0-9_-]+)\b/g, '[REDACTED]');
  out = out.replace(/Bearer\s+\S+/gi, 'Bearer [REDACTED]');
  for (const tok of extra) if (tok) out = out.split(tok).join('[REDACTED]');
  return out;
}
function safeReadSecretFile(filePath, { isK8sSecret = false, allowedParent = '' } = {}) {
  if (!noCtrl(filePath) || !filePath) throw new Error('Invalid secret file path');
  const myUid = process.getuid();
  if (isK8sSecret) {
    if (!allowedParent) throw new Error('allowedParent required for K8s secret');
    let realParent;
    try { realParent = fs.realpathSync(allowedParent); } catch (e) { throw new Error(`Secret parent inaccessible (${allowedParent}): ${e.message}`); }
    const prefix = realParent.endsWith(path.sep) ? realParent : realParent + path.sep;
    const realTarget = fs.realpathSync(filePath);
    if (!realTarget.startsWith(prefix)) throw new Error('Secret path outside allowedParent');
    const st = fs.statSync(realTarget);
    if (!st.isFile() || (st.uid !== 0 && st.uid !== myUid) || (st.mode & 0o022) !== 0) throw new Error('Unsafe K8s secret file');
    return fs.readFileSync(realTarget, 'utf8');
  }
  const st = fs.lstatSync(filePath);
  if (st.isSymbolicLink()) throw new Error('Secret file must not be a symlink');
  if (!st.isFile() || st.uid !== myUid) throw new Error('Unsafe secret file');
  if ((st.mode & 0o077) !== 0) throw new Error('Secret file mode must be 0600 (not group/world readable)');
  return fs.readFileSync(filePath, 'utf8');
}
function httpsJson(urlObj, { method = 'GET', headers = {}, body, agent, timeout = REQ_TIMEOUT_MS, secrets = [] } = {}) {
  const payload = body === undefined ? null : Buffer.from(JSON.stringify(body));
  const hdrs = payload ? { ...headers, 'Content-Type': 'application/json', 'Content-Length': payload.length } : headers;
  return new Promise((resolve, reject) => {
    let done = false, timer;
    const fail = (err) => { if (!done) { done = true; clearTimeout(timer); reject(new Error(redactTokens(err.message || err, secrets))); } };
    const req = https.request(urlObj, { method, headers: hdrs, agent, timeout }, (res) => {
      const code = res.statusCode || 0;
      if (code >= 300 && code < 400) { res.resume(); return fail(new Error(`Redirect refused (HTTP ${code}) on ${urlObj.pathname}`)); }
      const chunks = []; let total = 0;
      res.on('error', fail); res.on('aborted', () => fail(new Error(`Response aborted on ${urlObj.pathname}`)));
      res.on('data', (c) => {
        total += c.length;
        if (total > MAX_BYTES) { req.destroy(); fail(new Error(`Response exceeded 5 MiB on ${urlObj.pathname}`)); }
        else chunks.push(c);
      });
      res.on('end', () => {
        if (done) return;
        const raw = Buffer.concat(chunks).toString('utf8');
        if (code < 200 || code >= 300) return fail(new Error(`HTTP ${code} on ${urlObj.pathname}`));
        try { const parsed = raw ? JSON.parse(raw) : {}; done = true; clearTimeout(timer); resolve(parsed); } catch { fail(new Error(`Invalid JSON (HTTP ${code}) on ${urlObj.pathname}`)); }
      });
    });
    timer = setTimeout(() => { req.destroy(); fail(new Error(`Request timeout on ${urlObj.pathname}`)); }, timeout); timer.unref?.();
    req.on('timeout', () => { req.destroy(); fail(new Error(`Request timeout on ${urlObj.pathname}`)); });
    req.on('error', fail);
    if (payload) req.write(payload);
    req.end();
  });
}
module.exports = { FORBIDDEN_KEYS, isPlainObj, hasOwn, noCtrl, clipBody, assertSeg, assertProjectId, assertSha, assertPosInt, hasUnsafeVcsCommand, validateCommentBody, redactTokens, safeReadSecretFile, httpsJson };
