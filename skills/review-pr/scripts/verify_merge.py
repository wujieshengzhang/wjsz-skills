"""Compare tested Git content with a projected or completed merge. Never update refs."""
import argparse
import json
from pathlib import Path
import re
import subprocess


def object_id(value):
    if not re.fullmatch(r"(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})", value):
        raise argparse.ArgumentTypeError("Supply a full object ID")
    return value.lower()


def git(repo, *args, allowed=(0,)):
    result = subprocess.run(
        ["git", "--no-replace-objects", "-C", str(repo.resolve()), *args],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120, check=False,
    )
    if result.returncode not in allowed:
        raise ValueError(f"git {args[0]} failed ({result.returncode}), verify objects, history and Git version")
    return result.returncode, result.stdout.partition(b"\n")[0].decode("ascii").strip()


def require_type(repo, oid, kind):
    if git(repo, "cat-file", "-t", oid)[1] != kind:
        raise ValueError(f"Expected a Git {kind} object for {oid}")


def compare(args):
    repo = args.repo
    require_type(repo, args.tested_tree, "tree")
    if args.phase == "before":
        require_type(repo, args.base, "commit")
        require_type(repo, args.head, "commit")
        code, tree = git(repo, "merge-tree", "--write-tree", args.base, args.head, allowed=(0, 1))
        if code == 1:
            return {"ok": False, "reason": "merge_conflict"}
    else:
        require_type(repo, args.merge, "commit")
        require_type(repo, args.tip, "commit")
        tree = git(repo, "rev-parse", "--verify", args.merge + "^{tree}")[1]
        code, _ = git(repo, "merge-base", "--is-ancestor", args.merge, args.tip, allowed=(0, 1))
        if code:
            if git(repo, "rev-parse", "--is-shallow-repository")[1] == "true":
                raise ValueError("Shallow history cannot confirm ancestry, fetch the relevant history")
            return {"ok": False, "reason": "merge_not_in_target", "tree": tree}
    if tree != args.tested_tree:
        return {"ok": False, "reason": "tree_mismatch", "tree": tree, "expected": args.tested_tree}
    return {"ok": True, "tree": tree}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="phase", required=True)
    for phase, refs in [("before", ("base", "head")), ("after", ("merge", "tip"))]:
        command = commands.add_parser(phase)
        command.add_argument("--repo", type=Path, required=True)
        for name in (*refs, "tested-tree"):
            command.add_argument("--" + name, required=True, type=object_id)
    args = parser.parse_args()
    try:
        result = compare(args)
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        parser.error(str(exc))
    print(json.dumps({"phase": args.phase, **result}))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
