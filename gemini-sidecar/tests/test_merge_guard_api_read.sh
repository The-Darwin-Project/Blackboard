#!/usr/bin/env bash
# gemini-sidecar/tests/test_merge_guard_api_read.sh
# @ai-rules:
# 1. [Constraint]: Test-only file (<=500 LOC) — verifies validate-mutations.sh merge-guard behavior for gh/glab api reads and gap hardening.
# 2. [Coverage]: T-22 (gh/glab api reads allowed for developer & reviewer, dynamic/mutating api calls denied with Merge REFUSED and Hint:) and T-23 (xargs/alias/curl/graphql/contents gap hardening across developer & reviewer).

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HOOK="${SCRIPT_DIR}/../hooks/validate-mutations.sh"

PASS=0
FAIL=0
ERRORS=()

run_test_deny_with_reason() {
  local name="$1"
  local input="$2"
  local role="$3"
  local expected_reason_substr="${4:-}"

  local output
  output="$(echo "$input" | SIDECAR_PORT=1 AGENT_ROLE="$role" AGENT_CLI="agy" DARWIN_WORK_STYLE="${DARWIN_WORK_STYLE:-autonomous}" bash "$HOOK" 2>/dev/null)" || true

  if ! echo "$output" | jq empty 2>/dev/null; then
    ERRORS+=("FAIL [$name]: output is not valid JSON: $output")
    ((FAIL++))
    return
  fi

  local actual_decision
  actual_decision="$(echo "$output" | jq -r '.decision')"

  if [[ "$actual_decision" != "deny" ]]; then
    ERRORS+=("FAIL [$name]: expected decision='deny', got '$actual_decision' (output: $output)")
    ((FAIL++))
    return
  fi

  local reason
  reason="$(echo "$output" | jq -r '.reason // empty')"

  if [[ -z "$reason" ]]; then
    ERRORS+=("FAIL [$name]: decision=deny but 'reason' field is missing or empty")
    ((FAIL++))
    return
  fi

  if [[ -n "$expected_reason_substr" ]] && [[ "$reason" != *"$expected_reason_substr"* ]]; then
    ERRORS+=("FAIL [$name]: expected reason containing '$expected_reason_substr', got '$reason'")
    ((FAIL++))
    return
  fi

  echo "PASS [$name]"
  ((PASS++))
}

mg() { # name, tool, args-json, role
  run_test_deny_with_reason "$1" "{\"toolCall\":{\"name\":\"$2\",\"args\":$3}}" "$4" "Merge REFUSED"
}

sh_merge() { # name, command, role
  local cmd_json
  cmd_json="$(jq -cn --arg c "$2" '{CommandLine:$c}')"
  mg "$1" run_command "$cmd_json" "$3"
}

check_in() { # dir name command role expected(deny|allow)
  local dir="$1" name="$2" cmd="$3" role="$4" want="$5" out got
  out="$(cd "$dir" && jq -cn --arg c "$cmd" '{toolCall:{name:"run_command",args:{CommandLine:$c}}}' | SIDECAR_PORT=1 AGENT_ROLE="$role" DARWIN_WORK_STYLE=autonomous bash "$HOOK" 2>/dev/null)"
  got="$(echo "$out" | jq -r '.decision')"
  if [[ "$got" == "$want" ]] && { [[ "$want" == allow ]] || [[ "$out" == *"Merge REFUSED"* ]]; }; then
    echo "PASS [$name]"; ((PASS++))
  else
    ERRORS+=("FAIL [$name]: want=$want got=$out"); ((FAIL++))
  fi
}

# T-22: gh/glab api READ with ?query / quoted $VAR allowed; runtime-shaped argv still guarded
for role in developer reviewer; do
  check_in "$PWD" "T-22a ($role): glab api read with ?query" 'glab api "projects/123/merge_requests?state=opened"' "$role" allow
  check_in "$PWD" "T-22b ($role): glab api read with quoted var" 'glab api "projects/$ID/merge_requests"' "$role" allow
  check_in "$PWD" "T-22c ($role): gh api GET with quoted var" 'gh api -X GET "repos/o/r/pulls/${PR}/files?per_page=100"' "$role" allow
done

sh_merge "T-22d: glab api PUT" 'glab api -X PUT "projects/$ID/merge_requests/$IID/merge"' developer
run_test_deny_with_reason "T-22d-hint: glab api PUT includes Hint" "$(jq -cn --arg c 'glab api -X PUT "projects/$ID/merge_requests/$IID/merge"' '{toolCall:{name:"run_command",args:{CommandLine:$c}}}')" developer "Hint:"
sh_merge "T-22e: gh api shorthand PUT" 'gh api -iXPUT repos/o/r/pulls/1/merge' developer
sh_merge "T-22f: gh api quoted array bypass" 'gh api -H "${A[@]}" repos/o/r/pulls/1/merge' developer
sh_merge "T-22g: gh api unquoted var bypass" 'gh api repos/o/r/pulls/1/merge $M' developer
sh_merge "T-22h: gh api dynamic flag name" 'gh api "-$M" repos/o/r/pulls/1/merge' developer
sh_merge "T-22i: glab dynamic action" 'glab $ACTION 1' developer

# T-23: merge-guard gap hardening
sh_merge "T-23a: xargs gh api blocked" 'echo x | xargs gh api' developer
sh_merge "T-23b: gh alias blocked" 'gh m 5' developer
sh_merge "T-23c: curl unquoted ARGS blocked" 'curl $ARGS' developer
sh_merge "T-23d: gh api graphql dynamic query blocked" 'gh api graphql -f query="$Q"' developer
sh_merge "T-23e: gh api contents dynamic branch blocked" 'gh api -X PUT repos/o/r/contents/f -f branch="$B" -f message=m' developer
check_in "$PWD" "T-23f: xargs git add allowed" 'git ls-files -m | xargs git add' developer allow
for role in developer reviewer; do
  check_in "$PWD" "T-23g ($role): gh api graphql literal query allowed" 'gh api graphql -f query='\''query($o:String!){repository(owner:$o,name:"r"){id}}'\'' -F o=x' "$role" allow
done

echo "=== Results ==="
echo "Passed: $PASS"
echo "Failed: $FAIL"

if [[ ${#ERRORS[@]} -gt 0 ]]; then
  echo ""
  echo "--- Failures ---"
  for err in "${ERRORS[@]}"; do
    echo "  $err"
  done
fi

echo ""
if [[ $FAIL -gt 0 ]]; then
  echo "SUITE FAILED"
  exit 1
else
  echo "ALL TESTS PASSED"
  exit 0
fi
