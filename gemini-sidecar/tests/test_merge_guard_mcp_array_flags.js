// gemini-sidecar/tests/test_merge_guard_mcp_array_flags.js
// @ai-rules:
// 1. [Constraint]: Test-only file -- classifies MCP tool calls via mg.classifyTool() without executing them.
// 2. [Coverage]: Regression harness for R2-SEC-1 (array-valued flags in apiTokens()) and clustered short flags (-iXPUT, -if).

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const mg = require('../hooks/merge-guard.js');

describe('merge-guard R2-SEC-1 MCP array flags', () => {
  const api = (flags) => mg.classifyTool('mcp__GitLab__glab_api', { args: ['projects/1/repository/commits'], flags }).guard;

  it('guards POST with field array containing protected branch after feature branch', () => {
    assert.equal(api({ method: 'POST', field: ['branch=feature', 'branch=main'] }), true);
  });

  it('guards POST with raw_field array containing protected branch after feature branch', () => {
    assert.equal(api({ method: 'POST', raw_field: ['branch=feature', 'branch=main'] }), true);
  });

  it('guards array method containing GET then PUT against protected branch', () => {
    assert.equal(api({ method: ['GET', 'PUT'], field: 'branch=main' }), true);
  });

  it('allows POST with field array containing non-branch field then feature branch', () => {
    assert.equal(api({ method: 'POST', field: ['content=x', 'branch=feature'] }), false);
  });

  it('allows POST with field array containing feature branch then non-branch field', () => {
    assert.equal(api({ method: 'POST', field: ['branch=feature', 'content=x'] }), false);
  });
});

describe('merge-guard MCP glab_api clustered short flags', () => {
  const guardFor = (input) => mg.classifyTool('mcp__GitLab__glab_api', input).guard;

  it('guards clustered -iXPUT against merge endpoint via flags', () => {
    assert.equal(guardFor({ args: ['projects/1/merge_requests/5/merge'], flags: '-iXPUT' }), true);
  });

  it('guards clustered -iXPUT against merge endpoint in args string', () => {
    assert.equal(guardFor({ args: 'projects/1/merge_requests/5/merge -iXPUT' }), true);
  });

  it('guards clustered -if branch=main against commits endpoint', () => {
    assert.equal(guardFor({ args: ['projects/1/repository/commits'], flags: '-if branch=main' }), true);
  });

  it('allows GET read on merge_requests list', () => {
    assert.equal(guardFor({ args: ['projects/1/merge_requests?state=opened'] }), false);
  });

  it('allows -i-only GET read on merge endpoint', () => {
    assert.equal(guardFor({ args: ['projects/1/merge_requests/5/merge'], flags: '-i' }), false);
  });
});
