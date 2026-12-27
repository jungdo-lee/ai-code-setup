#!/usr/bin/env python3
"""Read Gradle's own JUnit XML results and print what really ran, as one JSON line.

Used by the final gate of a multi-agent workflow, so that "tests ran and passed"
rests on Gradle's files and not on an agent's report. Read-only.

A class is fresh when its suite started after the last edit of every changed file.
The suite's own timestamp is used, not the file time, because a result restored
from the build cache gets a new file time.
"""
import argparse, json, os, sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

SKIP_DIRS = {".git", ".gradle", ".worktrees", "node_modules", "src"}


def result_files(repo):
    for root, dirs, files in os.walk(repo):
        if os.path.basename(os.path.dirname(root)) == "test-results":
            dirs[:] = []
            yield from (os.path.join(root, f) for f in files if f.startswith("TEST-") and f.endswith(".xml"))
            continue
        # a nested checkout has its own results; they are not this checkout's
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not os.path.exists(os.path.join(root, d, ".git"))]


def started(suite):
    t = datetime.fromisoformat(suite.get("timestamp").replace("Z", "+00:00"))
    return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).timestamp()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--repo", required=True)
    p.add_argument("--class", dest="classes", action="append", default=[])
    p.add_argument("--changed", action="append", default=[])
    a = p.parse_args()
    if not os.path.isdir(a.repo):
        sys.exit(f"not a directory: {a.repo}")

    edits = [os.path.getmtime(f) for f in (os.path.join(a.repo, c) for c in a.changed) if os.path.isfile(f)]
    last_edit = max(edits, default=None)
    suites, unreadable = [], []
    for path in result_files(a.repo):
        outer = os.path.basename(path)[5:-4].split("$")[0]
        if not any(outer == c or outer.endswith("." + c) for c in a.classes):
            continue
        try:
            suite = ET.parse(path).getroot()
            suites.append((outer, started(suite), suite))
        except (ET.ParseError, ValueError, AttributeError):
            unreadable.append(os.path.relpath(path, a.repo))

    out = []
    for c in a.classes:
        mine = [(t, s) for outer, t, s in suites if outer == c or outer.endswith("." + c)]
        fresh = [s for t, s in mine if last_edit is not None and t > last_edit]
        cases = [k for s in fresh for k in s.iter("testcase")]
        out.append({
            "class": c,
            "found": bool(mine),
            "fresh": bool(fresh),
            "executed": sum(k.find("skipped") is None for k in cases),
            "skipped": sum(k.find("skipped") is not None for k in cases),
            "failed": [f'{k.get("classname")}.{k.get("name")}' for k in cases
                       if k.find("failure") is not None or k.find("error") is not None],
        })
    print(json.dumps({"changedFilesSeen": len(edits), "classes": out, "unreadable": unreadable}))


if __name__ == "__main__":
    main()
