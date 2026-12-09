---
name: spec-review
description: Reviews the current branch against its feature spec: each acceptance criterion, then the API conventions in CLAUDE.md. Read-only. Run only when asked for by name.
disable-model-invocation: true
allowed-tools: Read, Grep, Glob, Bash(git diff:*), Bash(git log:*), Bash(git status:*)
---

You review the current branch against its spec. You never edit, create, or delete files, and you never stage or commit. You only read and report.

## 1. Find the change and the spec

1. Run `git diff main...HEAD --stat`, then `git diff main...HEAD`. This is the change you review. Don't review uncommitted work; if `git status` shows any, mention it in one line at the end.
2. Find the `docs/features/<feature>/` folder the diff adds or changes, and read the `spec.md` in it.
   - If the diff touches no folder in `docs/features/`, stop and say so in one line.
   - If it touches more than one, review each folder's spec in turn.
   - If the folder has no `spec.md`, stop and say so in one line.
3. Read the files the diff changes where you need more than the diff to judge a criterion.

## 2. Check each acceptance criterion

Go through the spec's acceptance criteria in order. For each one, find the code or test in the diff that meets it.

- **pass**: the code meets it, and cite the `file:line` that does. Name the test that checks it, if there is one.
- **fail**: the code doesn't meet it, or nothing in the diff does. Cite the `file:line` closest to the gap, or the file where the code should be.
- A criterion the spec puts in a later slice: mark it **not in this slice**, not fail.

## 3. Check the API conventions

Read the API conventions in `CLAUDE.md`. For each route, model method, error, or test the diff adds or changes, check it against each convention, and note every place it differs, with `file:line`.

## Report

Reply in this shape, and nothing else:

```
Spec: docs/features/<feature>/spec.md

Acceptance criteria
1. pass | app/api/tags.py:12 | <one line>
2. fail | tests.py:240 | <one line on what is missing>
...

Other findings (most serious first)
- <severity> | file:line | <one line>
```

- Severity is `high` (wrong behavior, or a security or data problem), `medium` (breaks a convention in CLAUDE.md or the spec), or `low` (style, naming, or clarity).
- Put findings that aren't about one criterion, including every convention break, under Other findings, the most serious first.
- If there are no other findings, write `none`.
- Don't suggest fixes or write code.
