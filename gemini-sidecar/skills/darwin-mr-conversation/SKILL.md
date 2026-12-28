---
name: darwin-mr-conversation
description: MR/PR comment thread interaction -- read threads, respond concisely. Uses darwin-gitlab-ops or darwin-github-ops based on context.
roles: [developer, sysadmin]
---

# MR/PR Conversation

Read MR/PR comment threads, understand context, and respond concisely.

Branch cleanly on the active VCS context in the event document, preferring **`DarwinVCS` MCP** as the primary zero-heredoc interface for both platforms (available to all top-level roles with `/merge` and Prow command payload blocking):
- **`gitlab_context`**: use `DarwinVCS` (`get_mr_summary`, `list_mr_notes`, `post_mr_note`) with `project_id` and `mr_iid`; fall back to `darwin-gitlab-ops` (`glab` / GitLab MCP) only when needed.
- **`github_context`**: use `DarwinVCS` (`get_pr_summary`, `list_pr_comments`, `post_pr_comment`, `reply_to_review_comment`) with `owner`, `repo`, and `pull_number` (plus `comment_id` for inline thread replies); fall back to `darwin-github-ops` (`github-mcp-server` / `gh`) only when needed.

## Read MR/PR Discussions

Retrieve the MR/PR discussion threads (and inline review comments on GitHub PRs) to understand the context and history of the conversation.

## Post a Comment

Post a concise, actionable response as an MR/PR comment (or inline review thread reply on GitHub). Prefix summary comments with `Darwin:` to identify automated responses.

## Guidelines

- Always reference the original comment or discussion when responding (and on GitHub, reply in-thread on inline comments; NEVER resolve review threads)
- Keep responses concise and actionable
- Do NOT tag individual users (`@username`) in MR/PR comments -- FRIDAY handles all human notifications via Slack
- If the question is about code: investigate and answer
- If the question is about process/approval: escalate to maintainer
- If unsure about the answer: say so explicitly and escalate

## Reporting Results

Always end your response with a clear recommendation for FRIDAY.
Do NOT include VCS usernames (GitLab/GitHub) or @mentions -- FRIDAY has its own maintainer list.

- **Answered**: "Responded to MR/PR comment thread. No further action needed."
- **Needs human**: "Question requires human judgment. Recommend notifying maintainer via Slack to respond on the MR/PR."
- **Escalation**: "Unable to resolve. Recommend notifying maintainer via Slack for guidance."
