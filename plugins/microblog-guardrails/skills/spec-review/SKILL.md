---
name: spec-review
description: Review the current branch against its feature spec (docs/features/*/spec.md) and the API conventions in CLAUDE.md. Read-only; reports pass/fail per acceptance criterion with file:line.
disable-model-invocation: true
allowed-tools: Read Grep Glob Bash(git diff:*) Bash(git log:*) Bash(git status:*) Bash(git show:*) Bash(git merge-base:*) Bash(git rev-parse:*)
---

# spec-review

Review the current branch against its spec. **You never edit, write, move or delete files, and you never run anything that changes the repo** (no `git add`, `commit`, `checkout`, `stash`, formatters, or migrations). Use only read-only commands. If you see a fix, describe it in the report; do not make it.

## Steps

1. **Get the diff.** Run `git diff main...HEAD --stat` and then `git diff main...HEAD`. If `main` does not exist, say so and stop. If the diff is empty, say so and stop.

2. **Find the spec.** Run `git diff main...HEAD --name-only -- 'docs/features/*/spec.md'`. These are the specs this branch adds or changes.
   - None: report "No spec.md added or changed under docs/features/ on this branch" and stop. Do not guess a spec from other folders.
   - More than one: review each separately, one report section per spec.
   - Read the full spec (not just the diff of it), including its slices, "May touch" lists, "Out of scope" and "Flagged concerns" sections if present.

3. **Work out which criteria apply.** If the spec splits its acceptance criteria into slices or phases, decide which slice this branch implements (from the diff and the spec's slice descriptions). Criteria belonging to other slices are reported as `N/A (slice N, not in this branch)`, not as failures. State your reasoning in one line. If the spec has no slices, every criterion applies.

4. **Check every applicable acceptance criterion**, one by one, in the spec's own numbering. Read the changed code and the tests, not only the diff hunks, so you can see surrounding behavior. For each criterion decide:
   - **PASS**: the code implements it exactly as written, and cite the `file:line` where it is implemented (and the test `file:line` that proves it, if one exists).
   - **FAIL**: it is missing, only partly done, or contradicts the spec. Cite the `file:line` where it goes wrong, or the place it should be if the code is absent. Say what is wrong in one sentence.
   Hold the spec's exact values to the letter: status codes, response keys, defaults, caps, ordering, error bodies, casing, limits. A criterion with a test that is absent or does not assert the stated behavior is a FAIL if the spec names that test. Do not run the code or the tests; judge from reading.

5. **Check the API conventions** in `CLAUDE.md` (the "API conventions" section) against any API code in the diff: route registration, auth decorators, collection pagination and `per_page` cap, single-item loading, created-item responses, error helpers, and the test setup conventions. Skip this step with a one-line note if the diff touches no API code. Read `CLAUDE.md` fresh each time; do not rely on memory of it.

6. **Look for other findings**: files changed outside the slice's "May touch" list, anything the spec lists under "Out of scope" that the diff implements, schema changes without a migration, behavior the spec's "Flagged concerns" says must hold, missing tests, and clear bugs in the changed code.

## Report format

Start with one line: the spec path reviewed, the slice assumed (if any), and the tally, e.g. `docs/features/hashtags/spec.md, slice 1: 17 pass, 2 fail, 7 N/A`.

Then:

### Acceptance criteria
One line per criterion, in spec order:
`N. PASS|FAIL|N/A: <criterion in a few words>: path/to/file.py:LINE: <one-sentence note>`
For FAIL lines, the note says what is wrong. For N/A, give the slice instead of a location.

### API conventions
One line per convention checked: `PASS|FAIL: <convention>: path:LINE: <note>`.

### Other findings
Most serious first. Each: `[severity] path:LINE: what is wrong and why it matters`. Severities: `blocker` (breaks the spec or data), `major`, `minor`, `nit`. If there are none, write `None.`

Finish with the overall verdict: `PASS` only if every applicable criterion passes and there are no blocker findings; otherwise `FAIL`.

Do not pad the report with praise or restate the spec. Every PASS and FAIL needs a real `file:line`.
