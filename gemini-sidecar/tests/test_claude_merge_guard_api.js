// gemini-sidecar/tests/test_claude_merge_guard_api.js
// @ai-rules:
// 1. [Constraint]: Test-only file -- regression coverage for claudeMergeGuard() on gh/glab api reads,
//    Hint: propagation on api merge denials, mid-word brace expansion, and xargs -l wrappers.
// 2. [Coverage]: Exercises both mutating ('developer') and read-only ('code_reviewer') paths via claudeMergeGuard
//    against a throwaway git repo on branch feat/x.

const { describe, it, before, after } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { execFileSync } = require('child_process');
const { claudeMergeGuard } = require('../claude-guard');

const git = (cwd, ...args) =>
  execFileSync('git', ['-c', 'user.name=t', '-c', 'user.email=t@t', ...args], { cwd, encoding: 'utf8' }).trim();

let repoFeat;
before(() => {
  repoFeat = fs.mkdtempSync(path.join(os.tmpdir(), 'cg-api-'));
  git(repoFeat, 'init', '-q', '-b', 'main');
  git(repoFeat, 'commit', '-q', '--allow-empty', '-m', 'init');
  git(repoFeat, 'checkout', '-q', '-b', 'feat/x');
});
after(() => {
  fs.rmSync(repoFeat, { recursive: true, force: true });
});

const bash = (command, cwd = repoFeat) => ({ tool_name: 'Bash', tool_input: { command }, cwd });
const NOT_APPROVED = { fetchApproval: async () => ({ approved: false }), sidecarPort: 1 };

describe('claudeMergeGuard: gh/glab api reads and codereview gap fixes', () => {
  it('allows developer read-only glab api with quoted $ID', async () => {
    const res = await claudeMergeGuard(bash('glab api "projects/$ID/merge_requests?state=opened"'), {
      ...NOT_APPROVED,
      role: 'developer',
      workStyle: 'autonomous',
    });
    assert.equal(res, null);
  });

  it('allows code_reviewer read-only gh api pulls query', async () => {
    const res = await claudeMergeGuard(bash('gh api "repos/o/r/pulls?state=open"'), {
      ...NOT_APPROVED,
      role: 'code_reviewer',
      workStyle: '',
    });
    assert.equal(res, null);
  });

  it('denies developer unapproved gh api merge PUT with Hint:', async () => {
    const res = await claudeMergeGuard(bash('gh api -X PUT repos/o/r/pulls/1/merge'), {
      ...NOT_APPROVED,
      role: 'developer',
      workStyle: 'autonomous',
    });
    assert.notEqual(res, null);
    assert.ok(String(res).includes('Hint:'), `Expected Hint: in denial reason, got: ${res}`);
  });

  it('denies developer unquoted mid-word brace expansion curl merge', async () => {
    const res = await claudeMergeGuard(bash('curl -X PUT https://api.github.com/repos/o/r/pulls/1/mer{ge,x}'), {
      ...NOT_APPROVED,
      role: 'developer',
      workStyle: 'autonomous',
    });
    assert.notEqual(res, null);
  });

  it('denies developer xargs -l git push', async () => {
    const res = await claudeMergeGuard(bash('echo origin main | xargs -l git push'), {
      ...NOT_APPROVED,
      role: 'developer',
      workStyle: 'autonomous',
    });
    assert.notEqual(res, null);
  });
});
