// gemini-sidecar/tests/test_merge_guard_mcp_array_flags.js
// @ai-rules:
// 1. [Constraint]: Test-only file -- classifies MCP tool calls via mg.classifyTool() without executing them.
// 2. [Coverage]: Regression harness for R2-SEC-1: array-valued flags (method, field, raw_field) in apiTokens().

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
