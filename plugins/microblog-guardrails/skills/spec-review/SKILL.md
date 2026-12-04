---
name: spec-review
description: Reviews the current branch against its feature spec. Run it as /microblog-guardrails:spec-review.
disable-model-invocation: true
---

Review the current branch against its spec. Never edit files.

1. Start from `git diff main...HEAD`. Find the feature folder: the `docs/features/<feature>/` folder the diff adds or changes. Read its `spec.md` and `plan.md`, and `CLAUDE.md`.
2. For each numbered acceptance criterion in `spec.md` that belongs to the slice the diff builds, return pass or fail, with the `file:line` of the code or test that shows it. A criterion no test proves is a fail. Say which criteria belong to a later slice, and skip them.
3. Check the diff against the API conventions in `CLAUDE.md`: token auth, pagination capped at 100 through `to_collection_dict`, errors through `app/api/errors.py`. Return pass or fail for each, with `file:line`.
4. Then list any other findings, most serious first: a security issue, a schema change the spec doesn't describe, or a query run once per item. At most 3 smaller ones. Leave out formatting and naming.
5. If something can't be checked, say so, and why.

End with one line: "Ready for a pull request" when nothing failed, or "Not ready: fix the fails and run the review again".
