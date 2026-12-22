#!/bin/bash
# gemini-sidecar/hooks/validate-mutations.sh
# @ai-rules:
# 1. [Pattern]: Antigravity CLI PreToolUse hook — blocks shell mutations and native file mutations
#    for read-only roles, PLUS (regardless of role) enforces the out-of-band merge-approval guard.
# 2. [Contract]: Defense-in-depth flange. Primary enforcement is behavioral (agent rules).
#    Uses merge-guard.js --normalize + tokenizing classifier — fail-closed on untrusted/obfuscated shell forms.
# 3. [Constraint]: Fail-CLOSED on malformed or unrecognized tool payloads (decision: "deny"),
#    and on shell tools whose command cannot be extracted (empty COMMAND).
#    Exit 0 with JSON always. Merge-approval guard fails closed when approval cannot be verified.
# 4. [Constraint]: Single-responsibility — validation ONLY.
# 5. [Gotcha]: Role from /hook-status (ephemeral) || $AGENT_ROLE (local). Ephemeral pods
#    have AGENT_ROLE="" — real role arrives via WS, exposed by /hook-status endpoint.
# 6. [Security]: The approval guards are the server-side backstop for the Developer merge guard (breaking prompt
#    injection circularity, C2). They apply to EVERY role. Detection lives in hooks/merge-guard.js (tokenizing shell
#    analyzer + verb-based MCP classifier); this script only enforces its verdict. Do not re-add regex detection here.
#    The classifier's guard field is a 0/1/2 code (anything else => deny):
#      0 = not guarded;  1 = git_merge (merge / default-branch write): approved === true AND approved_mr_sha == local HEAD,
#      any role;  2 = operational (kubectl/oc/helm/argocd/kargo/tkn mutations, cluster/ArgoCD MCP writes): role must
#      normalise to `sysadmin` AND approved === true (no commit to bind, so no SHA check). A command that is both
#      (find -exec ...; git merge) is classified 1: the SHA-bound rule always wins.
#    Read-only roles may call only allowlisted non-shell tools (readok=1 or HOOK_EXTRA_ALLOWED_TOOLS).
# 7. [Contract]: PreToolUse decision enum contract: strictly `decision: "deny"` to halt tool execution.

# Read-only roles
# Keep in sync with READ_ONLY_ROLES in ../roles.js (heuristics for other names live there).
READONLY_ROLES="explorer security_analyst architect code_reviewer reviewer"

# Shell tools supported by agents
SHELL_TOOLS="Bash shell run_in_terminal execute_command run_shell_command run_command execute"

# Native file mutation tools: allowed for local workspace files; gated if targeting sensitive configuration or credentials.
# Keep in sync with NATIVE_MUTATION in merge-guard.js.
MUTATION_TOOLS="write_to_file replace_file_content multi_replace_file_content edit_file Write Edit MultiEdit NotebookEdit"

# Time budget. The agy hook timeout is 10s (cli-setup.js writeAgyHooks) and a hook that gets killed is
# treated as a non-blocking error, i.e. FAIL-OPEN. So every external call below is capped by what is left
# of HOOK_BUDGET_SEC (integer seconds, default 8 => 2s margin) and the script DENIES itself on exhaustion.
# Worst-case ladder: classify <=2s, then EITHER guard=1 (approval fetch <=3s, git rev-parse <=1s, verdict <=1s) OR guard=2
# (role lookup <=4s first, then approval fetch <=3s, verdict <=1s -- checked BEFORE the NORM_CMD/ATDD work so a sysadmin's
# operational call never starves on unrelated normalisation), ATDD tamper lock: target-path extraction <=2s,
# /proxy/tamper strike report <=1s (skipped, never blocking, when the budget is gone). Every step is capped by tmo(), so the
# real bound is HOOK_BUDGET_SEC (8s) whatever the ladder sums to; exhaustion => deny_budget (fail closed).
HOOK_T0=$SECONDS
HOOK_BUDGET="${HOOK_BUDGET_SEC:-8}"
if ! [[ "$HOOK_BUDGET" =~ ^[0-9]{1,4}$ ]] || [ "$((10#$HOOK_BUDGET))" -gt 3600 ]; then
    echo '{"decision": "deny", "reason": "Invalid HOOK_BUDGET_SEC — failing closed"}'
    exit 0
