#!/usr/bin/env python3
"""SubagentStop hook: block a sub-agent from finishing while tests fail.

Runs the same command as the test-runner agent: venv/bin/python -m unittest
tests on macOS, or venv\\Scripts\\python.exe -m unittest tests on Windows.

Skips the test-runner agent (its job is to report failures), events with an
empty agent_type (ordinary turns and /btw), and re-entries where
stop_hook_active is true, so a sub-agent is never blocked in a loop.

Every run, skipped ones included, appends one line to quality-gate.log next to
this script: the time, the agent_type and the result (passed, blocked or
skipped).
"""
import datetime
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "quality-gate.log")


def log(agent_type, result):
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(LOG, "a", encoding="utf-8") as f:
        f.write("%s\t%s\t%s\n" % (stamp, agent_type or "(empty)", result))


def venv_python(project_dir):
    if os.name == "nt":
        return os.path.join(project_dir, "venv", "Scripts", "python.exe")
    return os.path.join(project_dir, "venv", "bin", "python")


def main():
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}

    agent_type = payload.get("agent_type") or ""
    if not agent_type or agent_type == "test-runner" \
            or payload.get("stop_hook_active"):
        log(agent_type, "skipped")
        return 0

    project_dir = os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") \
        or os.getcwd()
    try:
        result = subprocess.run(
            [venv_python(project_dir), "-m", "unittest", "tests"],
            cwd=project_dir, capture_output=True, text=True,
        )
        failed, output = result.returncode != 0, result.stderr
    except OSError as exc:
        failed, output = True, "Could not run the tests: %s\n" % exc

    if failed:
        log(agent_type, "blocked")
        json.dump({
            "decision": "block",
            "reason": "Tests are failing. Fix them before you finish:\n"
                      + output[-3000:],
        }, sys.stdout)
    else:
        log(agent_type, "passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
