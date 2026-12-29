// gemini-sidecar/vcs-mcp.js
// @ai-rules:
// 1. [Pattern]: Zero-dep stdio JSON-RPC 2.0 MCP server (protocol 2024-11-05). Logs ONLY to stderr.
// 2. [Constraint]: Exactly 7 DarwinVCS tools (D-2); payload-guarded for all top-level roles (D-3).
'use strict';

const readline = require('readline');
const { isPlainObj, hasOwn, redactTokens } = require('./vcs-mcp-guard');
const gh = require('./vcs-mcp-github');
const gl = require('./vcs-mcp-gitlab');

const S = (description) => ({ type: 'string', description });
const I = (description) => ({ type: 'integer', description });
const tool = (name, description, properties, required, ro) => ({
  name, description,
  inputSchema: { type: 'object', properties, required },
  annotations: { readOnlyHint: Boolean(ro) },
});

const GH_PR = { owner: S('GitHub org/owner'), repo: S('Repository name'), pull_number: I('PR number') };
const GL_MR = { project_id: S('GitLab project path (group/repo) or numeric ID string'), mr_iid: I('MR IID') };

const TOOLS = [
  tool('get_pr_summary', 'Get GitHub PR metadata, check-runs, and commit status.', GH_PR, ['owner', 'repo', 'pull_number'], true),
  tool('list_pr_comments', 'List GitHub PR issue and review comments.', { ...GH_PR, per_page: I('Max per type (1-100)'), page: I('Page number (default 1)') }, ['owner', 'repo', 'pull_number'], true),
  tool('post_pr_comment', 'Post a benign GitHub PR comment (blocks /merge and Prow commands).', { ...GH_PR, body: S('Comment markdown') }, ['owner', 'repo', 'pull_number', 'body'], false),
  tool('reply_to_review_comment', 'Reply to a GitHub PR review comment (blocks /merge and Prow commands).', { ...GH_PR, comment_id: I('Review comment ID'), body: S('Reply markdown') }, ['owner', 'repo', 'pull_number', 'comment_id', 'body'], false),
  tool('get_mr_summary', 'Get GitLab MR metadata and latest pipeline.', GL_MR, ['project_id', 'mr_iid'], true),
  tool('list_mr_notes', 'List GitLab MR notes.', { ...GL_MR, per_page: I('Max notes (1-100)'), page: I('Page number (default 1)') }, ['project_id', 'mr_iid'], true),
  tool('post_mr_note', 'Post a benign GitLab MR note (blocks /merge and Prow commands).', { ...GL_MR, body: S('Note markdown') }, ['project_id', 'mr_iid', 'body'], false),
];

const HANDLERS = {
  get_pr_summary: gh.getPrSummary,
  list_pr_comments: gh.listPrComments,
  post_pr_comment: gh.postPrComment,
  reply_to_review_comment: gh.replyToReviewComment,
  get_mr_summary: gl.getMrSummary,
  list_mr_notes: gl.listMrNotes,
  post_mr_note: gl.postMrNote,
};

async function handleToolCall(name, args) {
  try {
    if (!hasOwn(HANDLERS, name)) throw new Error(`Unknown tool: ${name}`);
    if (!isPlainObj(args)) throw new Error('Tool arguments must be a JSON object');
    const res = await HANDLERS[name](args);
    return { content: [{ type: 'text', text: JSON.stringify(res, null, 2) }] };
  } catch (err) {
    const msg = redactTokens(err?.message || String(err));
    console.error(`[DarwinVCS] ${name} error: ${msg}`);
    return { isError: true, content: [{ type: 'text', text: msg }] };
  }
}

function send(msg) { process.stdout.write(JSON.stringify(msg) + '\n'); }

if (require.main === module) {
  process.stdout.on('error', (err) => {
    if (err && err.code === 'EPIPE') process.exit(0);
    console.error('[DarwinVCS] stdout error:', redactTokens(err?.message || err));
    process.exit(1);
  });
  const rl = readline.createInterface({ input: process.stdin, terminal: false });
  rl.on('close', () => process.exit(0));
  rl.on('line', (line) => {
    if (!line.trim()) return;
    let req;
    try { req = JSON.parse(line); } catch {
      return send({ jsonrpc: '2.0', id: null, error: { code: -32700, message: 'Parse error' } });
    }
    if (!isPlainObj(req)) return;
    const { id, method, params } = req;
    if (method === 'notifications/initialized' || id === undefined) return;
    if (method === 'initialize') {
      return send({ jsonrpc: '2.0', id, result: { protocolVersion: '2024-11-05', capabilities: { tools: {} }, serverInfo: { name: 'DarwinVCS', version: '1.0.0' } } });
    }
    if (method === 'tools/list') return send({ jsonrpc: '2.0', id, result: { tools: TOOLS } });
    if (method === 'tools/call') {
      const { name, arguments: args } = params || {};
      handleToolCall(name, args === undefined ? {} : args)
        .then((result) => send({ jsonrpc: '2.0', id, result }))
        .catch((err) => { console.error('[DarwinVCS] send error:', redactTokens(err?.message || err)); });
      return;
    }
    send({ jsonrpc: '2.0', id, error: { code: -32601, message: `Method not found: ${method}` } });
  });
  console.error('[DarwinVCS] MCP server started');
}

module.exports = { TOOLS, handleToolCall };
