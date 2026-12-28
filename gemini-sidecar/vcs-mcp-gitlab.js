// gemini-sidecar/vcs-mcp-gitlab.js
// @ai-rules:
// 1. [Security]: Lazy per-call GITLAB_HOST parse + K8s-Secret-safe token read; scoped TLS agent only for (host, port).
// 2. [Constraint]: Zero npm deps. Never mutate NODE_TLS_REJECT_UNAUTHORIZED; refuse 3xx redirects.
'use strict';

const fs = require('fs'), path = require('path'), https = require('https');
const { assertProjectId, assertPosInt, validateCommentBody, redactTokens, safeReadSecretFile, httpsJson, noCtrl, clipBody } = require('./vcs-mcp-guard');

let _agentKey = '', _scopedAgent = null;

function getGitlabAgent(origin) {
  const sslVerify = (process.env.GITLAB_SSL_VERIFY || '').trim();
  const insecureFlag = (process.env.GITLAB_INSECURE_TLS || '').trim();
  if (/^(?:false|0|no|off)$/i.test(sslVerify)) throw new Error('GITLAB_SSL_VERIFY must be a CA bundle path or true, not false');
  const strictEnv = /^(?:true|1|yes|on)$/i.test(sslVerify);
  const caPath = (process.env.GITLAB_CA_CERT_PATH || '').trim() || (strictEnv ? '' : sslVerify);
  const strict = strictEnv || /^(?:false|0|no|off)$/i.test(insecureFlag);
  const key = `${origin}|${caPath}|${strict}`;
  if (_scopedAgent && _agentKey === key) return _scopedAgent;
  if (caPath) _scopedAgent = new https.Agent({ ca: fs.readFileSync(caPath, 'utf8'), rejectUnauthorized: true });
  else _scopedAgent = new https.Agent({ rejectUnauthorized: strict });
  _agentKey = key;
  return _scopedAgent;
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
  if (u.protocol !== 'https:' || u.pathname !== '/' || u.username || u.password || u.search || u.hash || !u.hostname) {
    throw new Error('Invalid canonical GITLAB_HOST');
  }
  return { origin: u.origin, hostname: u.hostname, port: u.port || '443' };
}

function resolveGitlabToken() {
  if (process.env.GITLAB_TOKEN) {
    if (!noCtrl(process.env.GITLAB_TOKEN)) throw new Error('Invalid GITLAB_TOKEN');
    return process.env.GITLAB_TOKEN;
  }
  const tokenPath = process.env.GITLAB_TOKEN_PATH || '/secrets/gitlab/token';
  const allowedParent = process.env.GITLAB_TOKEN_PATH ? path.dirname(tokenPath) : '/secrets/gitlab';
  const token = safeReadSecretFile(tokenPath, { isK8sSecret: true, allowedParent }).trim();
  if (!token || !noCtrl(token)) throw new Error('Invalid GitLab token file content');
  return token;
}

async function glReq(apiPath, opts = {}) {
  const gl = parseGitlabHost(process.env.GITLAB_HOST);
  const token = resolveGitlabToken();
  const urlObj = new URL(apiPath, gl.origin);
  const sameTarget = urlObj.hostname === gl.hostname && (urlObj.port || '443') === gl.port;
  if (!sameTarget) throw new Error('GitLab target mismatch');
  const agent = getGitlabAgent(gl.origin);
  const headers = { 'PRIVATE-TOKEN': token, 'User-Agent': 'darwin-vcs-mcp' };
  try {
    return await httpsJson(urlObj, { ...opts, agent, headers, secrets: [token] });
  } catch (err) {
    throw new Error(redactTokens(err.message, [token]));
  }
}

async function getMrSummary(args) {
  const pid = assertProjectId(args.project_id);
  const iid = assertPosInt(args.mr_iid, 'mr_iid');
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
  const lim = args.per_page === undefined ? 50 : Math.min(assertPosInt(args.per_page, 'per_page'), 100);
  const page = args.page === undefined ? 1 : assertPosInt(args.page, 'page');
  const raw = await glReq(`/api/v4/projects/${pid}/merge_requests/${iid}/notes?per_page=${lim}&page=${page}&sort=desc`);
  const rawNotes = Array.isArray(raw) ? raw : [];
  const notes = rawNotes.map((n) => ({ id: n.id, author: n.author?.username, body: clipBody(n.body), created_at: n.created_at, system: Boolean(n.system) }));
  return { notes, page, per_page: lim, truncated: rawNotes.length >= lim };
}

async function postMrNote(args) {
  const pid = assertProjectId(args.project_id);
  const iid = assertPosInt(args.mr_iid, 'mr_iid');
  const body = validateCommentBody(args.body);
  return glReq(`/api/v4/projects/${pid}/merge_requests/${iid}/notes`, { method: 'POST', body: { body } });
}

module.exports = { getMrSummary, listMrNotes, postMrNote, parseGitlabHost };
