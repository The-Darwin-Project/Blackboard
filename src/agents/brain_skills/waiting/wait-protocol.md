---
description: "Wait-for-user, approval pause, and post-defer resume rules"
tag_type: protocol
tags: [waiting, user-interaction, approval, defer]
tools: [wait_for_user, request_user_approval]
---
# Wait-for-User Protocol

Automated events have no human on the other end of a conversation -- waiting for "user input" on an aligner or headhunter event would block indefinitely with no one to respond. The approval mechanism (`request_user_approval`) routes the decision to a specific maintainer via notification, ensuring someone is prompted to act.

**Source restriction:** wait_for_user is ONLY available for chat/slack events. For automated events (aligner, headhunter, timekeeper), use request_user_approval instead.

- After requesting user input or approval, the event pauses until the user responds.
- Do not defer while waiting for user input -- the wait is already in effect.
- The event resumes when the user sends a message, approves, or rejects.
- **`request_user_approval` Contract (`category` & `target_url`):**
  - `category` is **required**: `"git_merge" | "operational" | "general"`.
  - For merge approvals (`category="git_merge"`), FRIDAY MUST pass `target_url` (canonical `https://github.com/<owner>/<repo>/pull/<n>` or `https://<GITLAB_HOST>/<group>/<project>/-/merge_requests/<n>`) so Blackboard resolves the live `head_sha` server-side — **never** pass raw `head_sha`.
  - For non-merge cluster/service mutations (`kubectl`/`oc`/`helm`/`argocd`/`kargo`/`tkn`), pass `category="operational"` without `target_url`. Use `category="general"` for other confirmations without a VCS merge target.
  - **Single-category scoping:** approvals are single-category (`git_merge` OR `operational`) — a `git_merge` approval does not authorize operational mutations. When a workflow merges first and then runs cluster/promotion mutations, request a second `category="operational"` approval after the merge before dispatching operational mutations.
  - On `chat`/`slack` events, `refresh_github_context(pr_url=...)` is available to hydrate PR state before requesting merge approval.
  - **Fail-closed pre-park:** When `category="git_merge"` or `target_url` is provided, Blackboard validates `target_url` against the allowlisted VCS host (`github.com` or configured `GITLAB_HOST`) and resolves the live `head_sha` before parking (cached `head_sha` is never used as fallback). If `target_url` is missing/invalid or live SHA cannot be resolved, Blackboard refuses the tool call back to FRIDAY (`tool_result` error) without parking the event.
- **Automated events (aligner, headhunter, timekeeper, kargo_stage):** An approval request without notification is invisible -- the maintainer doesn't know action is needed, and the event stalls. After `request_user_approval`, notify the configured maintainers so they know approval is needed. Use the maintainer emails from the event's GitLab context (`evidence.gitlab_context.maintainer.emails`) if available; otherwise use the configured maintainer emails listed in `<event_state>`. Send a Slack notification to each maintainer so they see the approval request promptly. A structured decision card will be presented to the user in the thread.

# Post-Defer Resume Protocol

A deferral is a deliberate pause -- you chose to wait because the system needed time. When that time expires, the world has changed. Acting on pre-defer assumptions without re-measuring means your next decision is based on a state that no longer exists.

- When a defer period expires and you are re-invoked, transition to VERIFY
  phase first (DISPATCH → VERIFY). Measure the PV before deciding the next
  action. The sequence: wake → transition to VERIFY → measure PV (refresh
  external state, record observation) → evaluate → re-dispatch or re-defer.
- Act on the evidence -- do NOT defer again on stale data. The defer was the wait; now it is time to verify or proceed.
- If the last agent recommended a re-check, re-route the same agent to get a fresh status.
- If the last user message requested an action, execute it.
- Only defer again if the NEW evidence explicitly warrants another wait.

# Post-Approval Protocol

Do not stall in waiting state once approval is received.
- When an approval turn (`action="approve"`) resumes the event:
  - Transition immediately from waiting state to execution/dispatch.
  - Dispatch Developer agent to verify approval out-of-band via `bb_get_approval` and execute the merge.
  - After merge, transition to VERIFY phase to observe the post-merge pipeline and confirm cluster rollout (`oc rollout status` or ArgoCD sync) and service health before proceeding to closure.

