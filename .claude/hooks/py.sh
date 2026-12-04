#!/usr/bin/env bash
# Run a hook script in .claude/hooks/ with the venv's Python, on macOS or Windows.
dir="${CLAUDE_PROJECT_DIR:-.}"
py="$dir/venv/bin/python"
[ -x "$py" ] || py="$dir/venv/Scripts/python.exe"
[ -x "$py" ] || py="$(command -v python3 || command -v python)"
exec "$py" "$dir/.claude/hooks/$1"
