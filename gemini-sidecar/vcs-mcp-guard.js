// gemini-sidecar/vcs-mcp-guard.js
// @ai-rules:
// 1. [Security]: Fail-closed validation, quick-action/Prow guard, secret file checks, outbound secret/token payload rejection, and token redaction.
// 2. [Constraint]: Zero npm deps (Node 22 built-ins). Delegates quick-action/canonicalization to ./hooks/merge-guard-api.
'use strict';

const fs = require('fs'), path = require('path'), https = require('https');
const { textHasUnsafeVcsCommand, canonicalizeVcsText } = require('./hooks/merge-guard-api');

const MAX_BODY = 65536, MAX_BYTES = 5 * 1024 * 1024, REQ_TIMEOUT_MS = 30000;
const FORBIDDEN_KEYS = new Set(['__proto__', 'constructor', 'prototype', 'tostring', 'valueof', '_default']);
const SEG_RE = /^[A-Za-z0-9_.-]+$/, SHA_RE = /^[0-9a-f]{40}$/i;
const TOKEN_SRC = '(?<![A-Za-z0-9])(?:gh[pousr]_[A-Za-z0-9_]+|github_pat_[A-Za-z0-9_]+|gl(?:pat|dt|rt|oas|cbt|ft|imt|soat|agent|ffct|ptt|rtr)-[A-Za-z0-9_-]+|glpat\\.[0-9A-Za-z._-]+|GR1348941[A-Za-z0-9_-]+)\\b|-----BEGIN [A-Z0-9 -]{0,40}PRIVATE KEY(?: BLOCK)?-----';
const SECRET_CHECK_RE = new RegExp(TOKEN_SRC, 'i'), REDACT_RE = new RegExp(TOKEN_SRC, 'gi');
const BEARER_RE = /[Bb][Ee][Aa][Rr][Ee][Rr]\s+`?(?:\[REDACTED\](?=[A-Za-z0-9._~+/=-])|<(?![A-Za-z0-9_-]{1,20}>(?![A-Za-z0-9._~+/=-]))|(?![\[<]))(?:(?=[A-Za-z0-9._~+/=-]*[0-9.+/=])[A-Za-z0-9._~+/=-]{16,}|(?=[A-Za-z]*[a-z])(?=[A-Za-z]*[A-Z])[A-Za-z]{16,})/;
const hasSecret = (s) => SECRET_CHECK_RE.test(s) || BEARER_RE.test(s), cleanSecrets = (a) => (Array.isArray(a) ? a : []).filter((s) => typeof s === 'string' && s.trim()).map((s) => s.trim());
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
  if (hasSecret(body) || hasSecret(canonicalizeVcsText(body))) throw new Error('Blocked secret pattern in comment body');
  return body;
}
function redactTokens(str, extra = []) {
  let out = String(str ?? '').replace(REDACT_RE, '[REDACTED]').replace(/Bearer\s+\S+/gi, 'Bearer [REDACTED]');
  for (const t of cleanSecrets(extra)) { const e = JSON.stringify(t).slice(1, -1); out = out.split(t).join('[REDACTED]'); if (e !== t) out = out.split(e).join('[REDACTED]'); }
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
  const raw = body === undefined ? '' : JSON.stringify(body), payload = raw ? Buffer.from(raw) : null;
  const toks = cleanSecrets(secrets), canon = raw ? canonicalizeVcsText(raw) : '';
  if (raw && toks.some((t) => { const e = JSON.stringify(t).slice(1, -1); return raw.includes(t) || raw.includes(e) || canon.includes(t) || canon.includes(e); })) return Promise.reject(new Error('Blocked secret token in outbound VCS payload'));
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
