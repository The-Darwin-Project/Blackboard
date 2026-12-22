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

grep_ere() {
    local txt="$1"
    shift
    if declare -F tmo >/dev/null 2>&1; then
        local _gt
        _gt=$(tmo 2 2>/dev/null) || deny_budget
        printf '%s\n' "$txt" | timeout -k 1 "$_gt" /usr/bin/grep -q "$@" 2>/dev/null
    else
        printf '%s\n' "$txt" | /usr/bin/grep -q "$@" 2>/dev/null
    fi
    local ps=("${PIPESTATUS[@]}")
    [ "${ps[1]:-2}" -eq 1 ] && return 1
    return 0
}

HOOK_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

redact_cmd() {
    local t out
    t=$(tmo 1 2>/dev/null) || { printf '<command redacted>'; return 0; }
    out=$(printf '%s' "$1" | timeout -k 1 "$t" node "$HOOK_DIR/merge-guard.js" --redact 2>/dev/null) && printf '%s' "$out" || printf '<command redacted>'
}

if ! command -v node >/dev/null 2>&1; then
  echo "Blocked: node runtime unavailable, cannot validate command safely, failing closed" >&2
  exit 2
fi

_H="${HOME:-}"
_HOME_ESC=$(printf '%s' "${_H%/}" | sed 's/[.[\*^$()+?{|]/\\&/g')
_P_DIR="$(pwd 2>/dev/null || printf '%s' "${PWD:-}")"
_PWD_ESC=$(printf '%s' "${_P_DIR%/}" | sed 's/[.[\*^$()+?{|]/\\&/g')
_HOME_GROUP="(~([+-]?[A-Za-z0-9._-]+|[+-])?|\\\$HOME|\\\$\\{HOME([^}]*)?\\}|/?home/[^/[:space:];&|]+|/?tekton/home|/?root|/?opt/app-root/src${_HOME_ESC:+|/?${_HOME_ESC#/}}${_PWD_ESC:+|/?${_PWD_ESC#/}})"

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
t=$(tmo 5) || deny_budget
exec 3< <(printf '%s' "$COMMAND" | timeout -k 1 "$t" node "$HOOK_DIR/merge-guard.js" --normalize --flatten-newlines 2>/dev/null)
_NORM_PID=$!
_NORM_OK=0
if IFS= read -r -d '' _S <&3 && IFS= read -r -d '' STRIPPED_CMD <&3 && IFS= read -r -d '' NORM_CMD <&3 && IFS= read -r -d '' HTTP_MUT <&3 && [ "$_S" = "OK" ]; then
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

# Strip /dev/null redirect idioms from the normalized outputs
strip_devnull() {
  local st
  st=$(tmo 1 2>/dev/null) || return 2
  printf '%s' "$1" | timeout -k 1 "$st" sed -E 's#(^|[[:space:];&|(){`])[0-9]+>>?[[:space:]]*/dev/null#\1#g; s#>>?[[:space:]]*/dev/null##g'
}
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

