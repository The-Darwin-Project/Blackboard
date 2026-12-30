#!/bin/bash
# gemini-sidecar/hooks/common-patterns.sh
# @ai-rules:
# 1. [Pattern]: Shared fail-closed Bash ERE grammar, helpers, and lazy pattern builders
#    sourced by validate-mutations.sh and validate-reviewer-bash.sh.
# 2. [Contract]: Caller must define HOOK_DIR and deny_budget before sourcing, unset
#    _DARWIN_COMMON_PATTERNS_LOADED prior to sourcing, and fail closed if sourcing fails
#    or _DARWIN_COMMON_PATTERNS_LOADED != "1". Do NOT redefine HOOK_DIR or deny_budget here.
# 3. [Contract]: Grammar atoms are top-level globals (GIT_GAP, _DQ, _SQ, etc. are referenced
#    outside build_block_pattern). Lazy builders assign _HOME_GROUP, BLOCK_PATTERN, and
#    CRED_READ_PATTERN and return non-zero on error.
# 4. [Constraint]: Must stay safe under `set -uo pipefail` (guard optional params/env).

grep_ere() {
    local txt="${1:-}"
    shift || true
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

redact_cmd() {
    local t out
    t=$(tmo 1 2>/dev/null) || { printf '<command redacted>'; return 0; }
    out=$(printf '%s' "${1:-}" | timeout -k 1 "$t" node "$HOOK_DIR/merge-guard.js" --redact 2>/dev/null) && printf '%s' "$out" || printf '<command redacted>'
}

# Strip /dev/null redirects (post-normalize stripping keeps quotes/tokens intact during --normalize)
strip_devnull() {
    local st
    st=$(tmo 1 2>/dev/null) || return 2
    printf '%s' "${1:-}" | timeout -k 1 "$st" sed -E 's#(^|[[:space:];&|(){`])[0-9]+>>?[[:space:]]*/dev/null#\1#g; s#>>?[[:space:]]*/dev/null##g'
}

# Shared shell ERE grammar atoms (top-level globals)
_DQ='"'
_SQ="'"
_V="(\\\\${_DQ}([^${_DQ}\\\\]|\\\\.)*\\\\${_DQ}|${_SQ}\\\\${_SQ}${_SQ}[^${_SQ}]*${_SQ}\\\\${_SQ}${_SQ}|\\\\${_SQ}[^${_SQ}]*\\\\${_SQ}|${_DQ}([^${_DQ}\\\\]|\\\\.)*${_DQ}|${_SQ}([^${_SQ}]|${_SQ}\\\\${_SQ}${_SQ})*${_SQ}|([^[:space:];&|${_DQ}${_SQ}\\\\]|\\\\.)+)"
GIT_GAP="((-[^[:space:];&|]+)([[:space:]]+${_V})?[[:space:]]+)*"
_P='([^[:space:]]*/)?'
_WFLAGS="([[:space:]]+-[^[:space:];&|]*([[:space:]]+${_V})?)*"
_ENV_WRAP="${_P}env([[:space:]]+(-[^[:space:];&|]*([[:space:]]+${_V})?|[A-Za-z_][A-Za-z0-9_]*=${_V}))*"
_FLOCK_WRAP="${_P}flock${_WFLAGS}([[:space:]]+${_V}${_WFLAGS}([[:space:]]+(-[A-Za-z]*c|--command))?)?"
_TIMEOUT_WRAP="${_P}timeout([[:space:]]+((-[A-Za-z]*[sk]|--(s|k)[a-z-]*)[[:space:]]+${_V}|-[^[:space:];&|]+|[0-9]+(\.[0-9]+)?[a-z]?))*"
_FIND_WRAP="${_P}find([[:space:]]+${_V})*[[:space:]]+-(exec|execdir|ok|okdir)"
_EVAL_WRAP="${_P}eval([[:space:]]+--?)?([[:space:]]+${_V})*[[:space:]${_DQ}${_SQ}]+([A-Za-z_][A-Za-z0-9_]*=${_V}[[:space:]${_DQ}${_SQ}]+)*"
WRAPPERS="(((${_P}(sudo|command|exec|nohup|nice|time|xargs|setsid|stdbuf|ionice|doas|coproc|nsenter|unshare|watch|busybox|script|parallel)${_WFLAGS}|${_P}(taskset|chrt|chroot|runuser|su)${_WFLAGS}([[:space:]]+${_V}${_WFLAGS})?|${_ENV_WRAP}|${_FLOCK_WRAP}|${_TIMEOUT_WRAP}|${_FIND_WRAP})[[:space:]]+|${_EVAL_WRAP})*)"
STATEMENT_ANCHOR='(^|[;&|(){`]|(\b(then|do|else|elif|if|while|until|coproc)\b))([[:space:]]*!)?'"([[:space:]]*[0-9]*(<>|&>>?|>>?\\|?|<<?<?|<&|>&)[[:space:]]*${_V}[[:space:]]+)*"
_INLINE_STEP="(${_P}((r?ba|z|da|(r|m|pd)?k|a|t?c)?sh|fish)\\b[^;&|]*-[A-Za-z]*c[A-Za-z]*|${_P}sudo\\b([[:space:]]+${_V})*[[:space:]]+(-[A-Za-z]*[si][A-Za-z]*|--shell|--login)([^;&|]*[;&|])*|${_P}(su|runuser)\\b[^;&|]*(-[A-Za-z]*c[A-Za-z]*|--(c|se|sh)[a-z-]*)|${_P}script\\b[^;&|]*(-[A-Za-z]*c[A-Za-z]*|--c[a-z-]*)|${_P}eval\\b([[:space:]]+--?)?([^;&|]*[;&|]|([[:space:]]+${_V})*)|${_P}env\\b([[:space:]]+${_V})*[[:space:]]+(-[A-Za-z]*S|--s[a-z-]*)|${_P}flock\\b([[:space:]]+${_V})*[[:space:]]+(-[A-Za-z]*c|--command)([[:space:]]+${_V})?|${_P}find\\b([[:space:]]+${_V})*[[:space:]]+-(exec|execdir|ok|okdir)|${_P}watch\\b${_WFLAGS}([[:space:]]+${_V}|[^;&|]*[;&|])*)([[:space:]]+(--?|[-+][oO][[:space:]]+${_V}|[-+][A-Za-z0-9_-]+))*[[:space:]]*=?[[:space:]${_DQ}${_SQ}]*([A-Za-z_][A-Za-z0-9_]*=${_V}[[:space:]${_DQ}${_SQ}]+)*${WRAPPERS}"
_INLINE_WRAP="${STATEMENT_ANCHOR}[[:space:]]*([A-Za-z_][A-Za-z0-9_]*=${_V}[[:space:]]+)*${WRAPPERS}${_INLINE_STEP}(${_INLINE_STEP})?"
GIT_BIN='([^[:space:]]*/)?git'
_GIT_MUT_SUB='(commit|commit-tree|push|merge|send-pack|config|credential(-[a-z0-9_-]+)?)($|[^-[:alnum:]_])'
_GIT_DYN_TAIL="${GIT_BIN}([[:space:]]+(-[Cc]|--git-dir|--work-tree|--namespace|--config-env)[[:space:]]+${_V}|[[:space:]]+--?[A-Za-z0-9_-]+(=${_V})?)*[[:space:]]+(\\\$[A-Za-z_{]|\\\$\\(|\`)"
_HTTP_ANCHOR="(${STATEMENT_ANCHOR}[[:space:]]*([A-Za-z_][A-Za-z0-9_]*=${_V}[[:space:]]+)*${WRAPPERS}|${_INLINE_WRAP})"

# Credential-read grammar atoms (top-level globals)
_BT='`'
_NB='([^{}[:space:];&|]|\{[^{}[:space:];&|]*\})*'
_CRED_OPT_EMPTY="((\{${_NB},${_NB}\}|\\\$\\{[^{}[:space:];&|]*\\}|\\\$[A-Za-z0-9_@*#?!-]+)?)"
_CRED_DOT="(${_CRED_OPT_EMPTY}\.(claude|gemini)(\b|/)|\.[^/[:space:];&|]*([*?\[{${_BT}]|\\\$)|\\\$\\{[^{}[:space:];&|]*[:-=+?][^{}[:space:];&|]*\\.|\\\$\\(|${_BT})"
_CRED_BRACE_DOT="\{([^[:space:];&|]*[,{])?\."
_CRED_BRACE_SEG="([^/[:space:];&|]*\{[^[:space:];&|]*\}[^/[:space:];&|]*/)"
_CRED_TRAV="((\./)+|(([^/[:space:];&|\$${_BT}]|\\\$\\([^)]*\\)|${_BT}[^${_BT}]*${_BT}|\\\$|${_BT})+/)*(\.\./)+([^/[:space:];&|]+/)*)"
_CRED_TAIL="((${_CRED_TRAV})?${_CRED_DOT}|${_CRED_BRACE_DOT}|${_CRED_BRACE_SEG}+(${_CRED_TRAV})?(${_CRED_DOT}|${_CRED_BRACE_DOT}))"
_CRED_HOME_TAIL="(${_CRED_TAIL}|(${_CRED_TRAV})?(\\\$[A-Za-z_{]|[@?+!*]\\())"

# build_home_group <home_esc> <pwd_esc>: assigns global _HOME_GROUP
build_home_group() {
    local _home_esc="${1:-}" _pwd_esc="${2:-}"
    _HOME_GROUP="(~([+-]?[A-Za-z0-9._-]+|[+-])?|\\\$HOME|\\\$\\{HOME([^}]*)?\\}|/?home/[^/[:space:];&|]+|/?tekton/home|/?root|/?opt/app-root/src${_home_esc:+|/?${_home_esc#/}}${_pwd_esc:+|/?${_pwd_esc#/}})"
    [[ -n "$_HOME_GROUP" ]]
}

# build_block_pattern <git_lit_ok> <home_group>: assigns global BLOCK_PATTERN
build_block_pattern() {
    local _git_lit_ok="${1:-0}" _home_group="${2:-}"
    [[ -n "$_home_group" ]] || return 1

    BLOCK_PATTERN=''
    BLOCK_PATTERN+="\\bcd[[:space:]]+([^[:space:];&|]*/)?(\\.git|\"[^\"]*\\.git\")([[:space:]]*[;&]|$).*((>>?|>[[:space:]]*[|])|\\btee([[:space:]]+-[a-zA-Z]+)*)[[:space:]]*([^[:space:]]*/)?config"
    # End-of-flow Git mutations (commit, push, merge, send-pack, config, credential). Local git operations are allowed.
    BLOCK_PATTERN+="|${STATEMENT_ANCHOR}[[:space:]]*([A-Za-z_][A-Za-z0-9_]*=${_V}[[:space:]]+)*${WRAPPERS}${GIT_BIN}[[:space:]]+${GIT_GAP}${_GIT_MUT_SUB}"
    BLOCK_PATTERN+="|${_INLINE_WRAP}${GIT_BIN}[[:space:]]+${GIT_GAP}${_GIT_MUT_SUB}"
    BLOCK_PATTERN+="|${STATEMENT_ANCHOR}[[:space:]]*([A-Za-z_][A-Za-z0-9_]*=${_V}[[:space:]]+)*${WRAPPERS}${_GIT_DYN_TAIL}"
    BLOCK_PATTERN+="|${_INLINE_WRAP}${_GIT_DYN_TAIL}"
    BLOCK_PATTERN+="|${STATEMENT_ANCHOR}[[:space:]]*([A-Za-z_][A-Za-z0-9_]*=${_V}[[:space:]]+)*${WRAPPERS}${_P}env\\b([[:space:]]+${_V})*[[:space:]]+(-[A-Za-z]*S|--s[a-z-]*)(=|[[:space:]]*)((${_DQ}([^${_DQ}\\\\]|\\\\.)*(\\\\_|\\\\c)([^${_DQ}\\\\]|\\\\.)*${_DQ})|(${_SQ}[^${_SQ}]*(\\\\_|\\\\c)[^${_SQ}]*${_SQ})|[^[:space:];&|]*(\\\\_|\\\\c))"
    # Direct credential helper execution and CLI auth dumps
    BLOCK_PATTERN+="|\\b(git-credential-[a-zA-Z0-9_-]+)\\b|([^[:space:]]*/)?git-credential-darwin\\b"
    BLOCK_PATTERN+="|(^|[^[:alnum:]_])(\\.?gh(-real)?|glab)([[:space:]]+-[^[:space:]]+([[:space:]]+[^[:space:]]+)?)*[[:space:]]+auth\\b"
    # Git alias and config injection bypasses
    BLOCK_PATTERN+='|\bgit\s+.*(-c\s*(alias\b|credential\b|include\b|includeIf\b|core\.|init\.|uploadpack\b|receivepack\b|remote\.|push\.|branch\.[^[:space:]]*\.merge|diff\.|difftool\.|merge\.|mergetool\.|gpg\.|fsmonitor\.|filter\.|pager\.|sequence\.|protocol\.|url\.)|--config-env\b|--exec-path([=\s]|$)|--(upload|receive)-pack([=\s]|$)|--exec([=\s]|$)|\bclone\b[^;&|\`]*[[:space:]](-[A-Za-z0-9]*[cu]|--config([=\s]|$)|--template([=\s]|$))|\bsend-pack\b)'
    [ "$_git_lit_ok" != "1" ] && BLOCK_PATTERN+='|(^|[^[:alnum:]_]|-v)(GIT_CONFIG_|(GIT_TEMPLATE_DIR|GIT_SSH(_COMMAND)?|GIT_EXEC_PATH|GIT_EXTERNAL_DIFF|GIT_PAGER|GIT_SEQUENCE_EDITOR|GIT_EDITOR|GIT_ASKPASS|SSH_ASKPASS)($|[^[:alnum:]_]))'
    # Config and hook file redirection/writes or copy/moves
    BLOCK_PATTERN+='|((>>?|>[[:space:]]*[|])|\btee([[:space:]]+-[a-zA-Z]+)*)[[:space:]]*[^[:space:]]*(\.git/config|\.gitconfig|\.git/hooks|\.(bashrc|profile|bash_profile|zshrc)(\b|$)|\.curlrc|\.wgetrc|\.config/curl\b|('"${_home_group}"'/\.(claude|gemini)(\b|/)))|\b(cp|mv|install|ln)\b.*(\.git/config|\.gitconfig|\.git/hooks|\.(bashrc|profile|bash_profile|zshrc)(\b|$)|\.curlrc|\.wgetrc|\.config/curl\b|('"${_home_group}"'/\.(claude|gemini)(\b|/)))'
    # K8s/OCP/Helm/ArgoCD/Tekton/Kargo mutations (defense in depth alongside merge-guard.js)
    BLOCK_PATTERN+="|\\b(kubectl|oc)\\s+${GIT_GAP}(apply|delete|patch|edit|scale|create|run|exec|replace|rollout)\\b"
    BLOCK_PATTERN+="|\\b(xargs|parallel)\\b([^;&|\`]*[[:space:]])?([^[:space:]]*/)?(kubectl|oc|helm|argocd|kargo|tkn)\\b"
    BLOCK_PATTERN+="|\\bhelm\\s+${GIT_GAP}(install|upgrade|delete|rollback|uninstall)\\b"
    BLOCK_PATTERN+="|\\bargocd\\s+${GIT_GAP}app\\s+${GIT_GAP}(sync|delete|set)\\b"
    BLOCK_PATTERN+="|\\btkn\\s+${GIT_GAP}(pipeline\\s+start|taskrun\\s+create|pipelinerun\\s+cancel)\\b"
    BLOCK_PATTERN+="|\\bkargo\\s+${GIT_GAP}(promote|verify)\\b"
    # PR / MR merge via CLI
    BLOCK_PATTERN+='|(^|[^[:alnum:]_])(\.?gh(-real)?|glab)([[:space:]]+-[^[:space:]]+([[:space:]]+[^[:space:]]+)?)*[[:space:]]+(pr|mr)([[:space:]]+-[^[:space:]]+([[:space:]]+[^[:space:]]+)?)*[[:space:]]+(merge|accept)\b'
    # Package publish and versioning
    BLOCK_PATTERN+='|\bnpm\s+(publish|version)\b'
    # Symlinking sensitive directories
    BLOCK_PATTERN+='|\bln\s+.*(/tmp/git-creds|/secrets|/var/run/secrets|/\.ssh|/\.kube|/\.aws|/\.git-credentials)'
    # Raw reverse-shell pseudo-devices
    BLOCK_PATTERN+='|/dev/(tcp|udp)/'
    [[ -n "$BLOCK_PATTERN" ]]
}

# build_cred_read_pattern <home_group>: assigns global CRED_READ_PATTERN
build_cred_read_pattern() {
    local _home_group="${1:-}"
    [[ -n "$_home_group" ]] || return 1

    CRED_READ_PATTERN='(^|[[:space:]=<>"'\''@{},:(])((((\.\.?/+)*\.\.)?)'"${_home_group}"'/('"${_CRED_HOME_TAIL}"'|\{[^[:space:];&|]*\.(claude|gemini))|'"${_home_group}"'[^/[:space:];&|]*\{[^}[:space:];&|]*(/\.\.|(\.(claude|gemini)(\b|/)|\.[^/[:space:];&|]*[*?\[{]))|'"${_home_group}"'[^/[:space:];&|]*\{'"${_NB}"'/[^}[:space:];&|]*\}/?'"${_CRED_HOME_TAIL}"'|'"${_home_group}"'[^/[:space:];&|]*\{'"${_NB}"'\}/'"${_CRED_HOME_TAIL}"'|\{[^[:space:];&|]*'"${_home_group}"'[^[:space:];&|]*\}/?'"${_CRED_HOME_TAIL}"'|/proc/[^[:space:];&|]*([*?$[{]|/(root|cwd|fd|environ|mem)(\b|/)|/task/))'
    CRED_READ_PATTERN+='|(/home/[^/[:space:];&|]+|/tekton/home|/opt/app-root/src)/((\./)+)?('"${_CRED_DOT}"'|\$[A-Za-z_{]|[@?+!*]\()'
    CRED_READ_PATTERN+='|\$[A-Za-z_{][^[:space:];&|]*/'"${_CRED_TAIL}"
    CRED_READ_PATTERN+='|\b((cd|pushd)([[:space:]]+-[LP]+)*([[:space:]]+'"${_home_group}"'(/[^[:space:];&|)]*)?)?[[:space:]]*[);&|]+|env([[:space:]]+((-[A-Za-z]*[uCSa]|--[a-z-]+)[[:space:]]+[^[:space:];&|]+|-[^[:space:];&|]+|[A-Za-z_][A-Za-z0-9_]*=[^[:space:];&|]*))*[[:space:]]+(-[A-Za-z]*C|--c[a-z-]*)(=|[[:space:]]*)'"${_home_group}"'(/[^[:space:];&|)]*)?[[:space:]]+).*((\.(claude|gemini)(\b|/)|\{([^[:space:];&|]*[,{])?\.)|(^|[[:space:]/=<>"'\'',])(\.[^/[:space:];&|]*([*?\[{'"${_BT}"']|\$)|\$[A-Za-z_{!]|[@?+!*]\())'
    CRED_READ_PATTERN+='|(\b(cd|pushd)([[:space:]]+-[LP]+)*[[:space:]]+'"${_home_group}"'[^[:space:];&|]*/\.config(/[^[:space:];&|)]*)?[[:space:]]*[);&|]+|\benv([[:space:]]+((-[A-Za-z]*[uCSa]|--[a-z-]+)[[:space:]]+[^[:space:];&|]+|-[^[:space:];&|]+|[A-Za-z_][A-Za-z0-9_]*=[^[:space:];&|]*))*[[:space:]]+(-[A-Za-z]*C|--c[a-z-]*)(=|[[:space:]]*)'"${_home_group}"'[^[:space:];&|]*/\.config(/[^[:space:];&|)]*)?[[:space:]]+).*((^|[[:space:]/=<>"'\'',])(gh|glab-cli|gcloud|git|curl)(\b|/)|(^|[[:space:]/=<>"'\''])[^/[:space:];&|]*([*?\[{'"${_BT}"']|\$))'
    CRED_READ_PATTERN+='|\b(cd|pushd)([[:space:]]+-[LP]+)*[[:space:]]+[^[:space:];&|)]+[[:space:]]*[);&|]+.*(\.\./)+\.(claude|gemini|ssh|aws|config|kube|docker|git-credentials|gitconfig|netrc|curlrc|wgetrc)(\b|/)'
    CRED_READ_PATTERN+='|\bCDPATH=[^[:space:];&|]*[[:space:]]+.*(\.(claude|gemini|ssh|aws|config|kube|docker|git-credentials|gitconfig|netrc|curlrc|wgetrc)(\b|/)|\$[A-Za-z_{]|[*?\[])'
    CRED_READ_PATTERN+='|(^|[[:space:]/=<>"'\''~@{},:]|\$HOME/|\$\{HOME([^}]*)?\}/|:[-=+?])('"${_CRED_OPT_EMPTY}"'(\.(ssh|git-credentials|gitconfig|aws|netrc|curlrc|wgetrc|claude\.json|credentials\.json|docker|kube)(\b|/)|\.config\}?/((gh|glab-cli|gcloud|git|curl)(\b|/)|[^/[:space:];&|]*[*?\[{'"${_BT}"'$][^/[:space:];&|]*))|(mcp_config\.json|oauth_creds\.json|antigravity-oauth-token)\b)'
    CRED_READ_PATTERN+='|(\$\{[^{}[:space:];&|]*\}[^/[:space:];&|]*|\$[A-Za-z0-9_@*#?!-]+)\.(claude|gemini)(\b|/)'
    CRED_READ_PATTERN+='|(^|[[:space:]=<>"'\''@{},:(])[^[:space:];&|]*[*?\[][^[:space:];&|]*/(\.\./)+([^/[:space:];&|]+/)*\.(claude|gemini)(\b|/)'
    CRED_READ_PATTERN+='|(^|[[:space:];&|=<>])([^[:space:];&|=<>]*/)?(\.\./)+\.([{`]|\$[A-Za-z_{(]|[^/[:space:];&|]*([*?\[]|\{[^[:space:];&|]*\}))'
    CRED_READ_PATTERN+='|\b(dotglob|GLOBIGNORE)\b.*[*?\[]|\bextglob\b.*[@?+!*]\('
    CRED_READ_PATTERN+='|/tmp/(gh[-_a-zA-Z0-9*?]*|git-creds(\b|[-/])|k8s-mcp(\b|[-/])|vertex-sa|[^[:space:]]*token|[^[:space:]]*credential)|/secrets/|(/var)?/run/secrets'
    [[ -n "$CRED_READ_PATTERN" ]]
}

_DARWIN_COMMON_PATTERNS_LOADED=1
