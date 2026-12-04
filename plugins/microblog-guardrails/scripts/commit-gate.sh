#!/usr/bin/env bash
# PreToolUse (Bash, if "git commit *"): no commit with failing tests when the
# change touches app code. A commit that changes only tests is let through
# while they fail, so a test-first commit still works.
input=$(tr '\n' ' ')
# The "if" filter can still pass commands Claude Code can't parse, so act only
# when the command really is a git commit.
command=$(printf '%s' "$input" | sed -nE 's/.*"command"[[:space:]]*:[[:space:]]*"(([^"\\]|\\.)*)".*/\1/p' | head -n 1)
printf '%s' "$command" | grep -Eq '(^|[^[:alnum:]_.-])git[[:space:]]+(-[Cc][[:space:]]+[^[:space:]]+[[:space:]]+)*commit([[:space:]]|$)' || exit 0
cwd=$(printf '%s' "$input" | sed -nE 's/.*"cwd"[[:space:]]*:[[:space:]]*"(([^"\\]|\\.)*)".*/\1/p' | head -n 1)
root=$(git -C "${cwd:-${CLAUDE_PROJECT_DIR:-.}}" rev-parse --show-toplevel 2>/dev/null || printf '%s' "${CLAUDE_PROJECT_DIR:-.}")
cd "$root" || exit 0

# Changed files, staged or not: Claude often runs git add and git commit in one command.
if ! git status --porcelain 2>/dev/null | cut -c4- | sed -E 's/^"//; s/.* -> //' |
     grep -Eq '^(app/|migrations/|config\.py|microblog\.py)'; then
  echo '{"systemMessage":"Commit gate: no app code in this commit, tests not required."}'
  exit 0
fi

py=venv/bin/python
[ -x "$py" ] || py=venv/Scripts/python.exe
if [ ! -x "$py" ]; then
  echo '{"systemMessage":"Commit gate: no venv found (venv/bin/python or venv/Scripts/python.exe); tests skipped."}'
  exit 0
fi

out=$("$py" -m unittest tests 2>&1)
if [ $? -ne 0 ]; then
  {
    echo "BLOCKED by commit gate: tests are failing. Fix the code, not the tests."
    printf '%s\n' "$out" | grep -E '^(FAIL|ERROR):' | head -n 12
    printf '%s\n' "$out" | tail -n 1
  } >&2
  exit 2
fi

n=$(printf '%s\n' "$out" | sed -nE 's/^Ran ([0-9]+) tests?.*/\1/p' | tail -n 1)
echo "{\"systemMessage\":\"Commit gate: ${n:-all} tests pass.\"}"
exit 0
