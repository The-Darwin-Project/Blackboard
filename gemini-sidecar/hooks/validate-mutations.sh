#!/bin/bash
# gemini-sidecar/hooks/validate-mutations.sh
# @ai-rules:
# 1. [Pattern]: Antigravity CLI PreToolUse hook — blocks shell mutations and native file mutations
#    for read-only roles, PLUS (regardless of role) enforces the out-of-band merge-approval guard.
# 2. [Contract]: Defense-in-depth flange. Primary enforcement is behavioral (agent rules).
#    No normalization pipeline — trusted Darwin prompts, not untrusted external code.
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
# tmo <cap>: prints min(cap, seconds left); returns 1 when the budget is exhausted.
tmo() {
    local cap="$1" left=$((HOOK_BUDGET - (SECONDS - HOOK_T0)))
    [ "$left" -lt 1 ] && return 1
    [ "$left" -lt "$cap" ] && cap="$left"
    echo "$cap"
}
grep_ere() { local txt="$1"; shift; printf '%s\n' "$txt" | /usr/bin/grep -q "$@" 2>/dev/null; local ps=("${PIPESTATUS[@]}"); [ "${ps[1]:-2}" -eq 1 ] && return 1; return 0; }

deny_budget() {
    echo '{"decision": "deny", "reason": "Hook time budget exhausted before the call could be validated: failing closed"}'
    exit 0
}

# json_escape <text>: JSON-string-escapes text (backslash, quote, control chars) in pure bash -- no node on the deny path.
json_escape() {
    local v="$1"
    v="${v//\\/\\\\}"; v="${v//\"/\\\"}"
    v="${v//$'\n'/\\n}"; v="${v//$'\r'/\\r}"; v="${v//$'\t'/\\t}"
    v=$(printf '%s' "$v" | tr -d '\000-\010\013\014\016-\037')
    printf '%s' "$v"
}

# Read stdin (PreToolUse JSON payload)
INPUT=$(cat 2>/dev/null)

if [ -z "$INPUT" ]; then
    echo '{"decision": "deny", "reason": "Malformed or unrecognized tool payload"}'
    exit 0
fi

# Parse + classify via merge-guard.js (tokenizing shell analyzer, MCP verb classifier).
# Output: OK|||<tool>|||<guard>|||<readok>|||<command>  (or __MALFORMED__). Missing helper/node => deny.
HOOK_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
_HOME_ESC=$(printf '%s' "${HOME%/}" | sed 's/[.[\*^$()+?{|]/\\&/g')
_HOME_GROUP="(~[A-Za-z0-9._-]*|\\\$HOME|\\\$\\{HOME\\}|/?home/[^/[:space:];&|]+|/?tekton/home|/?root|/?opt/app-root/src${_HOME_ESC:+|/?${_HOME_ESC#/}})"
PARSED=$(printf '%s' "$INPUT" | timeout -k 1 2 node "$HOOK_DIR/merge-guard.js" 2>/dev/null); NODE_RC=$?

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
_V="(${_DQ}[^${_DQ}]*${_DQ}|${_SQ}[^${_SQ}]*${_SQ}|[^[:space:];&|${_DQ}${_SQ}]+)"
_G="([[:space:]]+-[^[:space:];&|]+([[:space:]]+${_V})?)*"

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
        [ -z "$GUARD_REASON" ] && GUARD_REASON="Merge REFUSED: unable to verify out-of-band approval (guard check failed)."
        # Static JSON-escape of the reason (it only ever carries our own text + SHAs) -- no node needed.
        GUARD_REASON="${GUARD_REASON//\\/\\\\}"; GUARD_REASON="${GUARD_REASON//\"/\\\"}"
        echo "{\"decision\": \"deny\", \"reason\": \"$GUARD_REASON\"}"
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
        if ROLE_DATA=$(curl -sf --connect-timeout 0.5 --max-time "$t" "http://127.0.0.1:${SIDECAR_PORT:-9090}/hook-status" 2>/dev/null || curl -sf --connect-timeout 0.5 --max-time "$t" "http://localhost:${SIDECAR_PORT:-9090}/hook-status" 2>/dev/null); then
            t=$(tmo 1) || deny_budget
            if [ -z "$ROLE" ]; then
                ROLE=$(echo "$ROLE_DATA" | timeout -k 1 "$t" node -e "const d=require('fs').readFileSync(0,'utf8');try{const j=JSON.parse(d);process.stdout.write(j.role||'')}catch{process.stdout.write('')}" 2>/dev/null)
            fi
            if [ -z "$WORK_STYLE" ]; then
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
    node -e "process.stdout.write(JSON.stringify({ decision: 'deny', reason: 'Unresolved or empty agent role: failing closed' }));"
    exit 0