_DQ='"'; _SQ="'"
_V="(\\\\${_DQ}([^${_DQ}\\\\]|\\\\.)*\\\\${_DQ}|${_SQ}\\\\${_SQ}${_SQ}[^${_SQ}]*${_SQ}\\\\${_SQ}${_SQ}|\\\\${_SQ}[^${_SQ}]*\\\\${_SQ}|${_DQ}([^${_DQ}\\\\]|\\\\.)*${_DQ}|${_SQ}([^${_SQ}]|${_SQ}\\\\${_SQ}${_SQ})*${_SQ}|([^[:space:];&|${_DQ}${_SQ}\\\\]|\\\\.)+)"
GIT_GAP="((-[^[:space:];&|]+)([[:space:]]+${_V})?[[:space:]]+)*"
# Statement anchor including start-of-line, semicolons, pipes, subshells, backticks, negation, and shell keywords
STATEMENT_ANCHOR='(^|[;&|(){`]|(\b(then|do|else|elif|if|while|until|coproc)\b))([[:space:]]*!)?'"([[:space:]]*[0-9]*(<>|&>>?|>>?\\|?|<<?<?|<&|>&)[[:space:]]*${_V}[[:space:]]+)*"
# Execution wrappers (sudo/env/command/exec/nohup/nice/time/xargs/setsid/stdbuf/ionice/taskset/chrt/doas/coproc/nsenter/unshare/watch/busybox/runuser/script/chroot/parallel/eval/find -exec, flock, timeout)
_P='([^[:space:]]*/)?'
_WFLAGS="([[:space:]]+-[^[:space:];&|]*([[:space:]]+${_V})?)*"
_ENV_WRAP="${_P}env([[:space:]]+(-[^[:space:];&|]*([[:space:]]+${_V})?|[A-Za-z_][A-Za-z0-9_]*=${_V}))*"
_FLOCK_WRAP="${_P}flock${_WFLAGS}([[:space:]]+${_V}${_WFLAGS}([[:space:]]+(-[A-Za-z]*c|--command))?)?"
_TIMEOUT_WRAP="${_P}timeout([[:space:]]+((-[A-Za-z]*[sk]|--(s|k)[a-z-]*)[[:space:]]+${_V}|-[^[:space:];&|]+|[0-9]+(\.[0-9]+)?[a-z]?))*"
_FIND_WRAP="${_P}find([[:space:]]+${_V})*[[:space:]]+-(exec|execdir|ok|okdir)"
_EVAL_WRAP="${_P}eval([[:space:]]+--?)?([[:space:]]+${_V})*[[:space:]${_DQ}${_SQ}]+([A-Za-z_][A-Za-z0-9_]*=${_V}[[:space:]${_DQ}${_SQ}]+)*"
WRAPPERS="(((${_P}(sudo|command|exec|nohup|nice|time|xargs|setsid|stdbuf|ionice|doas|coproc|nsenter|unshare|watch|busybox|script|parallel)${_WFLAGS}|${_P}(taskset|chrt|chroot|runuser|su)${_WFLAGS}([[:space:]]+${_V}${_WFLAGS})?|${_ENV_WRAP}|${_FLOCK_WRAP}|${_TIMEOUT_WRAP}|${_FIND_WRAP})[[:space:]]+|${_EVAL_WRAP})*)"
_INLINE_STEP="(${_P}((r?ba|z|da|(r|m|pd)?k|a|t?c)?sh|fish)\\b[^;&|]*-[A-Za-z]*c[A-Za-z]*|${_P}sudo\\b([[:space:]]+${_V})*[[:space:]]+(-[A-Za-z]*[si][A-Za-z]*|--shell|--login)([^;&|]*[;&|])*|${_P}(su|runuser)\\b[^;&|]*(-[A-Za-z]*c[A-Za-z]*|--(c|se|sh)[a-z-]*)|${_P}script\\b[^;&|]*(-[A-Za-z]*c[A-Za-z]*|--c[a-z-]*)|${_P}eval\\b([[:space:]]+--?)?([^;&|]*[;&|]|([[:space:]]+${_V})*)|${_P}env\\b([[:space:]]+${_V})*[[:space:]]+(-[A-Za-z]*S|--s[a-z-]*)|${_P}flock\\b([[:space:]]+${_V})*[[:space:]]+(-[A-Za-z]*c|--command)([[:space:]]+${_V})?|${_P}find\\b([[:space:]]+${_V})*[[:space:]]+-(exec|execdir|ok|okdir)|${_P}watch\\b${_WFLAGS}([[:space:]]+${_V}|[^;&|]*[;&|])*)([[:space:]]+(--?|[-+][oO][[:space:]]+${_V}|[-+][A-Za-z0-9_-]+))*[[:space:]]*=?[[:space:]${_DQ}${_SQ}]*([A-Za-z_][A-Za-z0-9_]*=${_V}[[:space:]${_DQ}${_SQ}]+)*${WRAPPERS}"
_INLINE_WRAP="${STATEMENT_ANCHOR}[[:space:]]*([A-Za-z_][A-Za-z0-9_]*=${_V}[[:space:]]+)*${WRAPPERS}${_INLINE_STEP}(${_INLINE_STEP})?"
GIT_BIN='([^[:space:]]*/)?git'
_GIT_MUT_SUB='(commit|commit-tree|push|merge|send-pack|config|credential(-[a-z0-9_-]+)?)($|[^-[:alnum:]_])'

