// gemini-sidecar/vcs-mcp-gitlab.js
// @ai-rules:
// 1. [Security]: Lazy GITLAB_HOST parse, K8s-Secret token read, 5-tier fail-closed TLS + additive NODE_EXTRA_CA_CERTS.
// 2. [Constraint]: Zero npm deps. Never mutate NODE_TLS_REJECT_UNAUTHORIZED; refuse 3xx redirects.
'use strict';

const fs = require('fs'), path = require('path'), https = require('https'), tls = require('tls');
const { assertProjectId, assertPosInt, validateCommentBody, redactTokens, safeReadSecretFile, httpsJson, noCtrl, clipBody } = require('./vcs-mcp-guard');

const HOST_CA = '/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem';
const TRUE_RE = /^(?:true|1|yes|on)$/i, FALSE_RE = /^(?:false|0|no|off)$/i;
let _agentKey = '', _scopedAgent = null;

function usableCa(p, strict = false) {
  if (!p || !noCtrl(p)) { if (strict) throw new Error('Invalid GitLab CA bundle path'); return ''; }
  try {
    const st = fs.statSync(p);
    if (!st.isFile() || st.size <= 0) throw new Error('CA bundle must be a non-empty file');
    const pem = fs.readFileSync(p, 'utf8');
    if (!pem.trim()) throw new Error('CA bundle is empty');
    return pem;
  } catch (err) {
    const code = err.code || 'invalid'; if (strict) throw new Error(`Unreadable GitLab CA bundle (${code})`);
    process.stderr.write(`DarwinVCS: ignoring ambient CA bundle (${code})\n`); return '';
  }
}

function getGitlabAgent(origin) {
  const sv = (process.env.GITLAB_SSL_VERIFY || '').trim(), ins = (process.env.GITLAB_INSECURE_TLS || '').trim();
  if (FALSE_RE.test(sv)) throw new Error('GITLAB_SSL_VERIFY must be a CA bundle path or true, not false');
  const strictSv = TRUE_RE.test(sv);
  const explicitCa = (process.env.GITLAB_CA_CERT_PATH || '').trim() || (strictSv ? '' : sv);
  const sslCert = (process.env.SSL_CERT_FILE || '').trim(), nodeExtra = Boolean((process.env.NODE_EXTRA_CA_CERTS || '').trim());
  const insecure = !strictSv && !explicitCa && TRUE_RE.test(ins);
  const key = JSON.stringify([origin, sv, ins, explicitCa, sslCert, nodeExtra, !insecure]);
  if (_scopedAgent && _agentKey === key) return _scopedAgent;
  const ca = explicitCa ? usableCa(explicitCa, true) : (insecure ? '' : (usableCa(sslCert) || (nodeExtra ? '' : usableCa(HOST_CA))));
  _scopedAgent = new https.Agent(insecure ? { rejectUnauthorized: false } : (ca ? { ca: explicitCa ? [ca] : [...tls.rootCertificates, ca], rejectUnauthorized: true } : { rejectUnauthorized: true }));
  _agentKey = key; return _scopedAgent;
}

function parseGitlabHost(raw) {
  if (!noCtrl(raw) || !raw || /[\s@?#]/.test(raw)) throw new Error('Invalid GITLAB_HOST');
  let target = raw;
  if (!target.startsWith('https://')) {
    if (target.includes('://')) throw new Error('GITLAB_HOST must use https:');
    const colonCount = (target.match(/:/g) || []).length;
    target = colonCount > 1 && !target.startsWith('[') ? `https://[${target}]` : `https://${target}`;
  }
  const u = new URL(target);
  if (u.protocol !== 'https:' || u.pathname !== '/' || u.username || u.password || u.search || u.hash || !u.hostname) throw new Error('Invalid canonical GITLAB_HOST');
  return { origin: u.origin, hostname: u.hostname, port: u.port || '443' };
}

function resolveGitlabToken() {
  if (process.env.GITLAB_TOKEN) { const t = noCtrl(process.env.GITLAB_TOKEN) ? process.env.GITLAB_TOKEN.trim() : ''; if (!t) throw new Error('Invalid GITLAB_TOKEN'); return t; }
  const tokenPath = process.env.GITLAB_TOKEN_PATH || '/secrets/gitlab/token';
  const allowedParent = process.env.GITLAB_TOKEN_PATH ? path.dirname(tokenPath) : '/secrets/gitlab';
  const token = safeReadSecretFile(tokenPath, { isK8sSecret: true, allowedParent }).trim();
  if (!token || !noCtrl(token)) throw new Error('Invalid GitLab token file content');
  return token;
}

async function glReq(apiPath, opts = {}) {
  const gl = parseGitlabHost(process.env.GITLAB_HOST), token = resolveGitlabToken();
  const urlObj = new URL(apiPath, gl.origin);
  if (urlObj.hostname !== gl.hostname || (urlObj.port || '443') !== gl.port) throw new Error('GitLab target mismatch');
  const headers = { 'PRIVATE-TOKEN': token, 'User-Agent': 'darwin-vcs-mcp' };
  try { return await httpsJson(urlObj, { ...opts, agent: getGitlabAgent(gl.origin), headers, secrets: [token] }); }
  catch (err) { throw new Error(redactTokens(err.message, [token])); }
}

async function getMrSummary(args) {
  const pid = assertProjectId(args.project_id), iid = assertPosInt(args.mr_iid, 'mr_iid');
  const [mr, pipelines] = await Promise.all([
    glReq(`/api/v4/projects/${pid}/merge_requests/${iid}`),
    glReq(`/api/v4/projects/${pid}/merge_requests/${iid}/pipelines?per_page=1`),
  ]);
  return {
    iid: mr.iid, title: mr.title, state: mr.state, draft: mr.draft, merge_status: mr.merge_status, sha: mr.sha,
    source_branch: mr.source_branch, target_branch: mr.target_branch, web_url: mr.web_url,
    latest_pipeline: Array.isArray(pipelines) && pipelines[0] ? pipelines[0] : null,
  };
}
async function listMrNotes(args) {
  const pid = assertProjectId(args.project_id), iid = assertPosInt(args.mr_iid, 'mr_iid');
  const lim = args.per_page === undefined ? 50 : Math.min(assertPosInt(args.per_page, 'per_page'), 100), page = args.page === undefined ? 1 : assertPosInt(args.page, 'page');
  const raw = await glReq(`/api/v4/projects/${pid}/merge_requests/${iid}/notes?per_page=${lim}&page=${page}&sort=desc`);
  const rawNotes = Array.isArray(raw) ? raw : [];
  const notes = rawNotes.map((n) => ({ id: n.id, author: n.author?.username, body: clipBody(n.body), created_at: n.created_at, system: Boolean(n.system) }));
  return { notes, page, per_page: lim, truncated: rawNotes.length >= lim };
}
async function postMrNote(args) {
  const pid = assertProjectId(args.project_id), iid = assertPosInt(args.mr_iid, 'mr_iid');
  const body = validateCommentBody(args.body);
  return glReq(`/api/v4/projects/${pid}/merge_requests/${iid}/notes`, { method: 'POST', body: { body } });
}

module.exports = { getMrSummary, listMrNotes, postMrNote, parseGitlabHost };
