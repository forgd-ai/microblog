#!/usr/bin/env bash
# PreToolUse hook for the Bash tool. Before a `git commit`, run the unittest suite
# with the repo's venv Python and block the commit (exit 2) while tests fail.
# A commit that changes only test files is allowed through, so test-first works.
# Works on macOS, Linux and Windows (Git Bash).

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INPUT="$(cat)"

# Cheap exit for the vast majority of Bash calls.
case "$INPUT" in
  *commit*) ;;
  *) exit 0 ;;
esac

# Repo root: where the session's shell is, else the project dir.
ROOT="$(git rev-parse --show-toplevel 2>/dev/null)"
[ -z "$ROOT" ] && ROOT="${CLAUDE_PROJECT_DIR:-}"
[ -z "$ROOT" ] || [ ! -d "$ROOT" ] && exit 0
cd "$ROOT" || exit 0

# The venv's Python (macOS/Linux, then Windows).
PY=""
for candidate in venv/bin/python venv/Scripts/python.exe; do
  if [ -x "$candidate" ]; then PY="$candidate"; break; fi
done

if [ -z "$PY" ]; then
  # Can't classify without Python; only complain if this looks like a commit.
  if printf '%s' "$INPUT" | grep -Eq 'git[[:space:]]+([^"]*[[:space:]])?commit'; then
    echo "Commit blocked: no venv found (looked for venv/bin/python and venv/Scripts/python.exe in $ROOT)." >&2
    echo "Create it with: python3 -m venv venv && venv/bin/pip install -r requirements.txt" >&2
    exit 2
  fi
  exit 0
fi

VERDICT="$(printf '%s' "$INPUT" | "$PY" -I "$HERE/classify_commit.py" 2>/dev/null)"
[ -z "$VERDICT" ] && VERDICT="run: classifier failed"

case "$VERDICT" in
  none*|tests-only:*) exit 0 ;;
esac

OUTPUT="$("$PY" -m unittest tests 2>&1)"
STATUS=$?
if [ $STATUS -eq 0 ]; then
  exit 0
fi

{
  echo "Commit blocked: the test suite fails (venv python -m unittest tests). Fix the failures and commit again."
  echo "Tests ran because: ${VERDICT#run: }"
  echo "A commit that changes only test files is allowed while tests fail."
  echo
  printf '%s\n' "$OUTPUT" | tail -n 150
} >&2
exit 2
