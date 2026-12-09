#!/usr/bin/env bash
# PreToolUse hook (Bash): block a git commit while the tests fail.
#
# Runs the same command as the test-runner agent (venv/bin/python -m unittest
# tests, or venv/Scripts/python.exe on Windows). A failing run blocks the
# commit with exit code 2 and shows the failures. A commit that changes only
# test files is let through even while the tests fail. The files counted are
# the ones already staged plus the ones the same command stages first, as in
# `git add app/models.py && git commit -m "..."`. Whenever the script can't
# tell what the commit will change, it runs the tests.
#
# Portable bash: works with macOS bash 3.2 and Git Bash on Windows.

input=$(cat)

# Most Bash calls aren't commits: leave quickly.
case "$input" in
  *commit*) ;;
  *) exit 0 ;;
esac

dir="${CLAUDE_PROJECT_DIR:-.}"
py="$dir/venv/bin/python"
[ -x "$py" ] || py="$dir/venv/Scripts/python.exe"
[ -x "$py" ] || py=""

# Decode the hook's JSON input. Line 1 is the cwd, the rest is the command.
json_py="$py"
[ -n "$json_py" ] || json_py="$(command -v python3 || command -v python)"
decoded=$(printf '%s' "$input" | PYTHONIOENCODING=utf-8 "$json_py" -c '
import json, sys
try:
    data = json.load(sys.stdin)
except ValueError:
    data = {}
print(data.get("cwd") or "")
print((data.get("tool_input") or {}).get("command") or "")
' | tr -d '\r')
cwd=$(printf '%s\n' "$decoded" | sed -n '1p')
cmd=$(printf '%s\n' "$decoded" | sed '1d')
[ -n "$CLAUDE_PROJECT_DIR" ] || [ -z "$cwd" ] || dir="$cwd"

plain_commit='(^|[^[:alnum:]_.-])git[[:space:]]+commit([[:space:]]|$)'
other_commit='(^|[^[:alnum:]_.-])git([[:space:]]+-[cC][[:space:]]+[^[:space:]]+)+[[:space:]]+commit([[:space:]]|$)'

unsure=""
if printf '%s\n' "$cmd" | grep -Eq "$plain_commit"; then
  :
elif printf '%s\n' "$cmd" | grep -Eq "$other_commit"; then
  unsure="git -C or -c before commit"
else
  exit 0
fi

cd "$dir" 2>/dev/null || unsure="can't open the project folder"
top=$(git rev-parse --show-toplevel 2>/dev/null) || unsure="not a git repository"

files=""
add_files() { files="$files
$1"; }

# Is this path a test file?
is_test() {
  case "/$1" in
    */tests.py|*/test_*.py|*_test.py|*_tests.py|*/conftest.py) return 0 ;;
    */tests/*|*/test/*) return 0 ;;
  esac
  return 1
}

if [ -z "$unsure" ]; then
  set -f  # no glob expansion while splitting words
  flat=$(printf '%s\n' "$cmd" | tr '\n' ' ')
  before="${flat%%git commit*}"
  commit="git commit${flat#*git commit}"

  # 1. Everything that runs before the commit: only `git add` (and a cd to
  #    the repository root) are understood.
  segments=$(printf '%s\n' "$before" | sed -e 's/&&/\
/g' -e 's/;/\
/g')
  while IFS= read -r seg; do
    [ -n "$unsure" ] && break
    set -- $seg
    [ $# -eq 0 ] && continue
    if [ "$1" = "cd" ] && [ $# -eq 2 ]; then
      there=$(cd "$2" 2>/dev/null && git rev-parse --show-toplevel 2>/dev/null)
      [ "$there" = "$top" ] && [ "$(cd "$2" && pwd -P)" = "$(cd "$top" && pwd -P)" ] \
        || unsure="cd to another folder"
      continue
    fi
    if [ "$1" != "git" ] || [ "$2" != "add" ]; then
      unsure="another command runs before the commit: $seg"
      break
    fi
    shift 2
    for word in "$@"; do
      case "$word" in
        *[\"\'\$\`\*\?\[\{~\\]*) unsure="git add with quoting or a pattern"; break ;;
        -A|--all|-u|--update|-f|--force|-v|--verbose|--) ;;
        -*) unsure="git add $word"; break ;;
      esac
    done
    [ -n "$unsure" ] && break
    staged=$(git add --dry-run "$@" 2>/dev/null) || { unsure="git add --dry-run failed"; break; }
    add_files "$(printf '%s\n' "$staged" | sed -n -e "s/^add '\(.*\)'\$/\1/p" -e "s/^remove '\(.*\)'\$/\1/p")"
  done <<EOF
$segments
EOF

  # 2. The commit itself. Cut off a heredoc body, replace each quoted string (the
  #    message) with one word, then read the options.
  commit="${commit%%<<*}"
  commit=$(printf '%s\n' "$commit" | sed -e 's/"[^"]*"/Q/g' -e "s/'[^']*'/Q/g")
  set -- $commit
  shift 2
  skip=""
  while [ $# -gt 0 ] && [ -z "$unsure" ]; do
    word="$1"; shift
    if [ -n "$skip" ]; then skip=""; continue; fi
    case "$word" in
      "&&"|"||"|";"|"|"|"&"|">"*|"<"*|[0-9]">"*) break ;;
      --amend) add_files "$(git diff-tree --no-commit-id --name-only -r HEAD 2>/dev/null)" ;;
      --all) add_files "$(git diff --name-only)" ;;
      --file|--message|--template|--author|--date|--cleanup|--fixup|--squash|--reuse-message|--reedit-message|--trailer)
        skip=1 ;;
      --only|--include|--pathspec-from-file*|--) unsure="git commit $word" ;;
      --*) ;;
      -?*)
        # A cluster of short options, such as -am or -vF.
        i=1
        while [ $i -lt ${#word} ]; do
          c="${word:$i:1}"
          i=$((i + 1))
          case "$c" in
            a) add_files "$(git diff --name-only)" ;;
            m|F|c|C|t) [ $i -ge ${#word} ] && skip=1; break ;;
            o|i) unsure="git commit -$c"; break ;;
          esac
        done ;;
      *) unsure="git commit with paths or words it can't read: $word" ;;
    esac
  done
  set +f

  if [ -z "$unsure" ]; then
    add_files "$(git diff --cached --name-only)"
    code=""
    while IFS= read -r f; do
      [ -z "$f" ] && continue
      is_test "$f" || { code="$f"; break; }
    done <<EOF
$files
EOF
    # Only test files (or nothing at all): let it through.
    [ -z "$code" ] && exit 0
  fi
fi

if [ -z "$py" ]; then
  echo "Commit blocked: no venv found (venv/bin/python or venv/Scripts/python.exe), so the tests can't run. Create the venv as CLAUDE.md says, then commit again." >&2
  exit 2
fi

out=$("$py" -m unittest tests 2>&1)
if [ $? -ne 0 ]; then
  {
    echo "Commit blocked: the tests fail. Fix them, or commit only test changes."
    echo
    printf '%s\n' "$out" | tail -n 80
  } >&2
  exit 2
fi
exit 0
