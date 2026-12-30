#!/bin/bash
# gemini-sidecar/hooks/validate-reviewer-bash.sh
# @ai-rules:
# 1. [Pattern]: Claude Code subagent-level PreToolUse hook (frontmatter `hooks:` field,
#    NOT the global settings.json hook registered by cli-setup.js). Wired per-subagent
#    in gemini-sidecar/agents/reviewers/*.md frontmatter, matcher "Bash".
# 2. [Constraint]: Read hook JSON from STDIN only (never argv -- avoids ARG_MAX/E2BIG).
#    Exit 2 (with stderr message) blocks the tool call; exit 0 allows it.
# 3. [Contract]: Defense-in-depth blocklist, NOT an exhaustive sandbox. This is layer 3 of 3:
#    (1) reviewer subagents' `tools:` allowlist (no Write/Edit/NotebookEdit), (2) native
#    Claude Code `permissions.deny` rules (--settings code-reviewer-permissions.json,
#    engine-enforced, shell-operator-aware), (3) this hook (custom regex, catches what the
#    denylist can't express, e.g. flag-insertion, indirection, heredoc-interpreter forms).
#    See gemini-sidecar/rules/code_reviewer.md Hard Rules for the documented residual-risk
#    trade-off (bypass risk + false-positive risk, both accepted) and the tracked sandboxing
#    follow-up (OS-level enforcement, gated on an OpenShift SCC/bubblewrap compatibility probe).
# 4. [Contract]: MUST fail CLOSED (exit 2), never fail OPEN (exit 0), on any extraction
#    failure -- missing node, parse error, or timeout. An empty command is only ever
#    "allow" when extraction explicitly succeeded and the command was genuinely empty.
# 5. [Gotcha]: Read-only commands (git diff/log/blame, rg, find, cat) must NOT match any
#    pattern below -- reviewer subagents need these for their actual job.

set -uo pipefail

HOOK_T0=$SECONDS
HOOK_BUDGET="${HOOK_BUDGET_SEC:-8}"
if ! [[ "$HOOK_BUDGET" =~ ^[0-9]{1,4}$ ]] || [ "$((10#$HOOK_BUDGET))" -gt 3600 ]; then
    echo "Blocked: Invalid HOOK_BUDGET_SEC — failing closed" >&2
    exit 2
