"""Run one project check and report its Git context, duration, and exit code."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def git_state(cwd):
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}

    def read(*args):
        return subprocess.check_output(["git", *args], cwd=cwd, env=env)

    return {
        "commit": read("rev-parse", "--verify", "HEAD").decode("ascii").strip(),
        "dirty": bool(read("status", "--porcelain=v1", "--untracked-files=normal")),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cwd", type=Path, default=Path.cwd(), help="Git checkout or a directory within it")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="project check and its arguments")
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("provide a project check after --")

    cwd = args.cwd.resolve()
    try:
        before = git_state(cwd)
    except (OSError, subprocess.CalledProcessError) as error:
        parser.exit(2, f"Cannot read the candidate Git state: {error}\n")

    started_at = time.monotonic()
    outcome = "exited"
    exit_code = None
    try:
        # Keep child output live, including the test runner's own skip summary.
        exit_code = subprocess.run(command, cwd=cwd, check=False).returncode
        result_code = exit_code if exit_code >= 0 else 128 - exit_code
    except OSError as error:
        print(f"Cannot start the check: {error}", file=sys.stderr)
        outcome = "launch_error"
        result_code = 127 if isinstance(error, FileNotFoundError) else 126
    except KeyboardInterrupt:
        outcome = "interrupted"
        result_code = 130
    elapsed_seconds = round(time.monotonic() - started_at, 3)

    try:
        after = git_state(cwd)
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"Cannot read the Git state after the check: {error}", file=sys.stderr)
        after = None

    record = {
        "cwd": str(cwd),
        "command": command,
        "git_before": before,
        "git_after": after,
        "elapsed_seconds": elapsed_seconds,
        "outcome": outcome,
        "exit_code": exit_code,
    }
    print("\nacceptance_record=" + json.dumps(record), flush=True)
    return result_code


if __name__ == "__main__":
    sys.exit(main())
