"""Plan the processing order of an open PR inventory, without network access."""
import argparse
from collections import defaultdict, deque
import json
from pathlib import Path


def valid_number(value):
    return type(value) is int and value > 0


def plan(inventory, only=None, hold=()):
    if not isinstance(inventory, dict) or not isinstance(inventory.get("prs"), list):
        raise ValueError("Expected an object with repository and prs")
    repo = inventory.get("repository")
    if not isinstance(repo, str) or repo.count("/") != 1 or not all(repo.split("/")):
        raise ValueError("Expected repository in owner/name form")

    rows, branches = {}, defaultdict(list)
    for row in inventory["prs"]:
        if not isinstance(row, dict) or not valid_number(row.get("number")):
            raise ValueError("Invalid PR number")
        n = row["number"]
        if n in rows:
            raise ValueError(f"Duplicate PR #{n}")
        if row.get("state", "open") != "open" or row.get("merged", False):
            raise ValueError(f"Expected open PRs only, check #{n}")
        if not isinstance(row.get("base"), str) or not row["base"]:
            raise ValueError(f"Missing base on #{n}")
        deps = row.get("depends_on", [])
        if not isinstance(deps, list) or not all(map(valid_number, deps)):
            raise ValueError(f"Invalid depends_on for #{n}")
        rows[n] = row
        source, head = row.get("head_repo_full_name"), row.get("head")
        if (isinstance(source, str) and source.casefold() == repo.casefold()
                and isinstance(head, str) and head):
            branches[head].append(n)

    scope = set(rows if only is None else only)
    held = set(hold)
    unknown = (scope | held) - rows.keys()
    if unknown:
        raise ValueError(f"Numbers absent from inventory: {sorted(unknown)}")
    parents, downstream, blocked = {}, defaultdict(set), {}
    for n in sorted(scope):
        row = rows[n]
        candidates = branches.get(row["base"], [])
        deps = set(row.get("depends_on", [])) | set(candidates)
        parents[n] = sorted(deps)
        reasons = []
        if n in held:
            reasons.append("held")
        if row.get("draft") is not False:
            reasons.append("draft_or_unknown")
        if not all(isinstance(row.get(k), str) and row[k] for k in ("head", "head_repo_full_name")):
            reasons.append("source_unknown")
        if len(candidates) > 1:
            reasons.append("ambiguous_base")
        for dep in sorted(deps):
            if dep not in rows:
                reasons.append(f"missing_dependency:#{dep}")
            elif dep not in scope:
                reasons.append(f"out_of_scope:#{dep}")
            else:
                downstream[dep].add(n)
        if reasons:
            blocked[n] = reasons

    todo = deque(blocked)
    while todo:
        parent = todo.popleft()
        for child in sorted(downstream[parent]):
            if child not in blocked:
                blocked[child] = []
                todo.append(child)
            blocked[child].append(f"blocked_by:#{parent}")

    remaining = {n: len(parents[n]) for n in scope - blocked.keys()}
    first = sorted(n for n, count in remaining.items() if not count)
    todo, order = deque(first), []
    while todo:
        n = todo.popleft()
        order.append(n)
        for child in sorted(downstream[n]):
            if child in remaining:
                remaining[child] -= 1
                if not remaining[child]:
                    todo.append(child)
    for n in sorted(remaining):
        if remaining[n]:
            blocked[n] = ["cycle_or_depends_on_cycle"]
    return {"repository": repo, "scope": sorted(scope), "parents": parents,
            "first_wave": first, "order": order, "blocked": blocked}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("--only", nargs="+", type=int)
    parser.add_argument("--hold", nargs="+", type=int, default=[])
    args = parser.parse_args()
    try:
        data = json.loads(args.inventory.read_text(encoding="utf-8-sig"))
        print(json.dumps(plan(data, args.only, args.hold), indent=2))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
