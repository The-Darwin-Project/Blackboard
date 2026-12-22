// gemini-sidecar/spawn-env.js
// @ai-rules:
// 1. [Security]: Strip Brain task/registration secrets (DARWIN_TASK_TOKEN, DARWIN_REG_NONCE, DARWIN_RECONNECT_TOKEN) from child CLI env.
// 2. [Constraint]: DARWIN_RUN_TOKEN is a local per-spawn hook nonce and MUST stay intact in child env.
// 3. [Pattern]: Pure non-mutating copy of env so process.env is never mutated.

const STRIPPED_ENV_KEYS = ['DARWIN_TASK_TOKEN', 'DARWIN_REG_NONCE', 'DARWIN_RECONNECT_TOKEN'];

function stripTaskTokens(env = process.env) {
  const cleaned = { ...env };
  for (const key of STRIPPED_ENV_KEYS) {
    delete cleaned[key];
  }
  return cleaned;
}

module.exports = { stripTaskTokens, STRIPPED_ENV_KEYS };
