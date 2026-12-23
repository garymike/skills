#!/usr/bin/env python3
"""Find actions pinned to a commit that is not a release. Read-only.

A full-SHA pin can still be wrong in ways every other check calls green:

  * No version tag points at the commit. Dependabot reads no version from it,
    takes the commit itself as the latest and never proposes an update, or it
    follows the action's development branch. (Medium)
  * The version comment names a different version than the commit. (Low)

A comment naming one of the action's branches (`# main`, `# stable`) marks a pin
that follows a branch on purpose, and is only listed.

`garymike/security-workflows` pins are left out: that repo is pinned by commit
and automerge_digest.py checks those pins.

Usage:
  python check_action_pins.py garymike 0-midi          # markdown to stdout
  python check_action_pins.py garymike --json          # raw data

Exit status: 0 = everything was read, whatever was found. 1 = a repo, file or
action could not be read, so the result is incomplete.

Needs the gh CLI (authenticated) and git.
"""
import argparse
import base64
import json
import re
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

SKIP = "garymike/security-workflows"
PIN = re.compile(
    r"^[ \t]*(?:-[ \t]*)?uses:[ \t]*[\"']?([\w.-]+/[\w.-]+)(?:/[^@\s\"']+)?@([0-9a-f]{40})[\"']?[ \t]*(?:#[ \t]*(\S*))?",
    re.M,
)
VERSION = re.compile(r"v?\d+(\.\d+)*")
WORKFLOW = re.compile(r"\.github/workflows/[^/]+\.ya?ml")
ACTION = re.compile(r"(.*/)?action\.ya?ml")


def gh_json(path):
    p = subprocess.run(["gh", "api", path], capture_output=True, text=True, encoding="utf-8")
    try:
        return json.loads(p.stdout) if p.returncode == 0 else None
    except ValueError:
        return None


def find_pins(text):
    """[(owner/repo, sha, first word of the comment)] for every full-SHA `uses:`."""
    return [m.groups(default="") for m in PIN.finditer(text)]


def parse_refs(out):
    """`git ls-remote --heads --tags` output -> (tags by commit, branch names).

    An annotated tag has two lines; the `^{}` one carries the commit."""
    tags, branches = defaultdict(set), set()
    for line in out.splitlines():
        sha, _, ref = line.partition("\t")
        if ref.startswith("refs/tags/"):
            tags[sha].add(ref[len("refs/tags/"):].removesuffix("^{}"))
        elif ref.startswith("refs/heads/"):
            branches.add(ref[len("refs/heads/"):])
    return tags, branches


def judge(sha, label, tags, branches):
    """(severity, reason) for one pin, or None when it is a labelled release."""
    names = tags.get(sha, set())
    versions = sorted(t for t in names if VERSION.fullmatch(t))
    if not versions:
        if label in branches and not VERSION.fullmatch(label):
            return "Info", f"follows the `{label}` branch"
        if names:
            return "Medium", f"its only tag is `{sorted(names)[0]}`, which is not a version, so Dependabot will not update it"
        return "Medium", "no tag points at this commit, so it is not a release"
    if VERSION.fullmatch(label):
        want = label.removeprefix("v")
        have = [v.removeprefix("v") for v in versions]
        if not any(v == want or v.startswith(want + ".") for v in have):
            return "Low", f"labelled `{label}` but the commit is `{versions[-1]}`"
    return None


def repo_pins(repo):
    """(pins, problems) for one repo's workflows and composite actions."""
    tree = gh_json(f"repos/{repo}/git/trees/HEAD?recursive=1")
    if not isinstance(tree, dict) or "tree" not in tree:
        return [], [f"{repo}: could not list its files"]
    problems = [f"{repo}: the file list was cut short"] if tree.get("truncated") else []
    pins = []
    for f in tree["tree"]:
        if f["type"] != "blob" or not (WORKFLOW.fullmatch(f["path"]) or ACTION.fullmatch(f["path"])):
            continue
        blob = gh_json(f"repos/{repo}/git/blobs/{f['sha']}")
        if not isinstance(blob, dict) or "content" not in blob:
            problems.append(f"{repo}: could not read {f['path']}")
            continue
        text = base64.b64decode(blob["content"]).decode("utf-8", "replace")
        pins += [(repo, f["path"], *p) for p in find_pins(text) if p[0] != SKIP]
    return pins, problems


def action_refs(action):
    try:
        p = subprocess.run(["git", "ls-remote", "--heads", "--tags", f"https://github.com/{action}"],
                           capture_output=True, text=True, encoding="utf-8", timeout=60)
    except subprocess.TimeoutExpired:
        return action, None
    return action, parse_refs(p.stdout) if p.returncode == 0 and p.stdout else None


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("owners", nargs="+")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    repos, problems = [], []
    for o in a.owners:
        p = subprocess.run(["gh", "repo", "list", o, "--limit", "1000", "--no-archived", "--source",
                            "--json", "nameWithOwner"], capture_output=True, text=True, encoding="utf-8")
        found = [r["nameWithOwner"] for r in json.loads(p.stdout)] if p.returncode == 0 else []
        if not found:
            problems.append(f"{o}: no repos could be listed")
        repos += found

    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(repo_pins, repos))
        pins = [x for r, _ in results for x in r]
        problems += [x for _, r in results for x in r]
        refs = dict(pool.map(action_refs, sorted({p[2] for p in pins})))
    problems += [f"{n}: could not read its tags" for n, r in sorted(refs.items()) if r is None]

    if repos and not pins:
        problems.append("no pins found in any repo, which means the scan is broken, not that all is well")

    groups = defaultdict(set)
    for repo, path, action, sha, label in pins:
        if refs[action] and (verdict := judge(sha, label, *refs[action])):
            groups[(*verdict, action, sha, label)].add(f"{repo}/{path}")
    order = {"Medium": 0, "Low": 1, "Info": 2}
    findings = [{"severity": k[0], "reason": k[1], "action": k[2], "sha": k[3], "label": k[4], "files": sorted(v)}
                for k, v in sorted(groups.items(), key=lambda i: (order[i[0][0]], i[0]))]

    if a.json:
        print(json.dumps({"repos": len(repos), "pins": len(pins), "findings": findings, "unread": problems}, indent=1))
    else:
        print(f"### Action pins\n\n{len(pins)} pins of {len(refs)} actions in {len(repos)} repos.\n")
        for f in findings:
            where = sorted({"/".join(x.split("/")[:2]) for x in f["files"]})
            print(f"- {f['severity']}: `{f['action']}` at `{f['sha'][:12]}`"
                  f"{' (`# ' + f['label'] + '`)' if f['label'] else ''}: {f['reason']}. In {', '.join(where)}")
        if not findings:
            print("Every pin that could be read is a labelled release.")
        for x in problems:
            print(f"- Not checked: {x}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