fi
HOOK_BUDGET=$((10#$HOOK_BUDGET))
tmo() {
    local cap="$1" left=$((10#$HOOK_BUDGET - (SECONDS - HOOK_T0)))
    [ "$left" -lt 1 ] && return 1
    [ "$left" -lt "$cap" ] && cap="$left"
    echo "$cap"
}
deny_budget() {
    echo "Blocked: Hook time budget exhausted before the call could be validated — failing closed" >&2
    exit 2
}
deny_fatal() {
    echo "Blocked: hook internal error (${1:-unknown})" >&2
    exit 2
}

HOOK_DIR="$(CDPATH='' cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

if ! command -v node >/dev/null 2>&1; then
  echo "Blocked: node runtime unavailable, cannot validate command safely, failing closed" >&2
  exit 2
fi

t=$(tmo 5) || deny_budget
PARSED=$(timeout -k 1 "$t" node -e "
  const containsNulByte = (v) => {
    if (typeof v === 'string') return v.includes('\0');
    if (Array.isArray(v)) return v.some(containsNulByte);
    if (v && typeof v === 'object') return Object.keys(v).some((k) => k.includes('\0') || containsNulByte(v[k]));
    return false;
  };
  const chunks = [];
  process.stdin.on('data', (chunk) => { chunks.push(chunk); });
  process.stdin.on('end', () => {
    const raw = Buffer.concat(chunks);
    if (raw.includes(0)) {
      process.stdout.write('NUL');
      return;
    }
    try {
      const data = JSON.parse(raw.toString('utf8'));
      if (containsNulByte(data)) {
        process.stdout.write('NUL');
        return;
      }
      if (!data || typeof data !== 'object' || Array.isArray(data)) {
        process.stdout.write('ERR');
        return;
      }
      if (!data.tool_input || typeof data.tool_input !== 'object' || Array.isArray(data.tool_input) || typeof data.tool_input.command !== 'string') {
        process.stdout.write('ERR');
        return;
      }
      process.stdout.write('OK:' + data.tool_input.command);
    } catch (e) {
      process.stdout.write('ERR');
    }
  });
" 2>/dev/null)
NODE_STATUS=$?

if [ "$PARSED" = "NUL" ]; then
  echo "Blocked: NUL/ANSI-C byte rejected — failing closed" >&2
  exit 2
elif [ "$NODE_STATUS" -ne 0 ]; then
  echo "Blocked: Hook runtime/OS failure (rc=${NODE_STATUS}) — failing closed" >&2
  exit 2
elif [[ "$PARSED" != OK:* ]]; then
  echo "Blocked: could not parse hook input or validator timed out, failing closed" >&2
  exit 2
fi

COMMAND="${PARSED#OK:}"
[ -z "$COMMAND" ] && exit 0

# Join backslash-newline continuations the way bash itself does when it executes this
# string (deletes both characters, concatenating with no inserted space). Real
# (non-continuation) newlines are deliberately NOT collapsed yet -- the position-based
# checks below run against JOINED (still multi-line) so grep's default per-line
# behavior gives `^` a free per-line anchor, catching a substitution/ANSI-C construct
# that starts a genuine new statement on its own line, not just after a literal ;/&/|.
# Collapsing to a single line happens AFTER those checks, right before UNQUOTED.
t=$(tmo 1) || deny_budget
if ! JOINED=$(printf '%s' "$COMMAND" | timeout -k 1 "$t" sed -z 's/\\\n//g'); then
  echo "Blocked: sed normalization failed — failing closed" >&2
  exit 2
fi

# Source shared ERE grammar, helpers, and lazy builders BEFORE the first grep_ere check.
unset _DARWIN_COMMON_PATTERNS_LOADED
if [[ ! -r "$HOOK_DIR/common-patterns.sh" ]] || ! source "$HOOK_DIR/common-patterns.sh" || [[ "${_DARWIN_COMMON_PATTERNS_LOADED:-0}" != "1" ]]; then
  deny_fatal "missing common-patterns.sh"
fi

_H="${HOME:-}"
_HOME_ESC=$(printf '%s' "${_H%/}" | sed 's/[][\.^*+$(){}|?]/\\&/g') || deny_fatal "HOME sed escape failed"
_P_DIR="$(pwd 2>/dev/null || printf '%s' "${PWD:-}")"
_PWD_ESC=$(printf '%s' "${_P_DIR%/}" | sed 's/[][\.^*+$(){}|?]/\\&/g') || deny_fatal "PWD sed escape failed"
build_home_group "$_HOME_ESC" "$_PWD_ESC" || deny_fatal "build_home_group failed"

# ANSI-C quoting ($'...') lets bash interpret \xNN/\oNNN escapes into arbitrary literal
# bytes at parse time -- the only standard construct that can produce a command name
# (e.g. "rm") without its literal text ever appearing anywhere in $COMMAND for the
# checks below to see. Legitimate reviewer commands (git/grep/find/rg/cat) never need
# this construct; block it outright rather than trying to decode every escape form.
if grep_ere "$JOINED" "\$'"; then
  echo "Blocked: ANSI-C quoting (\$'...') is not permitted -- reviewer subagents are read-only." >&2
  exit 2
fi

# A command that STARTS a statement with a substitution ($(...), a backtick
# expression, OR a bare variable expansion ($VAR, ${VAR})) is computing its own
# command name dynamically -- this covers ANY mechanism that decodes to a command
# name at runtime (base64, printf hex-escapes, echo -e, variable-splitting across
# multiple assignments like `A=r;B=m;$A$B`, etc.), since the check is on POSITION,
# not content or how the value was constructed. A dangerous verb split across two
# separately-assigned variables never appears as a contiguous substring anywhere in
# $COMMAND for the word-boundary checks below to see -- blocking ANY variable
# reference in the command-name position closes this regardless of how many
# variables the value was assembled from. Legitimate read-only commands use
# variables and substitution as an ARGUMENT (e.g. `git log $BRANCH`,
# `git log $(cat ref.txt)`), never as the executable position. Checked at
# start-of-command AND after any command separator (;, &, |) -- not just the very
# start of the whole string -- so `true; $(echo r)m -rf /data` and
# `A=r;B=m;$A$B -rf /data` are both caught, not just position 0.
# Running this against JOINED (real newlines still present, grep's default per-line
# mode) also catches a substitution/variable starting a genuine new statement on its
# own line (`some_cmd\n$(echo r)m -rf /data`) via the same `^` anchor.
# `["']*` tolerates the construct being wrapped in quotes (`"$(...)"`), which would
# otherwise dodge a bare `^\$\(` anchor while still resolving to the same
# dynamically-computed command at execution time.
if grep_ere "$JOINED" -E '(^|[;&|({])[[:space:]]*["'"'"']*(\$\(|`|\$[A-Za-z_{])'; then
  echo "Blocked: command substitution or variable expansion as the command itself is not permitted." >&2
  exit 2
fi

# Normalize quotes and escapes via merge-guard.js
# This strips comments, resolves unquoted variables, handles heredocs, etc.
# --flatten-newlines converts non-continuation newlines into semicolons.
GIT_LIT_OK="0"
t=$(tmo 5) || deny_budget
exec 3< <(printf '%s' "$COMMAND" | timeout -k 1 "$t" node "$HOOK_DIR/merge-guard.js" --normalize --flatten-newlines --git-lit-ok 2>/dev/null)
_NORM_PID=$!
_NORM_OK=0
if IFS= read -r -d '' _S <&3 && IFS= read -r -d '' STRIPPED_CMD <&3 && IFS= read -r -d '' NORM_CMD <&3 && IFS= read -r -d '' HTTP_MUT <&3 && IFS= read -r -d '' GIT_LIT_OK <&3 && [ "$_S" = "OK" ]; then
    _NORM_OK=1
fi
exec 3<&-
wait "$_NORM_PID" 2>/dev/null
NORM_RC=$?

if [ "$NORM_RC" -eq 2 ]; then
  echo "Blocked: NUL/ANSI-C byte rejected — failing closed" >&2
  exit 2
elif [ "$NORM_RC" -eq 3 ]; then
  echo "Blocked: command normalization limit exceeded or unanalyzable nested wrapper — failing closed" >&2
  exit 2
elif [ "$NORM_RC" -ne 0 ] || [ "$_NORM_OK" -ne 1 ]; then
  echo "Blocked: Hook runtime/OS failure (rc=${NORM_RC}) — failing closed" >&2
  exit 2
fi

_sd_rc=0
CHECK_COMMAND=$(strip_devnull "$COMMAND") || _sd_rc=$?
[ "$_sd_rc" -eq 0 ] && { NORM_CMD=$(strip_devnull "$NORM_CMD") || _sd_rc=$?; }
[ "$_sd_rc" -eq 0 ] && { STRIPPED_CMD=$(strip_devnull "$STRIPPED_CMD") || _sd_rc=$?; }
if [ "$_sd_rc" -eq 2 ]; then
  deny_budget
elif [ "$_sd_rc" -ne 0 ]; then
  echo "Blocked: sed normalization failed — failing closed" >&2
  exit 2
fi
COLLAPSED_CMD=""
if [ -n "$STRIPPED_CMD" ]; then
  t=$(tmo 1) || deny_budget
  if ! COLLAPSED_CMD=$(printf '%s' "$STRIPPED_CMD" | timeout -k 1 "$t" tr -d "\"'\\\\"); then
    echo "Blocked: tr normalization failed or timed out — failing closed" >&2
    exit 2
  fi
fi

build_block_pattern "$GIT_LIT_OK" "$_HOME_GROUP" || deny_fatal "build_block_pattern failed"
build_cred_read_pattern "$_HOME_GROUP" || deny_fatal "build_cred_read_pattern failed"

if grep_ere "$NORM_CMD
$STRIPPED_CMD
$COLLAPSED_CMD
$CHECK_COMMAND
$COMMAND" -iE "$BLOCK_PATTERN" || grep_ere "$NORM_CMD
$STRIPPED_CMD
$COLLAPSED_CMD" -iE "$CRED_READ_PATTERN"; then
  # Bound + redact the logged command: blocked commands can legitimately contain
  # secrets that must not reach pod logs.
  LOG_COMMAND=$(redact_cmd "$COMMAND" | cut -c1-200)
  echo "Blocked: reviewer subagents are read-only. Command matched a mutation pattern: $LOG_COMMAND" >&2
  exit 2
fi

# Mutating HTTP requests via curl, wget, or HTTPie/xh
_HTTP_MUT_FLAG=0
_HTTP_PROBE="$NORM_CMD
$STRIPPED_CMD
${COLLAPSED_CMD-}"
if [ "$HTTP_MUT" = "1" ]; then
    _HTTP_MUT_FLAG=1
elif grep_ere "$_HTTP_PROBE" -iE "${_HTTP_ANCHOR}(([^[:space:]]*/)?curl\b[^;&|\`]*[[:space:]]((-X|--request)[[:space:]=]*(POST|PUT|DELETE|PATCH)\b|--(form|json|up|expand-(data|form|json|up))[a-z-]*)|([^[:space:]]*/)?wget\b[^;&|\`]*[[:space:]](--post-|--body-|--met[a-z-]*[[:space:]=]*(POST|PUT|DELETE|PATCH)\b)|([^[:space:]]*/)?(http|https|xh|xhs)[[:space:]]+([^;&|\`]*[[:space:]])?((POST|PUT|DELETE|PATCH)\b|--raw([[:space:]=]|$)))"; then
    _HTTP_MUT_FLAG=1
elif grep_ere "$_HTTP_PROBE" -E "${_HTTP_ANCHOR}([^[:space:]]*/)?curl\b[^;&|\`]*[[:space:]]-[A-WYZa-z0-9]*[FT]"; then
    _HTTP_MUT_FLAG=1
fi

if [ "$_HTTP_MUT_FLAG" = "1" ]; then
  LOG_COMMAND=$(redact_cmd "$COMMAND" | cut -c1-200)
  echo "Blocked: reviewer subagents are read-only. Mutating HTTP requests are not permitted: $LOG_COMMAND" >&2
  exit 2
fi

exit 0
