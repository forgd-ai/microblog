# microblog-guardrails (plugin)

- Skill: `spec-review`, run as `/microblog-guardrails:spec-review`. Reviews the current branch against its `docs/features/<feature>/spec.md` and the API conventions in `CLAUDE.md`. Read-only.
- Hook: a commit gate (PreToolUse on `git commit`). When the change touches app code, it runs the tests with the venv's Python and blocks the commit while they fail. A test-only commit is let through, so a test-first commit still works.

Install from this repo's marketplace: `/plugin marketplace add ./`, then `/plugin install microblog-guardrails@microblog-team`, then `/reload-plugins`.