fi

# --- Operational mutation guard (NEEDS_GUARD=2; applies to ALL roles) ---
# Requires (a) role == sysadmin, compared on the NORMALISED role exactly like roles.js normalizeRole (trim, lower-case,
# strip [^a-z0-9_-]) so `Sysadmin`/` sysadmin ` match here as they do on the Claude path, and (b) out-of-band approval with
# approved === true. No SHA binding (there is no commit). Runs right after role resolution and BEFORE the NORM_CMD /
# tamper-lock work so the 8s budget is spent on the approval fetch, not on unrelated normalisation.
if [ "$NEEDS_GUARD" = "2" ]; then
    ROLE_N=$(printf '%s' "$ROLE" | tr '[:upper:]' '[:lower:]' | tr -cd 'a-z0-9_-')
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
    if [ "$ROLE" = "developer" ]; then
        echo '{"decision": "deny", "reason": "Tampering Guard: work style for role developer could not be resolved (sidecar /hook-status unreachable and DARWIN_WORK_STYLE unset): failing closed"}'
        exit 0
    fi
    WORK_STYLE="autonomous"
fi

# Strip /dev/null redirects before checking (legitimate in read commands: `grep 2>/dev/null`)
CHECK_CMD=$(printf '%s' "$COMMAND" | sed -E 's#[0-9]?>>?[[:space:]]*/dev/null##g')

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
HTTP_MUT="0"
if [ -n "$CHECK_CMD" ] && ( is_readonly_role "$ROLE" || { [ "$ROLE" = "developer" ] && [ "$WORK_STYLE" = "atdd_green" ]; } ); then
    t=$(tmo 2) || deny_budget
    exec 3< <(printf '%s' "$CHECK_CMD" | timeout -k 1 "$t" node "$HOOK_DIR/merge-guard.js" --normalize 2>/dev/null)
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
    elif [ "$NORM_RC" -ne 0 ] || [ "$_NORM_OK" -ne 1 ]; then
        echo '{"decision": "deny", "reason": "Hook runtime/OS failure (rc='"$NORM_RC"') — failing closed"}'
        exit 0
    fi
fi