# End-of-flow Git mutations: commit, push, merge, send-pack, config, credential (anchored to statement position or inline wrapper)
BLOCK_PATTERN="${STATEMENT_ANCHOR}[[:space:]]*([A-Za-z_][A-Za-z0-9_]*=${_V}[[:space:]]+)*${WRAPPERS}${GIT_BIN}[[:space:]]+${GIT_GAP}${_GIT_MUT_SUB}"
BLOCK_PATTERN+="|${_INLINE_WRAP}${GIT_BIN}[[:space:]]+${GIT_GAP}${_GIT_MUT_SUB}"
_GIT_DYN_TAIL="${GIT_BIN}([[:space:]]+(-[Cc]|--git-dir|--work-tree|--namespace|--config-env)[[:space:]]+${_V}|[[:space:]]+--?[A-Za-z0-9_-]+(=${_V})?)*[[:space:]]+(\\\$[A-Za-z_{]|\\\$\\(|\`)"
BLOCK_PATTERN+="|${STATEMENT_ANCHOR}[[:space:]]*([A-Za-z_][A-Za-z0-9_]*=${_V}[[:space:]]+)*${WRAPPERS}${_GIT_DYN_TAIL}"
BLOCK_PATTERN+="|${_INLINE_WRAP}${_GIT_DYN_TAIL}"
BLOCK_PATTERN+="|${STATEMENT_ANCHOR}[[:space:]]*([A-Za-z_][A-Za-z0-9_]*=${_V}[[:space:]]+)*${WRAPPERS}${_P}env\\b([[:space:]]+${_V})*[[:space:]]+(-[A-Za-z]*S|--s[a-z-]*)(=|[[:space:]]*)((${_DQ}([^${_DQ}\\\\]|\\\\.)*(\\\\_|\\\\c)([^${_DQ}\\\\]|\\\\.)*${_DQ})|(${_SQ}[^${_SQ}]*(\\\\_|\\\\c)[^${_SQ}]*${_SQ})|[^[:space:];&|]*(\\\\_|\\\\c))"
BLOCK_PATTERN+="|\\bcd[[:space:]]+([^[:space:];&|]*/)?(\\.git|\"[^\"]*\\.git\")([[:space:]]*[;&]|$).*((>>?|>[[:space:]]*[|])|\\btee([[:space:]]+-[a-zA-Z]+)*)[[:space:]]*([^[:space:]]*/)?config"
# Direct credential helper execution and CLI auth dumps
BLOCK_PATTERN+="|\\b(git-credential-[a-zA-Z0-9_-]+)\\b|([^[:space:]]*/)?git-credential-darwin\\b"
BLOCK_PATTERN+="|(^|[^[:alnum:]_])(\\.?gh(-real)?|glab)([[:space:]]+-[^[:space:]]+([[:space:]]+[^[:space:]]+)?)*[[:space:]]+auth\\b"
# Git alias and config injection bypasses
_GIT_ENV_NAMES='(GIT_CONFIG_[A-Za-z0-9_]*|GIT_TEMPLATE_DIR|GIT_SSH(_COMMAND)?|GIT_EXEC_PATH|GIT_EXTERNAL_DIFF|GIT_PAGER|GIT_SEQUENCE_EDITOR|GIT_EDITOR|GIT_ASKPASS|SSH_ASKPASS)'
BLOCK_PATTERN+='|\bgit\s+.*(-c\s*(alias\b|credential\b|include\b|includeIf\b|core\.|init\.|uploadpack\b|receivepack\b|remote\.|push\.|branch\.[^[:space:]]*\.merge|diff\.|difftool\.|merge\.|mergetool\.|gpg\.|fsmonitor\.|filter\.|pager\.|sequence\.|protocol\.|url\.)|--config-env\b|--exec-path([=\s]|$)|--(upload|receive)-pack([=\s]|$)|--exec([=\s]|$)|\bclone\b[^;&|\`]*[[:space:]](-[A-Za-z0-9]*[cu]|--config([=\s]|$)|--template([=\s]|$))|\bsend-pack\b)'
_GIT_ENV_PFX="(${STATEMENT_ANCHOR}[[:space:]]*([A-Za-z_][A-Za-z0-9_]*=${_V}[[:space:]]+)*${WRAPPERS}|${_INLINE_WRAP})(builtin[[:space:]]+)?"
BLOCK_PATTERN+="|\\b${_GIT_ENV_NAMES}(\\[[^]]*\\])?[[:space:]]*(:|\\+)?=|[A-Za-z_][A-Za-z0-9_]*(\\[[^]]*\\])?[[:space:]]*(:|\\+)?=[[:space:]]*[\"']?${_GIT_ENV_NAMES}\\b|\\({2}[^)]*\\b${_GIT_ENV_NAMES}\\b|${_GIT_ENV_PFX}((export|declare|typeset|readonly|local|unset|read|mapfile|readarray|getopts|select|for|let|env)\\b[^;&|]*\\b${_GIT_ENV_NAMES}\\b|printf\\b([[:space:]]+--)?[[:space:]]+-v([[:space:]]*[\"']?\\\$|[^;&|]*${_GIT_ENV_NAMES}\\b)|(export|unset|declare|typeset|readonly|local|select|read|mapfile|readarray|getopts|env|let)\\b([[:space:]]+(-[A-Za-z0-9]+|--))*[[:space:]]+[\"']?(\\\$|\`)|(declare|typeset|local)[[:space:]]+-[A-Za-z]*n[A-Za-z]*[[:space:]]+[^;&|]*(\\\$|\`)|(read|mapfile|readarray)([[:space:]]+(-[dinNptuOsuCc][[:space:]]+${_V}|-[A-Za-z0-9]+))*[[:space:]]+[\"']?(\\\$|\`))|\\b(export|declare|typeset|readonly|local|unset)\\b[^;&|]*[[:space:]][\"']?(\\\$|\`)|\\benv\\b[^;&|]*[[:space:]][\"']?[^-[:space:];&|=\\\"'A-Za-z_][^[:space:];&|=]*=|\\b${_GIT_ENV_NAMES}\\b.*\\|[^;&]*\\b(xargs|parallel)\\b[^;&|]*[[:space:]](-I|--replace)[^;&|]*\\b(env|export|declare|typeset|readonly|local)\\b"
# Config and hook file redirection/writes or copy/moves
BLOCK_PATTERN+='|((>>?|>[[:space:]]*[|])|\btee([[:space:]]+-[a-zA-Z]+)*)[[:space:]]*[^[:space:]]*(\.git/config|\.gitconfig|\.git/hooks|\.(bashrc|profile|bash_profile|zshrc)(\b|$)|\.curlrc|\.wgetrc|\.config/curl\b|('"${_HOME_GROUP}"'/\.(claude|gemini)(\b|/)))|\b(cp|mv|install|ln)\b.*(\.git/config|\.gitconfig|\.git/hooks|\.(bashrc|profile|bash_profile|zshrc)(\b|$)|\.curlrc|\.wgetrc|\.config/curl\b|('"${_HOME_GROUP}"'/\.(claude|gemini)(\b|/)))'
# Raw reverse-shell pseudo-devices
BLOCK_PATTERN+='|/dev/(tcp|udp)/'
# Cluster / operational mutations (direct and xargs/parallel)
BLOCK_PATTERN+="|\\b(kubectl|oc)\\s+${GIT_GAP}(apply|delete|patch|edit|scale|create|run|exec|replace|rollout)\\b"
BLOCK_PATTERN+="|\\b(xargs|parallel)\\b([^;&|\`]*[[:space:]])?([^[:space:]]*/)?(kubectl|oc|helm|argocd|kargo|tkn)\\b"
# Helm mutations
BLOCK_PATTERN+="|\\bhelm\\s+${GIT_GAP}(install|upgrade|delete|rollback|uninstall)\\b"
# ArgoCD mutations
BLOCK_PATTERN+="|\\bargocd\\s+${GIT_GAP}app\\s+${GIT_GAP}(sync|delete|set)\\b"
# Tekton mutations
BLOCK_PATTERN+="|\\btkn\\s+${GIT_GAP}(pipeline\\s+start|taskrun\\s+create|pipelinerun\\s+cancel)\\b"
# Kargo mutations
BLOCK_PATTERN+="|\\bkargo\\s+${GIT_GAP}(promote|verify)\\b"
# PR / MR merge via CLI
BLOCK_PATTERN+='|(^|[^[:alnum:]_])(\.?gh(-real)?|glab)([[:space:]]+-[^[:space:]]+([[:space:]]+[^[:space:]]+)?)*[[:space:]]+(pr|mr)([[:space:]]+-[^[:space:]]+([[:space:]]+[^[:space:]]+)?)*[[:space:]]+(merge|accept)\b'
# Package publish and versioning
BLOCK_PATTERN+='|\bnpm\s+(publish|version)\b'
# Symlinking sensitive directories
BLOCK_PATTERN+='|\bln\s+.*(/tmp/git-creds|/secrets|/var/run/secrets|/\.ssh|/\.kube|/\.aws|/\.git-credentials)'
# Credential file paths — block read access to sensitive token stores
_BT='`'
_NB='([^{}[:space:];&|]|\{[^{}[:space:];&|]*\})*'
_CRED_OPT_EMPTY="((\{${_NB},${_NB}\}|\\\$\\{[^{}[:space:];&|]*\\}|\\\$[A-Za-z0-9_@*#?!-]+)?)"
_CRED_DOT="(${_CRED_OPT_EMPTY}\.(claude|gemini)(\b|/)|\.[^/[:space:];&|]*([*?\[{${_BT}]|\\\$)|\\\$\\{[^{}[:space:];&|]*[:-=+?][^{}[:space:];&|]*\\.|\\\$\\(|${_BT})"
_CRED_BRACE_DOT="\{([^[:space:];&|]*[,{])?\."
_CRED_BRACE_SEG="([^/[:space:];&|]*\{[^[:space:];&|]*\}[^/[:space:];&|]*/)"
_CRED_TRAV="((\./)+|(([^/[:space:];&|\$${_BT}]|\\\$\\([^)]*\\)|${_BT}[^${_BT}]*${_BT}|\\\$|${_BT})+/)*(\.\./)+([^/[:space:];&|]+/)*)"
_CRED_TAIL="((${_CRED_TRAV})?${_CRED_DOT}|${_CRED_BRACE_DOT}|${_CRED_BRACE_SEG}+(${_CRED_TRAV})?(${_CRED_DOT}|${_CRED_BRACE_DOT}))"
_CRED_HOME_TAIL="(${_CRED_TAIL}|(${_CRED_TRAV})?(\\\$[A-Za-z_{]|[@?+!*]\\())"
CRED_READ_PATTERN='(^|[[:space:]=<>"'\''@{},:(])((((\.\.?/+)*\.\.)?)'"${_HOME_GROUP}"'/('"${_CRED_HOME_TAIL}"'|\{[^[:space:];&|]*\.(claude|gemini))|'"${_HOME_GROUP}"'[^/[:space:];&|]*\{[^}[:space:];&|]*(/\.\.|(\.(claude|gemini)(\b|/)|\.[^/[:space:];&|]*[*?\[{]))|'"${_HOME_GROUP}"'[^/[:space:];&|]*\{'"${_NB}"'/[^}[:space:];&|]*\}/?'"${_CRED_HOME_TAIL}"'|'"${_HOME_GROUP}"'[^/[:space:];&|]*\{'"${_NB}"'\}/'"${_CRED_HOME_TAIL}"'|\{[^[:space:];&|]*'"${_HOME_GROUP}"'[^[:space:];&|]*\}/?'"${_CRED_HOME_TAIL}"'|/proc/[^[:space:];&|]*([*?$[{]|/(root|cwd|fd|environ|mem)(\b|/)|/task/))'
CRED_READ_PATTERN+='|(/home/[^/[:space:];&|]+|/tekton/home|/opt/app-root/src)/((\./)+)?('"${_CRED_DOT}"'|\$[A-Za-z_{]|[@?+!*]\()'
CRED_READ_PATTERN+='|\$[A-Za-z_{][^[:space:];&|]*/'"${_CRED_TAIL}"
CRED_READ_PATTERN+='|\b((cd|pushd)([[:space:]]+-[LP]+)*([[:space:]]+'"${_HOME_GROUP}"'(/[^[:space:];&|)]*)?)?[[:space:]]*[);&|]+|env([[:space:]]+((-[A-Za-z]*[uCSa]|--[a-z-]+)[[:space:]]+[^[:space:];&|]+|-[^[:space:];&|]+|[A-Za-z_][A-Za-z0-9_]*=[^[:space:];&|]*))*[[:space:]]+(-[A-Za-z]*C|--c[a-z-]*)(=|[[:space:]]*)'"${_HOME_GROUP}"'(/[^[:space:];&|)]*)?[[:space:]]+).*((\.(claude|gemini)(\b|/)|\{([^[:space:];&|]*[,{])?\.)|(^|[[:space:]/=<>"'\'',])(\.[^/[:space:];&|]*([*?\[{'"${_BT}"']|\$)|\$[A-Za-z_{!]|[@?+!*]\())'
CRED_READ_PATTERN+='|(\b(cd|pushd)([[:space:]]+-[LP]+)*[[:space:]]+'"${_HOME_GROUP}"'[^[:space:];&|]*/\.config(/[^[:space:];&|)]*)?[[:space:]]*[);&|]+|\benv([[:space:]]+((-[A-Za-z]*[uCSa]|--[a-z-]+)[[:space:]]+[^[:space:];&|]+|-[^[:space:];&|]+|[A-Za-z_][A-Za-z0-9_]*=[^[:space:];&|]*))*[[:space:]]+(-[A-Za-z]*C|--c[a-z-]*)(=|[[:space:]]*)'"${_HOME_GROUP}"'[^[:space:];&|]*/\.config(/[^[:space:];&|)]*)?[[:space:]]+).*((^|[[:space:]/=<>"'\'',])(gh|glab-cli|gcloud|git|curl)(\b|/)|(^|[[:space:]/=<>"'\''])[^/[:space:];&|]*([*?\[{'"${_BT}"']|\$))'
CRED_READ_PATTERN+='|\b(cd|pushd)([[:space:]]+-[LP]+)*[[:space:]]+[^[:space:];&|)]+[[:space:]]*[);&|]+.*(\.\./)+\.(claude|gemini|ssh|aws|config|kube|docker|git-credentials|gitconfig|netrc|curlrc|wgetrc)(\b|/)'
CRED_READ_PATTERN+='|\bCDPATH=[^[:space:];&|]*[[:space:]]+.*(\.(claude|gemini|ssh|aws|config|kube|docker|git-credentials|gitconfig|netrc|curlrc|wgetrc)(\b|/)|\$[A-Za-z_{]|[*?\[])'
CRED_READ_PATTERN+='|(^|[[:space:]/=<>"'\''~@{},:]|\$HOME/|\$\{HOME([^}]*)?\}/|:[-=+?])('"${_CRED_OPT_EMPTY}"'(\.(ssh|git-credentials|gitconfig|aws|netrc|curlrc|wgetrc|claude\.json|credentials\.json|docker|kube)(\b|/)|\.config\}?/((gh|glab-cli|gcloud|git|curl)(\b|/)|[^/[:space:];&|]*[*?\[{'"${_BT}"'$][^/[:space:];&|]*))|(mcp_config\.json|oauth_creds\.json|antigravity-oauth-token)\b)'
CRED_READ_PATTERN+='|(\$\{[^{}[:space:];&|]*\}[^/[:space:];&|]*|\$[A-Za-z0-9_@*#?!-]+)\.(claude|gemini)(\b|/)'
CRED_READ_PATTERN+='|(^|[[:space:]=<>"'\''@{},:(])[^[:space:];&|]*[*?\[][^[:space:];&|]*/(\.\./)+([^/[:space:];&|]+/)*\.(claude|gemini)(\b|/)'
CRED_READ_PATTERN+='|(^|[[:space:];&|=<>])([^[:space:];&|=<>]*/)?(\.\./)+\.([{`]|\$[A-Za-z_{(]|[^/[:space:];&|]*([*?\[]|\{[^[:space:];&|]*\}))'
CRED_READ_PATTERN+='|\b(dotglob|GLOBIGNORE)\b.*[*?\[]|\bextglob\b.*[@?+!*]\('
CRED_READ_PATTERN+='|/tmp/(gh[-_a-zA-Z0-9*?]*|git-creds(\b|[-/])|k8s-mcp(\b|[-/])|vertex-sa|[^[:space:]]*token|[^[:space:]]*credential)|/secrets/|(/var)?/run/secrets'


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
_HTTP_ANCHOR="(${STATEMENT_ANCHOR}[[:space:]]*([A-Za-z_][A-Za-z0-9_]*=${_V}[[:space:]]+)*${WRAPPERS}|${_INLINE_WRAP})"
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
