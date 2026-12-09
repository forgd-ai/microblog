"""Classify a Bash command from a PreToolUse hook payload (JSON on stdin).

Prints one line:
  none                 not a git commit
  tests-only: <files>  a commit whose changed files are all test files
  run: <reason>        a commit that may change non-test files, or we can't tell

Anything we cannot parse or resolve with certainty is "run".
"""
import fnmatch
import json
import os
import re
import shlex
import subprocess
import sys

HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n.*?\n[ \t]*\2[ \t]*(?=\n|$)", re.S)
FALLBACK = re.compile(r"\bgit\b(\s+\S+)*?\s+commit\b")
SAFE_BEFORE = {("git", "status"), ("git", "diff"), ("git", "log"), ("git", "show")}
OPERATORS = {"&&", "||", ";", "|", "&", "\n"}
GLOB = re.compile(r"[*?\[\]{}$`~]")


def is_test_file(path):
    p = path.replace("\\", "/")
    base = p.rsplit("/", 1)[-1]
    parts = p.split("/")[:-1]
    return (
        base in ("tests.py", "conftest.py")
        or fnmatch.fnmatch(base, "test_*.py")
        or fnmatch.fnmatch(base, "*_test.py")
        or "tests" in parts
        or "test" in parts
    )


def git_lines(*args):
    out = subprocess.run(["git", *args], capture_output=True, text=True)
    if out.returncode != 0:
        return None
    return [l for l in out.stdout.split("\0") if l]


def split_segments(tokens):
    segs, cur = [], []
    for t in tokens:
        if t in OPERATORS:
            segs.append(cur)
            cur = []
        else:
            cur.append(t)
    segs.append(cur)
    return [s for s in segs if s]


def git_sub(seg):
    """Return (subcommand, args, has_global_opts) for a git segment, else None."""
    i = 0
    while i < len(seg) and re.match(r"^\w+=", seg[i]):  # VAR=val git ...
        i += 1
    if i >= len(seg) or seg[i] != "git":
        return None
    i += 1
    global_opts = False
    while i < len(seg) and seg[i].startswith("-"):
        global_opts = True
        i += 2 if seg[i] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace") else 1
    if i >= len(seg):
        return None
    return seg[i], seg[i + 1:], global_opts


def classify(command):
    stripped = HEREDOC.sub("", command)
    try:
        lex = shlex.shlex(stripped.replace("\n", " ; "), posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        tokens = list(lex)
    except ValueError:
        return "run: command could not be parsed" if FALLBACK.search(command) else "none"

    segs = split_segments(tokens)
    commit_at = None
    for n, seg in enumerate(segs):
        sub = git_sub(seg)
        if sub and sub[0] == "commit":
            commit_at = n
            break
    if commit_at is None:
        for seg in segs:  # bash -c "git commit ...", eval, xargs ...
            if seg and seg[0] in ("bash", "sh", "zsh", "eval", "xargs", "env", "sudo", "command") \
                    and FALLBACK.search(" ".join(seg)):
                return "run: commit hidden inside a wrapper command"
        return "none"

    _, cargs, gopts = git_sub(segs[commit_at])
    if gopts:
        return "run: git global options on the commit"

    # Flags on the commit itself.
    all_flag = amend = False
    pathspec = False
    skip_next = False
    for a in cargs:
        if skip_next:
            skip_next = False
            continue
        if a == "--":
            pathspec = True
            break
        if a.startswith("--"):
            if a in ("--all",):
                all_flag = True
            elif a == "--amend":
                amend = True
            elif a in ("--message", "--file", "--author", "--date", "--reuse-message",
                       "--reedit-message", "--fixup", "--squash", "--template",
                       "--cleanup", "--trailer"):
                skip_next = True
            elif a in ("--only", "--include", "--interactive", "--patch"):
                return "run: commit uses --only/--include/--patch"
        elif a.startswith("-") and len(a) > 1:
            letters = a[1:]
            if "a" in letters:
                all_flag = True
            if any(c in letters for c in "pio"):
                return "run: commit uses -p/-i/-o"
            if letters[-1] in "mFCct":  # option whose value is the next token
                skip_next = True
        else:
            pathspec = True
            break
    if pathspec:
        return "run: commit names explicit paths"
    if amend:
        return "run: commit --amend includes the previous commit's files"

    files = set()
    # Earlier segments of the same command: only `git add <plain files>` and read-only git.
    for seg in segs[:commit_at]:
        sub = git_sub(seg)
        if sub is None:
            return "run: command runs something else before the commit"
        name, args, g = sub
        if g:
            return "run: git global options before the commit"
        if (("git", name)) in SAFE_BEFORE:
            continue
        if name != "add":
            return f"run: `git {name}` before the commit may change what is staged"
        for a in args:
            if a == "--":
                continue
            if a.startswith("-") or a == "." or GLOB.search(a) or os.path.isdir(a):
                return f"run: `git add {a}` stages an unknown set of files"
            files.add(a)

    if all_flag:
        tracked = git_lines("diff", "--name-only", "--no-renames", "-z", "HEAD")
        if tracked is None:
            return "run: cannot list files for commit -a"
        files.update(tracked)
    staged = git_lines("diff", "--cached", "--name-only", "--no-renames", "-z")
    if staged is None:
        return "run: cannot list staged files"
    files.update(staged)

    files = {f for f in files if f}
    if not files:
        return "run: no changed files found for this commit"
    if all(is_test_file(f) for f in files):
        return "tests-only: " + ", ".join(sorted(files))
    return "run: commit changes " + ", ".join(sorted(f for f in files if not is_test_file(f)))


def main():
    try:
        payload = json.load(sys.stdin)
        command = payload.get("tool_input", {}).get("command", "")
    except Exception:
        print("run: could not read hook input")
        return
    if not isinstance(command, str) or "commit" not in command:
        print("none")
        return
    print(classify(command))


if __name__ == "__main__":
    main()