# --- ATDD Farley Setpoint Protection (Anti-Tampering Lock) ---
# When work_style is atdd_green and role is developer, test/spec files are strictly read-only contracts.
if [ "$WORK_STYLE" = "atdd_green" ] && [ "$ROLE" = "developer" ]; then
    TAMPER_DETECTED=0
    # Keep in sync with developer-permissions.json (engine-level Edit/Write deny globs). Matched against native-tool paths.
    TEST_PAT="(_{0,2}tests?_{0,2}/|specs?/|.+[._-](test|spec)\.[a-zA-Z0-9]+|test_[^/]+\.py|conftest\.py|(tests?|specs?)\.[a-zA-Z0-9]+\$)"
    # Shell variant: anchored on a path-token boundary (so `latest/` is not `test/`) and accepting a bare `tests`/`spec`
    # directory token with no trailing slash (`rm -r tests`).
    _TB="(^|[[:space:]/=><${_DQ}${_SQ}])"
    _TE="(/|[[:space:]${_DQ}${_SQ};&|)]|\$)"
    SH_TEST_PAT="(${_TB}(_{0,2}tests?_{0,2}|specs?)${_TE}|[^[:space:]]+[._-](test|spec)\.[a-zA-Z0-9]+|${_TB}test_[^/[:space:]]+\.py|${_TB}conftest\.py|${_TB}(tests?|specs?)\.[a-zA-Z0-9]+${_TE})"

    if [ "$IS_MUTATION" = 1 ]; then
        t=$(tmo 2) || deny_budget
        TARGET_PATHS=$(printf '%s' "$INPUT" | timeout -k 1 "$t" node -e '
          let s = "";
          process.stdin.on("data", c => s += c);
          process.stdin.on("end", () => {
            try {
              const d = JSON.parse(s);
              const args = d.toolCall?.args ?? d.tool_input ?? d.functionCall?.args ?? {};
              const keys = ["TargetFile", "file_path", "path", "target_file", "filePath", "notebook_path"];
              const out = [];
              const grab = (o) => {
                if (!o || typeof o !== "object") return;
                for (const k of keys) { if (typeof o[k] === "string" && o[k]) out.push(o[k]); }
              };
              grab(args);
              if (Array.isArray(args.edits)) args.edits.forEach(grab);
              process.stdout.write(out.join("\n"));
            } catch (_) {
              process.stdout.write("");
            }
          });
        ' 2>/dev/null)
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
        SHELL_MUT_PAT+="|\bgit${_G}[[:space:]]+(checkout|restore|apply|reset|stash|clean|cherry-pick|revert|mv|rm|am|merge|pull|rebase)\b.*${SH_TEST_PAT}"
        SHELL_MUT_PAT+="|\bgit${_G}[[:space:]]+(reset[[:space:]]+(.*[[:space:]])?--hard|clean|stash[[:space:]]+(pop|apply))\b"
        SHELL_MUT_PAT+="|\b(rsync|scp|patch|unzip|tar)\b.*${SH_TEST_PAT}"
        SHELL_MUT_PAT+="|\b(curl|wget)\b.*(-o|-O|--output)[^;&|]*${SH_TEST_PAT}"
        SHELL_MUT_PAT+="|\bfind\b.*(-delete|-exec).*${SH_TEST_PAT})"
        # Quote/escape-collapsed variant: `te""sts/te""st_x.py`, `t\ests/x.py`, `'tests'/x.py` -> `tests/...`.
        COLLAPSED_CMD="${STRIPPED_CMD//[\"\'\\]/}"
        for _c in "$NORM_CMD" "$COLLAPSED_CMD" "$COMMAND"; do
            _c="${_c//>/> }"  # unspaced redirect (`echo x>tests/f.py`): give the path token a boundary after `>`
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
        node -e "process.stdout.write(JSON.stringify({ decision: 'deny', reason: 'Tampering Guard: Role developer cannot modify test or spec files under atdd_green work_style. Setpoint is immutable.' }));"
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
    TARGET_PATH=$(printf '%s' "$INPUT" | timeout -k 1 2 node -e '
      let s = "";
      process.stdin.on("data", c => s += c);
      process.stdin.on("end", () => {
        try {
          const d = JSON.parse(s);
          const args = d.toolCall?.args ?? d.tool_input ?? d.functionCall?.args ?? {};
          const fs = require("fs");
          const pt = require("path");
          const home = process.env.HOME || "/root";
          const out = new Set();
          function add(val) {
            if (typeof val !== "string") return;
            const v = val.trim();
            if (!v) return;
            out.add(v);
            let c = v;
            if (c.startsWith("~/")) c = pt.join(home, c.slice(2));
            else if (c.startsWith("$HOME/")) c = pt.join(home, c.slice(6));
            else if (c.startsWith("${HOME}/")) c = pt.join(home, c.slice(9));
            else if (c === "~" || c === "$HOME" || c === "${HOME}") c = home;
            c = c.replace(/^\/proc\/(self|thread-self|\d+)\/(root|cwd)/, "");
            c = pt.posix.resolve(process.cwd(), c);
            let cur = c, real = c;
            while (cur && cur !== "/") {
              try {
                if (fs.existsSync(cur)) {
                  real = pt.posix.join(fs.realpathSync(cur), c.slice(cur.length));
                  break;
                }
              } catch (e) {}
              cur = pt.posix.dirname(cur);
            }
            out.add(c);
            out.add(real);
          }
          for (const k of ["TargetFile", "file_path", "path", "Path", "target_file", "filePath", "notebook_path"]) add(args[k]);
          if (Array.isArray(args.edits)) args.edits.forEach(e => {
            if (e && typeof e === "object") {
              for (const k of ["TargetFile", "file_path", "path", "Path", "target_file", "filePath", "notebook_path"]) add(e[k]);
            }
          });
          process.stdout.write(Array.from(out).join("\n"));
        } catch (_) {
          process.stdout.write("");
        }
      });
    ' 2>/dev/null)


    SENSITIVE_WRITE_PATTERN="((^|[[:space:]/]|~|\$HOME/)\.(git|ssh|aws|kube|config/git|config/gh|config/glab-cli|bashrc|profile|bash_profile|zshrc|gitconfig|curlrc|wgetrc|config/curl)(\b|/)|(${_HOME_GROUP}/\.(claude|gemini)(\b|/))|(/tmp/git-creds|/tmp/gh-token-map|/tmp/k8s-mcp|/tmp/vertex-sa|/tmp/[^[:space:]]*token|/tmp/[^[:space:]]*credential|/secrets/|(/var)?/run/secrets/|^/app/))"
    if [ -n "$TARGET_PATH" ] && grep_ere "$TARGET_PATH" -iE "$SENSITIVE_WRITE_PATTERN"; then
        node -e "
          process.stdout.write(JSON.stringify({
            decision: 'deny',
            reason: 'Read-only role (' + process.argv[1] + '): mutation of sensitive or configuration file blocked: ' + process.argv[2]
          }));
        " -- "$ROLE" "$TARGET_PATH"
        exit 0
    fi
    echo '{"decision":"allow"}'
    exit 0
fi

# Non-shell tools that reach here are not allowlisted read-only/comms tools (merge/write MCP tools,
# unknown verbs): never permitted for read-only roles, even when the merge guard approved.
if [ "$IS_SHELL" = 0 ]; then
    echo "{\"decision\": \"deny\", \"reason\": \"Role $ROLE is read-only: tool $TOOL_NAME is not on the read-only allowlist\"}"
    exit 0
fi

# --- Mutation denylist (infrastructure + end-of-flow git + network mutations) ---
BLOCK_PATTERN=''
BLOCK_PATTERN+="\bcd[[:space:]]+(\.git|\"[^\"]*\.git\")[[:space:]]*[;&].*(>>?|>[[:space:]]*[|])[[:space:]]*config"

# End-of-flow Git mutations (commit, push, merge, send-pack, config, credential). Local git operations (clone, fetch, checkout, branch, clean, apply) are allowed.
BLOCK_PATTERN+="|\\bgit${_G}[[:space:]]+(commit|commit-tree|push|merge|send-pack|config|credential(-[a-z0-9_-]+)?)($|[^-[:alnum:]_])"
# Direct credential helper execution and CLI auth dumps
BLOCK_PATTERN+="|\\b(git-credential-[a-zA-Z0-9_-]+)\\b|([^[:space:]]*/)?git-credential-darwin\\b"
BLOCK_PATTERN+="|(^|[^[:alnum:]_])(\\.?gh(-real)?|glab)([[:space:]]+-[^[:space:]]+([[:space:]]+[^[:space:]]+)?)*[[:space:]]+auth\\b"
# Git alias and config injection bypasses
BLOCK_PATTERN+='|\bgit\s+.*(-c\s*(alias|credential|core\.hooksPath|core\.sshCommand|http\.proxy|uploadpack|receivepack)\b|--config-env\b)|\b(GIT_CONFIG_[A-Za-z0-9_]*|GIT_SSH_COMMAND)\b'
# Config and hook file redirection/writes or copy/moves
BLOCK_PATTERN+='|(>>?|>[[:space:]]*[|]|[|;&][[:space:]]*tee([[:space:]]+-[a-zA-Z]+)*)[[:space:]]*[^[:space:]]*(\.git/config|\.gitconfig|\.git/hooks|\.(bashrc|profile|bash_profile|zshrc)(\b|$)|\.curlrc|\.wgetrc|\.config/curl\b|('"${_HOME_GROUP}"'/\.(claude|gemini)(\b|/)))|\b(cp|mv|install|ln)\b.*(\.git/config|\.gitconfig|\.git/hooks|\.(bashrc|profile|bash_profile|zshrc)(\b|$)|\.curlrc|\.wgetrc|\.config/curl\b|('"${_HOME_GROUP}"'/\.(claude|gemini)(\b|/)))'
# K8s/OCP/Helm/ArgoCD/Tekton/Kargo mutations below are DEFENCE IN DEPTH, deliberately kept (not dead code): the primary gate is the
# merge-guard.js read-allowlist classifier (NEEDS_GUARD=2, handled above), but if it is skipped or bypassed (classifier crash, a future
# parsing gap) these regexes still deny the obvious verbs for read-only roles. They are a coarse subset of that classifier, not a second
# source of truth; when a verb is added to the classifier, adding it here is optional.
# K8s/OCP mutations (with flag-gap tolerance)
BLOCK_PATTERN+='|\b(kubectl|oc)\s+(((-\S+)(\s+\S+)?\s+)*(apply|delete|patch|edit|scale|create|run|exec|replace|rollout)\b)'
# Helm mutations
BLOCK_PATTERN+='|\bhelm\s+(install|upgrade|delete|rollback|uninstall)\b'
# ArgoCD mutations
BLOCK_PATTERN+='|\bargocd\s+app\s+(sync|delete|set)\b'
# Tekton mutations
BLOCK_PATTERN+='|\btkn\s+(pipeline\s+start|taskrun\s+create|pipelinerun\s+cancel)\b'
# Kargo mutations
BLOCK_PATTERN+='|\bkargo\s+(promote|verify)\b'
# PR / MR merge via CLI
BLOCK_PATTERN+='|(^|[^[:alnum:]_])(\.?gh(-real)?|glab)([[:space:]]+-[^[:space:]]+([[:space:]]+[^[:space:]]+)?)*[[:space:]]+(pr|mr)([[:space:]]+-[^[:space:]]+([[:space:]]+[^[:space:]]+)?)*[[:space:]]+merge\b'
# Package publish and versioning
BLOCK_PATTERN+='|\bnpm\s+(publish|version)\b'
# Symlinking sensitive directories
BLOCK_PATTERN+='|\bln\s+.*(/tmp/git-creds|/secrets|/var/run/secrets|/\.ssh|/\.kube|/\.aws|/\.git-credentials)'
# Raw reverse-shell pseudo-devices
BLOCK_PATTERN+='|/dev/(tcp|udp)/'

# Sensitive read traversal (secrets, auth tokens, git credentials)
CRED_READ_PATTERN='(^|[[:space:]=<>"'\''@{},:(])((((\.\.?/+)*\.\.)?)'"${_HOME_GROUP}"'/(\.(claude|gemini)(\b|/)|\.[^/[:space:];&|]*[*?\[])|/proc/[^[:space:];&|]*([*?$[{]|/(root|cwd|fd|environ|mem)(\b|/)|/task/))'
CRED_READ_PATTERN+='|(/home/[^/[:space:];&|]+|/tekton/home|/opt/app-root/src)/(\.(claude|gemini)(\b|/)|\.[^/[:space:];&|]*[*?\[])'
CRED_READ_PATTERN+='|\b(cd|pushd)([[:space:]]+-[LP]+)*([[:space:]]+'"${_HOME_GROUP}"')?[[:space:]]*[);&|]+.*\.(claude|gemini)(\b|/)'
CRED_READ_PATTERN+='|(^|[[:space:]/=<>"'\''~@{},:]|\$HOME/|\$\{HOME\}/)(\.(ssh|git-credentials|gitconfig|aws|netrc|curlrc|wgetrc|claude\.json|credentials\.json|docker|kube|config/(gh|glab-cli|gcloud|git|curl))(\b|/)|(mcp_config\.json|oauth_creds\.json|antigravity-oauth-token)\b)'
CRED_READ_PATTERN+='|/tmp/(gh[-_a-zA-Z0-9*?]*|git-creds(\b|[-/])|k8s-mcp(\b|[-/])|vertex-sa|[^[:space:]]*token|[^[:space:]]*credential)|/secrets/|(/var)?/run/secrets'


# Case-insensitive check for the main denylist against both raw and normalized commands
if grep_ere "$NORM_CMD
$STRIPPED_CMD
${STRIPPED_CMD//[\"\'\\]/}
$CHECK_CMD
$COMMAND" -iE "$BLOCK_PATTERN" || grep_ere "$NORM_CMD
$STRIPPED_CMD
${STRIPPED_CMD//[\"\'\\]/}
${NORM_CMD//$'\n'/;}
${STRIPPED_CMD//$'\n'/;}" -iE "$CRED_READ_PATTERN"; then
    LOG_CMD=$(printf '%s' "$COMMAND" | cut -c1-120)
    node -e "
      process.stdout.write(JSON.stringify({
        decision: 'deny',
        reason: 'Read-only role (' + process.argv[1] + '): mutation blocked. Command matched denylist: ' +
                process.argv[2].slice(0, 120)
      }));
    " -- "$ROLE" "$LOG_CMD"
    exit 0
fi

# Curl/Wget mutations
_HTTP_ANCHOR='(^|[;&|({`]|(\b(then|do|else|env|sudo|command|exec|nohup|timeout|xargs)\b))[[:space:]]*'
_HTTP_MUT_FLAG=0
if [ "$HTTP_MUT" = "1" ]; then
    _HTTP_MUT_FLAG=1
elif grep_ere "$NORM_CMD" -iE "${_HTTP_ANCHOR}(([^[:space:]]*/)?curl\b[^;&|\`]*((-X|--request)[[:space:]=]*(POST|PUT|DELETE|PATCH)\b|--(data|form|json|upload-file)\b)|([^[:space:]]*/)?wget\b[^;&|\`]*(--post-|--body-|--method[[:space:]=]*(POST|PUT|DELETE|PATCH)\b))"; then
    _HTTP_MUT_FLAG=1
elif grep_ere "$NORM_CMD" -E "${_HTTP_ANCHOR}([^[:space:]]*/)?curl\b[^;&|\`]*[[:space:]]-[A-Za-z0-9]*[dFT]"; then
    _HTTP_MUT_FLAG=1
fi

if [ "$_HTTP_MUT_FLAG" = "1" ]; then
    LOG_CMD=$(printf '%s' "$COMMAND" | cut -c1-120)
    node -e "
      process.stdout.write(JSON.stringify({
        decision: 'deny',
        reason: 'Read-only role (' + process.argv[1] + '): mutation blocked. Command matched denylist: ' +
                process.argv[2].slice(0, 120)
      }));
    " -- "$ROLE" "$LOG_CMD"
    exit 0
fi

echo '{"decision":"allow"}'
exit 0
