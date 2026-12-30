// gemini-sidecar/vcs-mcp-github.js
// @ai-rules:
// 1. [Security]: Lazy per-call GH_TOKEN_MAP_PATH lookup; strict lstat+0600; reject prototype keys before _default.
// 2. [Constraint]: Zero npm deps. Keep TLS verification ON for GitHub API calls; refuse 3xx redirects.
'use strict';

const {
  FORBIDDEN_KEYS, isPlainObj, hasOwn, noCtrl, clipBody, assertSeg, assertSha, assertPosInt,
  validateCommentBody, redactTokens, safeReadSecretFile, httpsJson,
} = require('./vcs-mcp-guard');

function getApiBase() {
  const u = new URL(process.env.GITHUB_API_BASE || 'https://api.github.com');
  if (u.protocol !== 'https:') throw new Error('GITHUB_API_BASE must use https:');
  return u;
}

function resolveGithubToken(owner) {
  const org = assertSeg(owner, 'owner').toLowerCase();
  if (FORBIDDEN_KEYS.has(org)) throw new Error('Forbidden owner key');
  const mapPath = process.env.GH_TOKEN_MAP_PATH || '/tmp/gh-token-map.json';
  let map;
  try { map = JSON.parse(safeReadSecretFile(mapPath)); } catch (err) {
    throw new Error(err instanceof SyntaxError ? 'Invalid GH token map JSON' : err.message);
  }
  if (!isPlainObj(map)) throw new Error('Invalid GH token map format');
  const hasOrg = hasOwn(map, org);
  const entry = hasOrg ? map[org] : (hasOwn(map, '_default') ? map._default : null);
  if (!isPlainObj(entry) || !noCtrl(entry.token) || !entry.token) throw new Error(`No GitHub token for owner ${org}`);
  if (hasOrg || entry.expires_at !== '') {
    const expMs = typeof entry.expires_at === 'string' ? Date.parse(entry.expires_at) : entry.expires_at;
    if (!Number.isFinite(expMs) || expMs <= Date.now()) throw new Error(`Expired or invalid expires_at for owner ${org}`);
  }
  return entry.token;
}

async function ghReq(owner, apiPath, opts = {}) {
  const token = resolveGithubToken(owner);
  const headers = {
    Authorization: `Bearer ${token}`,
    Accept: 'application/vnd.github+json',
    'User-Agent': 'darwin-vcs-mcp',
    'X-GitHub-Api-Version': '2022-11-28',
  };
  try { return await httpsJson(new URL(apiPath, getApiBase()), { ...opts, headers, secrets: [token] }); }
  catch (err) { throw new Error(redactTokens(err.message, [token])); }
}

const repoBase = (args) => `/repos/${encodeURIComponent(assertSeg(args.owner, 'owner'))}/${encodeURIComponent(assertSeg(args.repo, 'repo'))}`;

async function getPrSummary(args) {
  const n = assertPosInt(args.pull_number, 'pull_number');
  const explicitSha = args.head_sha !== undefined ? assertSha(args.head_sha) : null;
  const base = repoBase(args);
  const pr = await ghReq(args.owner, `${base}/pulls/${n}`);
  const sha = assertSha(pr?.head?.sha);
  if (explicitSha && explicitSha.toLowerCase() !== sha.toLowerCase()) throw new Error('head_sha mismatch with live PR HEAD');
  const [checks, status] = await Promise.all([
    ghReq(args.owner, `${base}/commits/${sha}/check-runs?per_page=100`),
    ghReq(args.owner, `${base}/commits/${sha}/status?per_page=100`),
  ]);
  const runs = checks.check_runs || [], statuses = status.statuses || [];
  return {
    number: pr.number, title: pr.title, state: pr.state, draft: pr.draft, mergeable: pr.mergeable,
    head_sha: sha, head_ref: pr.head?.ref, base_ref: pr.base?.ref, html_url: pr.html_url,
    check_runs: runs.map((c) => ({ name: c.name, status: c.status, conclusion: c.conclusion })),
    check_runs_total_count: checks.total_count ?? runs.length, check_runs_truncated: (checks.total_count || 0) > runs.length,
    status: { state: status.state, total_count: status.total_count, truncated: (status.total_count || 0) > statuses.length, statuses },
  };
}
async function listPrComments(args) {
  const n = assertPosInt(args.pull_number, 'pull_number'), base = repoBase(args);
  const lim = args.per_page === undefined ? 50 : Math.min(assertPosInt(args.per_page, 'per_page'), 100);
  const page = args.page === undefined ? 1 : assertPosInt(args.page, 'page');
  const [issues, reviews] = await Promise.all([
    ghReq(args.owner, `${base}/issues/${n}/comments?per_page=${lim}&page=${page}`),
    ghReq(args.owner, `${base}/pulls/${n}/comments?per_page=${lim}&page=${page}&sort=created&direction=desc`),
  ]);
  const issueArr = Array.isArray(issues) ? issues : [], reviewArr = Array.isArray(reviews) ? reviews : [];
  return {
    issue_comments: issueArr.map((c) => ({ id: c.id, user: c.user?.login, body: clipBody(c.body), created_at: c.created_at, updated_at: c.updated_at })),
    review_comments: reviewArr.map((c) => ({ id: c.id, user: c.user?.login, body: clipBody(c.body), path: c.path, line: c.line ?? c.original_line, created_at: c.created_at, updated_at: c.updated_at })),
    page, per_page: lim, truncated: issueArr.length >= lim || reviewArr.length >= lim,
  };
}

async function postPrComment(args) {
  const n = assertPosInt(args.pull_number, 'pull_number');
  const body = validateCommentBody(args.body);
  return ghReq(args.owner, `${repoBase(args)}/issues/${n}/comments`, { method: 'POST', body: { body } });
}

async function replyToReviewComment(args) {
  const n = assertPosInt(args.pull_number, 'pull_number');
  const cid = assertPosInt(args.comment_id, 'comment_id');
  const body = validateCommentBody(args.body);
  return ghReq(args.owner, `${repoBase(args)}/pulls/${n}/comments/${cid}/replies`, { method: 'POST', body: { body } });
}

module.exports = { getPrSummary, listPrComments, postPrComment, replyToReviewComment };