fi
HOOK_BUDGET=$((10#$HOOK_BUDGET))
# tmo <cap>: prints min(cap, seconds left); returns 1 when the budget is exhausted.
tmo() {
    local cap="$1" left=$((10#$HOOK_BUDGET - (SECONDS - HOOK_T0)))
    [ "$left" -lt 1 ] && return 1
    [ "$left" -lt "$cap" ] && cap="$left"
    echo "$cap"
}
grep_ere() { local txt="$1"; shift; if declare -F tmo >/dev/null 2>&1; then local _gt; _gt=$(tmo 2 2>/dev/null) || deny_budget; printf '%s\n' "$txt" | timeout -k 1 "$_gt" /usr/bin/grep -q "$@" 2>/dev/null; else printf '%s\n' "$txt" | /usr/bin/grep -q "$@" 2>/dev/null; fi; local ps=("${PIPESTATUS[@]}"); [ "${ps[1]:-2}" -eq 1 ] && return 1; return 0; }

deny_budget() {
    echo '{"decision": "deny", "reason": "Hook time budget exhausted before the call could be validated: failing closed"}'
    exit 0
}

# json_escape <text>: JSON-string-escapes text (backslash, quote, control chars) in pure bash -- no node on the deny path.
json_escape() {
    local v="${1:0:1024}"
    v="${v//\\/\\\\}"; v="${v//\"/\\\"}"
    v="${v//$'\n'/\\n}"; v="${v//$'\r'/\\r}"; v="${v//$'\t'/\\t}"
    v=$(printf '%s' "$v" | tr -d '\000-\010\013\014\016-\037')
    printf '%s' "$v"
}

HOOK_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

redact_cmd() {
    local t out
    t=$(tmo 1 2>/dev/null) || { printf '<command redacted>'; return 0; }
    out=$(printf '%s' "$1" | timeout -k 1 "$t" node "$HOOK_DIR/merge-guard.js" --redact 2>/dev/null) && printf '%s' "$out" || printf '<command redacted>'
}

# Parse + classify via merge-guard.js --hook reading raw stdin Buffer (catches raw 0x00 bytes without bash stripping).
# Output (\0-delimited): OK|||<tool>|||<guard 0|1|2>|||<readok 0|1>|||<command> [\0<rawTargets>\0<resolvedTargets>] (or __MALFORMED__).
_H="${HOME:-}"
_HOME_ESC=$(printf '%s' "${_H%/}" | sed 's/[.[\*^$()+?{|]/\\&/g')
_P_DIR="$(pwd 2>/dev/null || printf '%s' "${PWD:-}")"
_PWD_ESC=$(printf '%s' "${_P_DIR%/}" | sed 's/[.[\*^$()+?{|]/\\&/g')
_HOME_GROUP="(~([+-]?[A-Za-z0-9._-]+|[+-])?|\\\$HOME|\\\$\\{HOME([^}]*)?\\}|/?home/[^/[:space:];&|]+|/?tekton/home|/?root|/?opt/app-root/src${_HOME_ESC:+|/?${_HOME_ESC#/}}${_PWD_ESC:+|/?${_PWD_ESC#/}})"
t=$(tmo 2) || deny_budget
exec 3< <(timeout -k 1 "$t" node "$HOOK_DIR/merge-guard.js" --hook 2>/dev/null)
_MG_PID=$!
PARSED=""
TARGET_PATHS=""
TARGET_PATH=""
IFS= read -r -d '' PARSED <&3 || true
IFS= read -r -d '' TARGET_PATHS <&3 || true
IFS= read -r -d '' TARGET_PATH <&3 || true
exec 3<&-
wait "$_MG_PID" 2>/dev/null
NODE_RC=$?

if [ "$NODE_RC" -ne 0 ]; then
    echo '{"decision": "deny", "reason": "Hook runtime/OS failure (rc='"$NODE_RC"') — failing closed"}'
    exit 0
elif [ "$PARSED" = "__MALFORMED__" ] || [ -z "$PARSED" ] || [ "${PARSED%%|||*}" != "OK" ]; then
    echo '{"decision": "deny", "reason": "Malformed or unrecognized tool payload"}'
    exit 0
fi
PARSED="${PARSED#OK|||}"

TOOL_NAME="${PARSED%%|||*}"
_REST="${PARSED#*|||}"
NEEDS_GUARD="${_REST%%|||*}"
_REST="${_REST#*|||}"
READ_OK="${_REST%%|||*}"
COMMAND="${_REST#*|||}"

if ! [[ "$NEEDS_GUARD" =~ ^[012]$ ]]; then
    echo '{"decision":"deny","reason":"Security guard error: unparseable guard category from classifier."}'
    exit 0
fi

# Exact (case-insensitive) membership test; avoids treating TOOL_NAME as a grep pattern.
in_list() {
    local needle="${1,,}" item
    for item in ${2//,/ }; do
        [ "${item,,}" = "$needle" ] && return 0
    done
    return 1
}

IS_SHELL=0; in_list "$TOOL_NAME" "$SHELL_TOOLS" && IS_SHELL=1
IS_MUTATION=0; in_list "$TOOL_NAME" "$MUTATION_TOOLS" && IS_MUTATION=1

# Fail closed: a shell tool with no extractable command cannot be validated (unknown arg key,
# empty payload) and must not be allowed through.
if [ "$IS_SHELL" = 1 ] && [ -z "$COMMAND" ]; then
    echo '{"decision": "deny", "reason": "Shell tool call with empty or unextractable command: failing closed"}'
    exit 0
fi

# Fast exit: non-shell, non-mutation tools that the classifier marked read-only/comms (readok=1) and
# that cannot merge/write a default branch (guard=0) are allowed without a role lookup. This prevents
# hook timeouts and sidecar degradation from impacting read-only tools. HOOK_EXTRA_ALLOWED_TOOLS
# (space-separated, operator-set env) can add exact tool names to the read-only allowlist.
if [ "$IS_SHELL" = 0 ] && [ "$IS_MUTATION" = 0 ] && [ "$NEEDS_GUARD" = 0 ]; then
    if [ "$READ_OK" = 1 ] || in_list "$TOOL_NAME" "${HOOK_EXTRA_ALLOWED_TOOLS:-}"; then
        echo '{"decision":"allow"}'
        exit 0
    fi
fi

# Used by the read-only git denylist below: global options may sit between `git` and the subcommand
# (git -C . commit). Any dash-token with an optional value token is skipped.
_DQ='"'; _SQ="'"
_V="(\\\\${_DQ}([^${_DQ}\\\\]|\\\\.)*\\\\${_DQ}|${_SQ}\\\\${_SQ}${_SQ}[^${_SQ}]*${_SQ}\\\\${_SQ}${_SQ}|\\\\${_SQ}[^${_SQ}]*\\\\${_SQ}|${_DQ}([^${_DQ}\\\\]|\\\\.)*${_DQ}|${_SQ}([^${_SQ}]|${_SQ}\\\\${_SQ}${_SQ})*${_SQ}|([^[:space:];&|${_DQ}${_SQ}\\\\]|\\\\.)+)"
GIT_GAP="((-[^[:space:];&|]+)([[:space:]]+${_V})?[[:space:]]+)*"

# --- Merge-approval guard (applies to ALL roles, runs before the READONLY_ROLES gate) ---
# NEEDS_GUARD comes from merge-guard.js (shell: tokenized git/gh/glab/curl/wget analysis; MCP: verb-based).

if [ "$NEEDS_GUARD" = 1 ]; then
    t=$(tmo 3) || deny_budget
    APPROVAL_JSON=$(curl -sf --connect-timeout 1 --max-time "$t" "http://localhost:${SIDECAR_PORT:-9090}/proxy/approval" 2>/dev/null)
    t=$(tmo 1) || deny_budget
    LOCAL_SHA=$(timeout -k 1 "$t" git rev-parse HEAD 2>/dev/null)
    t=$(tmo 1) || deny_budget
    GUARD_DECISION=$(timeout -k 1 "$t" node "$HOOK_DIR/merge-guard.js" --verdict -- "$APPROVAL_JSON" "$LOCAL_SHA" "git_merge" 2>/dev/null)
    GUARD_RESULT="${GUARD_DECISION%%|||*}"
    GUARD_REASON="${GUARD_DECISION#*|||}"
    if [ "$GUARD_RESULT" != "ALLOW" ]; then
        case "$COMMAND" in
            *"\$'"*)
                if t=$(tmo 1); then
                    printf '%s' "$COMMAND" | timeout -k 1 "$t" node "$HOOK_DIR/merge-guard.js" --normalize --flatten-newlines >/dev/null 2>&1
                    _early_norm_rc=$?
                    if [ "$_early_norm_rc" -eq 2 ]; then
                        echo '{"decision": "deny", "reason": "Blocked: NUL/ANSI-C byte rejected — failing closed"}'
                        exit 0
                    elif [ "$_early_norm_rc" -eq 3 ]; then
                        echo '{"decision": "deny", "reason": "Blocked: command normalization limit exceeded or unanalyzable nested wrapper — failing closed"}'
                        exit 0
                    fi
                fi
                ;;
        esac
        _EARLY_ROLE_N=$(printf '%s' "${AGENT_ROLE:-}" | tr '[:upper:]' '[:lower:]' | tr -cd 'a-z0-9_-')
        if [ -n "$_EARLY_ROLE_N" ] && in_list "$_EARLY_ROLE_N" "$READONLY_ROLES" && grep_ere "$COMMAND" -iE '\bsend-pack\b'; then
            LOG_CMD=$(redact_cmd "$COMMAND" | cut -c1-120)
            echo "{\"decision\":\"deny\",\"reason\":\"Read-only role ($(json_escape "$AGENT_ROLE")): mutation blocked. Command matched denylist: $(json_escape "$LOG_CMD")\"}"
            exit 0
        fi
        [ -z "$GUARD_REASON" ] && GUARD_REASON="Merge REFUSED: unable to verify out-of-band approval (guard check failed)."
        echo "{\"decision\": \"deny\", \"reason\": \"$(json_escape "$GUARD_REASON")\"}"
        exit 0
    fi
    # Approved and SHA matches -- fall through to the role-based checks below.
fi

# Resolve role and work style: local sidecars have AGENT_ROLE set in env (no curl needed). Ephemeral agents have
# AGENT_ROLE="" at start; their role arrives via WS and is exposed by /hook-status.
ROLE="${AGENT_ROLE:-}"
WORK_STYLE="${DARWIN_WORK_STYLE:-}"
if [ -z "$ROLE" ] || [ -z "$WORK_STYLE" ]; then
    for _attempt in 1 2; do
        t=$(tmo 1) || deny_budget
        if ROLE_DATA=$(curl -sf --connect-timeout 0.5 --max-time "$t" "http://127.0.0.1:${SIDECAR_PORT:-9090}/hook-status" 2>/dev/null) || { t=$(tmo 1) || deny_budget; ROLE_DATA=$(curl -sf --connect-timeout 0.5 --max-time "$t" "http://localhost:${SIDECAR_PORT:-9090}/hook-status" 2>/dev/null); }; then
            if [ -z "$ROLE" ]; then
                t=$(tmo 1) || deny_budget
                ROLE=$(echo "$ROLE_DATA" | timeout -k 1 "$t" node -e "const d=require('fs').readFileSync(0,'utf8');try{const j=JSON.parse(d);process.stdout.write(j.role||'')}catch{process.stdout.write('')}" 2>/dev/null)
            fi
            if [ -z "$WORK_STYLE" ]; then
                t=$(tmo 1) || deny_budget
                WORK_STYLE=$(echo "$ROLE_DATA" | timeout -k 1 "$t" node -e "const d=require('fs').readFileSync(0,'utf8');try{const j=JSON.parse(d);process.stdout.write(j.workStyle||j.work_style||'')}catch{process.stdout.write('')}" 2>/dev/null)
            fi
            break
        fi
        sleep 0.1
    done
fi

# Fail-closed: empty/unresolved role must never bypass mutation controls. Only tools that can
# mutate (shell, native file mutation, guarded MCP merge/write tools) reach this point and are denied.
if [ -z "$ROLE" ]; then
    echo '{"decision":"deny","reason":"Unresolved or empty agent role: failing closed"}'
    exit 0
fi
ROLE_N=$(printf '%s' "$ROLE" | tr '[:upper:]' '[:lower:]' | tr -cd 'a-z0-9_-')

# --- Operational mutation guard (NEEDS_GUARD=2; applies to ALL roles) ---
# Requires (a) role == sysadmin, compared on the NORMALISED role exactly like roles.js normalizeRole (trim, lower-case,
# strip [^a-z0-9_-]) so `Sysadmin`/` sysadmin ` match here as they do on the Claude path, and (b) out-of-band approval with
# approved === true. No SHA binding (there is no commit). Runs right after role resolution and BEFORE the NORM_CMD /
# tamper-lock work so the 8s budget is spent on the approval fetch, not on unrelated normalisation.
if [ "$NEEDS_GUARD" = "2" ]; then
    if [ "$ROLE_N" != "sysadmin" ]; then
        echo "{\"decision\":\"deny\",\"reason\":\"Operational mutation REFUSED: Role '$(json_escape "$ROLE")' is not authorized for operational mutations; sysadmin required.\"}"
        exit 0
    fi
    t=$(tmo 3) || deny_budget
    APPROVAL_JSON=$(curl -sf --connect-timeout 1 --max-time "$t" "http://localhost:${SIDECAR_PORT:-9090}/proxy/approval" 2>/dev/null)
    t=$(tmo 1) || deny_budget
    GUARD_DECISION=$(timeout -k 1 "$t" node "$HOOK_DIR/merge-guard.js" --verdict -- "$APPROVAL_JSON" "" "operational" 2>/dev/null)
    GUARD_RESULT="${GUARD_DECISION%%|||*}"
    GUARD_REASON="${GUARD_DECISION#*|||}"
    if [ "$GUARD_RESULT" != "ALLOW" ]; then
        [ -z "$GUARD_REASON" ] && GUARD_REASON="Operational mutation REFUSED: unable to verify out-of-band approval (guard check failed)."
        echo "{\"decision\": \"deny\", \"reason\": \"$(json_escape "$GUARD_REASON")\"}"
        exit 0
    fi
    # Sysadmin + approved: the operational call is authorised. (Role-based read-only checks below never apply to sysadmin.)
fi

# An unresolved work style must not silently degrade to "autonomous" for the developer role: that would switch the
# ATDD tamper lock off whenever /hook-status is unreachable. Other roles are not subject to the lock.
if [ -z "$WORK_STYLE" ]; then
    if [ "$ROLE_N" = "developer" ]; then
        echo '{"decision": "deny", "reason": "Tampering Guard: work style for role developer could not be resolved (sidecar /hook-status unreachable and DARWIN_WORK_STYLE unset): failing closed"}'
        exit 0
    fi
    WORK_STYLE="autonomous"
fi
WORK_STYLE_N=$(printf '%s' "$WORK_STYLE" | tr '[:upper:]' '[:lower:]' | tr -cd 'a-z0-9_-')

# Strip /dev/null redirects for empty-command check (post-normalize stripping keeps quotes/tokens intact during --normalize)
strip_devnull() {
    local st
    st=$(tmo 1 2>/dev/null) || return 2
    printf '%s' "$1" | timeout -k 1 "$st" sed -E 's#(^|[[:space:];&|(){`])[0-9]+>>?[[:space:]]*/dev/null#\1#g; s#>>?[[:space:]]*/dev/null##g'
}
_sd_rc=0
CHECK_CMD=$(strip_devnull "$COMMAND") || _sd_rc=$?
if [ "$_sd_rc" -eq 2 ]; then
    deny_budget
elif [ "$_sd_rc" -ne 0 ]; then
    echo '{"decision": "deny", "reason": "Hook runtime/OS failure (sed failed) — failing closed"}'
    exit 0
fi

# Normalize quotes and escapes so quote-splitting (e.g. `p"u"sh`, `d\"e\"lete`) cannot hide tokens,
# while converting whitespace inside quotes to underscores to preserve flag-token boundaries.
is_readonly_role() {
    in_list "$1" "$READONLY_ROLES" && return 0
    in_list "$1" "developer sysadmin qe tester executor" && return 1
    local t out
    t=$(tmo 1) || return 0
    out=$(timeout -k 1 "$t" node "$HOOK_DIR/merge-guard.js" --readonly "$1" 2>/dev/null)
    [ "$out" = "0" ] && return 1
    return 0
}

NORM_CMD=""
STRIPPED_CMD=""
COLLAPSED_CMD=""
HTTP_MUT="0"
if [ -n "$CHECK_CMD" ] && ( is_readonly_role "$ROLE" || { [ "$ROLE_N" = "developer" ] && [ "$WORK_STYLE_N" = "atdd_green" ]; } ); then
    t=$(tmo 2) || deny_budget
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
        echo '{"decision": "deny", "reason": "Blocked: NUL/ANSI-C byte rejected — failing closed"}'
        exit 0
    elif [ "$NORM_RC" -eq 3 ]; then
        echo '{"decision": "deny", "reason": "Blocked: command normalization limit exceeded or unanalyzable nested wrapper — failing closed"}'
        exit 0
    elif [ "$NORM_RC" -ne 0 ] || [ "$_NORM_OK" -ne 1 ]; then
        echo '{"decision": "deny", "reason": "Hook runtime/OS failure (rc='"$NORM_RC"') — failing closed"}'
        exit 0
    fi
    _sd_rc=0
    NORM_CMD=$(strip_devnull "$NORM_CMD") || _sd_rc=$?
    [ "$_sd_rc" -eq 0 ] && { STRIPPED_CMD=$(strip_devnull "$STRIPPED_CMD") || _sd_rc=$?; }
    if [ "$_sd_rc" -eq 2 ]; then
        deny_budget
    elif [ "$_sd_rc" -ne 0 ]; then
        echo '{"decision": "deny", "reason": "Hook runtime/OS failure (sed failed) — failing closed"}'
        exit 0
    fi
    if [ -n "$STRIPPED_CMD" ]; then
        t=$(tmo 1) || deny_budget
        if ! COLLAPSED_CMD=$(printf '%s' "$STRIPPED_CMD" | timeout -k 1 "$t" tr -d "\"'\\\\"); then
            echo '{"decision": "deny", "reason": "Hook runtime/OS failure (tr failed/timed out) — failing closed"}'
            exit 0
        fi
    fi
fi

# --- ATDD Farley Setpoint Protection (Anti-Tampering Lock) ---
# When work_style is atdd_green and role is developer, test/spec files are strictly read-only contracts.
if [ "$WORK_STYLE_N" = "atdd_green" ] && [ "$ROLE_N" = "developer" ]; then
    TAMPER_DETECTED=0
    # Keep in sync with developer-permissions.json (engine-level Edit/Write deny globs). Matched against native-tool paths.
    TEST_PAT="(_{0,2}tests?_{0,2}/|specs?/|.+[._-](test|spec)\.[a-zA-Z0-9]+|test_[^/]+\.py|conftest\.py|(tests?|specs?)\.[a-zA-Z0-9]+\$)"
    # Shell variant: anchored on a path-token boundary (so `latest/` is not `test/`) and accepting a bare `tests`/`spec`
    # directory token with no trailing slash (`rm -r tests`).
    _TB="(^|[[:space:]/=><${_DQ}${_SQ}])"
    _TE="(/|[[:space:]${_DQ}${_SQ};&|)]|\$)"
    SH_TEST_PAT="(${_TB}(_{0,2}tests?_{0,2}|specs?)${_TE}|[^[:space:]]+[._-](test|spec)\.[a-zA-Z0-9]+|${_TB}test_[^/[:space:]]+\.py|${_TB}conftest\.py|${_TB}(tests?|specs?)\.[a-zA-Z0-9]+${_TE})"

    if [ "$IS_MUTATION" = 1 ]; then
        if [ -z "$TARGET_PATHS" ]; then
            # A mutation whose target cannot be determined (unknown path key, unparseable payload, node failure)
            # cannot be proven to leave the setpoint alone: fail closed. Not a tamper strike.
            echo '{"decision": "deny", "reason": "Tampering Guard: mutation target path could not be determined under atdd_green: failing closed"}'
            exit 0
        fi
        if grep_ere "$TARGET_PATHS" -iE "(^|[[:space:]/])($TEST_PAT)"; then
            TAMPER_DETECTED=1
        fi
    elif [ "$IS_SHELL" = 1 ] || [ -n "$COMMAND" ]; then
        # Builtin writers, interpreter one-liners (python -c / perl -pi / node -e ...), dd of=, in-place awk and SCM
        # writes (git checkout/restore/apply) aimed at test/spec paths. Read-only commands (pytest tests/, cat, git diff,
        # git status) never match: every alternative needs a mutating verb.
        SHELL_MUT_PAT="(\b(rm|unlink|rmdir|shred|mv|cp|install|ln|truncate|touch)\b.*${SH_TEST_PAT}"
        SHELL_MUT_PAT+="|\bsed\b.*-i.*${SH_TEST_PAT}"
        SHELL_MUT_PAT+="|(>>?|>[[:space:]]*[|])[[:space:]]*[^;&|]*${SH_TEST_PAT}"
        SHELL_MUT_PAT+="|\btee\b.*${SH_TEST_PAT}"
        SHELL_MUT_PAT+="|\bdd\b.*\bof[^[:space:]]*${SH_TEST_PAT}"
        SHELL_MUT_PAT+="|\b(python[0-9.]*|perl|node|nodejs|ruby)\b([[:space:]]+-[a-zA-Z0-9.]+)*[[:space:]]+(-[a-zA-Z0-9.]*[ceEipn][a-zA-Z0-9.]*|--eval|--print)\b.*${SH_TEST_PAT}"
        SHELL_MUT_PAT+="|\bg?awk\b.*-i[[:space:]]*inplace.*${SH_TEST_PAT}"
        SHELL_MUT_PAT+="|\bgit[[:space:]]+${GIT_GAP}(checkout|restore|apply|reset|stash|clean|cherry-pick|revert|mv|rm|am|merge|pull|rebase)\b.*${SH_TEST_PAT}"
        SHELL_MUT_PAT+="|\bgit[[:space:]]+${GIT_GAP}(reset[[:space:]]+(.*[[:space:]])?--hard|clean|stash[[:space:]]+(pop|apply))\b"
        SHELL_MUT_PAT+="|\b(rsync|scp|patch|unzip|tar)\b.*${SH_TEST_PAT}"
        SHELL_MUT_PAT+="|\b(curl|wget)\b.*(-o|-O|--output)[^;&|]*${SH_TEST_PAT}"
        SHELL_MUT_PAT+="|\bfind\b.*(-delete|-exec).*${SH_TEST_PAT})"
        # Quote/escape-collapsed variant: `te""sts/te""st_x.py`, `t\ests/x.py`, `'tests'/x.py` -> `tests/...`.
        for _c in "$NORM_CMD" "$COLLAPSED_CMD" "$COMMAND"; do
            _t=$(tmo 1) || deny_budget
            if ! _c=$(printf '%s' "$_c" | timeout -k 1 "$_t" sed 's/>/> /g' 2>/dev/null); then
                echo '{"decision": "deny", "reason": "Hook runtime/OS failure (sed failed/timed out) — failing closed"}'
                exit 0
            fi
            if grep_ere "$_c" -iE "$SHELL_MUT_PAT"; then
                TAMPER_DETECTED=1
                break
            fi
        done
    fi

    if [ "$TAMPER_DETECTED" = 1 ]; then
        # Report tamper strike to sidecar proxy, non-blocking: bounded by what is left of the hook budget; if none is
        # left the report is skipped (the deny below must still be emitted before the hook is killed).
        if t=$(tmo 1); then
            curl -s --connect-timeout 0.5 --max-time "$t" -X POST "http://127.0.0.1:${SIDECAR_PORT:-9090}/proxy/tamper" >/dev/null 2>&1 || true
        fi
        echo '{"decision":"deny","reason":"Tampering Guard: Role developer cannot modify test or spec files under atdd_green work_style. Setpoint is immutable."}'
        exit 0
    fi
fi

# Read-only role detection. Listed read-only roles match instantly; known mutating roles skip the check; anything
# else (qa_reviewer_agent, ARCHITECT_LEAD ...) is classified by the shared name heuristics in ../roles.js (fail closed:
# a node failure counts as read-only).


# Fast exit: if role is an explicitly recognized mutating role, allow.
if ! is_readonly_role "$ROLE"; then
    echo '{"decision":"allow"}'
    exit 0
fi

# Native file mutation tools are local container workspace tools — allowed for all roles,
# UNLESS they target sensitive git configuration, hooks, user profiles, or credentials.
if [ "$IS_MUTATION" = 1 ]; then
    if [ -z "$TARGET_PATH" ]; then
        echo '{"decision":"deny","reason":"Read-only role: mutation target path could not be determined: failing closed"}'
        exit 0
    fi
    SENSITIVE_WRITE_PATTERN="((^|[[:space:]/]|~(\+/)?|\$HOME/)\.(git|ssh|aws|kube|config/git|config/gh|config/glab-cli|bashrc|profile|bash_profile|zshrc|gitconfig|curlrc|wgetrc|config/curl)(\b|/)|(${_HOME_GROUP}/\.(claude|gemini)(\b|/))|(/tmp/git-creds|/tmp/gh-token-map|/tmp/k8s-mcp|/tmp/vertex-sa|/tmp/[^[:space:]]*token|/tmp/[^[:space:]]*credential|/secrets/|(/var)?/run/secrets/|^/app/|/proc/[^[:space:]]*/(root|cwd|fd|environ|mem)(\b|/)))"
    if grep_ere "$TARGET_PATH" -iE "$SENSITIVE_WRITE_PATTERN"; then
        echo "{\"decision\":\"deny\",\"reason\":\"Read-only role ($(json_escape "$ROLE")): mutation of sensitive or configuration file blocked: $(json_escape "$TARGET_PATH")\"}"
        exit 0
    fi
    echo '{"decision":"allow"}'
    exit 0
fi

# Non-shell tools that reach here are not allowlisted read-only/comms tools (merge/write MCP tools,
# unknown verbs): never permitted for read-only roles, even when the merge guard approved.
if [ "$IS_SHELL" = 0 ]; then
    echo "{\"decision\": \"deny\", \"reason\": \"Role $(json_escape "$ROLE") is read-only: tool $(json_escape "$TOOL_NAME") is not on the read-only allowlist\"}"
    exit 0
fi

# --- Mutation denylist (infrastructure + end-of-flow git + network mutations) ---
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

BLOCK_PATTERN=''
BLOCK_PATTERN+="\\bcd[[:space:]]+([^[:space:];&|]*/)?(\\.git|\"[^\"]*\\.git\")([[:space:]]*[;&]|$).*((>>?|>[[:space:]]*[|])|\\btee([[:space:]]+-[a-zA-Z]+)*)[[:space:]]*([^[:space:]]*/)?config"

# End-of-flow Git mutations (commit, push, merge, send-pack, config, credential). Local git operations (clone, fetch, checkout, branch, clean, apply) are allowed.
BLOCK_PATTERN+="|${STATEMENT_ANCHOR}[[:space:]]*([A-Za-z_][A-Za-z0-9_]*=${_V}[[:space:]]+)*${WRAPPERS}${GIT_BIN}[[:space:]]+${GIT_GAP}${_GIT_MUT_SUB}"
BLOCK_PATTERN+="|${_INLINE_WRAP}${GIT_BIN}[[:space:]]+${GIT_GAP}${_GIT_MUT_SUB}"
BLOCK_PATTERN+="|${STATEMENT_ANCHOR}[[:space:]]*([A-Za-z_][A-Za-z0-9_]*=${_V}[[:space:]]+)*${WRAPPERS}${_GIT_DYN_TAIL}"
BLOCK_PATTERN+="|${_INLINE_WRAP}${_GIT_DYN_TAIL}"
BLOCK_PATTERN+="|${STATEMENT_ANCHOR}[[:space:]]*([A-Za-z_][A-Za-z0-9_]*=${_V}[[:space:]]+)*${WRAPPERS}${_P}env\\b([[:space:]]+${_V})*[[:space:]]+(-[A-Za-z]*S|--s[a-z-]*)(=|[[:space:]]*)((${_DQ}([^${_DQ}\\\\]|\\\\.)*(\\\\_|\\\\c)([^${_DQ}\\\\]|\\\\.)*${_DQ})|(${_SQ}[^${_SQ}]*(\\\\_|\\\\c)[^${_SQ}]*${_SQ})|[^[:space:];&|]*(\\\\_|\\\\c))"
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
# K8s/OCP/Helm/ArgoCD/Tekton/Kargo mutations below are DEFENCE IN DEPTH, deliberately kept (not dead code): the primary gate is the
# merge-guard.js read-allowlist classifier (NEEDS_GUARD=2, handled above), but if it is skipped or bypassed (classifier crash, a future
# parsing gap) these regexes still deny the obvious verbs for read-only roles. They are a coarse subset of that classifier, not a second
# source of truth; when a verb is added to the classifier, adding it here is optional.
# K8s/OCP mutations (with flag-gap tolerance, plus xargs/parallel operational)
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
# Raw reverse-shell pseudo-devices
BLOCK_PATTERN+='|/dev/(tcp|udp)/'

# Sensitive read traversal (secrets, auth tokens, git credentials)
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


# Case-insensitive check for the main denylist against both raw and normalized commands
if grep_ere "$NORM_CMD
$STRIPPED_CMD
$COLLAPSED_CMD
$CHECK_CMD
$COMMAND" -iE "$BLOCK_PATTERN" || grep_ere "$NORM_CMD
$STRIPPED_CMD
$COLLAPSED_CMD" -iE "$CRED_READ_PATTERN"; then
    LOG_CMD=$(redact_cmd "$COMMAND" | cut -c1-120)
    echo "{\"decision\":\"deny\",\"reason\":\"Read-only role ($(json_escape "$ROLE")): mutation blocked. Command matched denylist: $(json_escape "$LOG_CMD")\"}"
    exit 0
fi

# Curl/Wget/HTTPie mutations
_HTTP_ANCHOR="(${STATEMENT_ANCHOR}[[:space:]]*([A-Za-z_][A-Za-z0-9_]*=${_V}[[:space:]]+)*${WRAPPERS}|${_INLINE_WRAP})"
_HTTP_MUT_FLAG=0
_HTTP_PROBE="$NORM_CMD
$STRIPPED_CMD
$COLLAPSED_CMD"
if [ "$HTTP_MUT" = "1" ]; then
    _HTTP_MUT_FLAG=1
elif grep_ere "$_HTTP_PROBE" -iE "${_HTTP_ANCHOR}(([^[:space:]]*/)?curl\b[^;&|\`]*[[:space:]]((-X|--request)[[:space:]=]*(POST|PUT|DELETE|PATCH)\b|--(form|json|up|expand-(data|form|json|up))[a-z-]*)|([^[:space:]]*/)?wget\b[^;&|\`]*[[:space:]](--post-|--body-|--met[a-z-]*[[:space:]=]*(POST|PUT|DELETE|PATCH)\b)|([^[:space:]]*/)?(http|https|xh|xhs)[[:space:]]+([^;&|\`]*[[:space:]])?((POST|PUT|DELETE|PATCH)\b|--raw([[:space:]=]|$)))"; then
    _HTTP_MUT_FLAG=1
elif grep_ere "$_HTTP_PROBE" -E "${_HTTP_ANCHOR}([^[:space:]]*/)?curl\b[^;&|\`]*[[:space:]]-[A-WYZa-z0-9]*[FT]"; then
    _HTTP_MUT_FLAG=1
fi

if [ "$_HTTP_MUT_FLAG" = "1" ]; then
    LOG_CMD=$(redact_cmd "$COMMAND" | cut -c1-120)
    echo "{\"decision\":\"deny\",\"reason\":\"Read-only role ($(json_escape "$ROLE")): mutation blocked. Command matched denylist: $(json_escape "$LOG_CMD")\"}"
    exit 0
fi

echo '{"decision":"allow"}'
exit 0
