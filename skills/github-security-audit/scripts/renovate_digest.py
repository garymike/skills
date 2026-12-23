#!/usr/bin/env python3
"""What needs a person in repos that Renovate updates. Read-only.

Dependabot alerts do not cover container images, so for a repo whose dependencies
are mostly images, "0 alerts" says little. For every active, non-fork repo with a
Renovate config this reports only:

  * a Renovate workflow that is failing or has stopped running (High);
  * open Renovate PRs whose notes name a security advisory (Medium);
  * problems Renovate lists on its dashboard, or no dashboard (Medium);
  * open Renovate PRs with failing checks (Low);
  * a full PR queue, which holds back every later update (Low);
  * actions Renovate does not track, so never updates (Low).

Routine version bumps are only counted.

Usage:
  python renovate_digest.py garymike 0-midi          # markdown to stdout
  python renovate_digest.py garymike --json          # raw data

Exit status: 0 = everything was read, whatever was found. 1 = something could not
be read, so the result is incomplete.

Needs only the gh CLI, authenticated.
"""
import argparse
import base64
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

CONFIG = re.compile(r"(\.github/|\.gitlab/)?(renovate\.json5?|\.renovaterc(\.json5?)?)")
WORKFLOW = re.compile(r"\.github/workflows/[^/]+\.ya?ml")
USES = re.compile(r"^[ \t]*(?:-[ \t]*)?uses:[ \t]*[\"']?([\w.-]+/[\w.-]+)(?:/[^@\s\"']+)?@", re.M)
ADVISORY = re.compile(r"\b(?:GHSA(?:-[0-9a-z]{4}){3}|CVE-\d{4}-\d{4,})\b")
BAD = {"FAILURE", "TIMED_OUT", "ACTION_REQUIRED", "STARTUP_FAILURE", "ERROR"}
DEFAULT_LIMIT = 10      # prConcurrentLimit in config:recommended
STALE_DAYS = 8          # Renovate runs at least weekly
BODY_LIMIT = 58000      # Renovate cuts the dashboard short near GitHub's 65,536
ORDER = {"High": 0, "Medium": 1, "Low": 2}


def gh_json(*args):
    p = subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8")
    try:
        return json.loads(p.stdout) if p.returncode == 0 else None
    except ValueError:
        return None


def file_text(repo, path):
    d = gh_json("api", f"repos/{repo}/contents/{path}")
    if not isinstance(d, dict) or "content" not in d:
        return None
    return base64.b64decode(d["content"]).decode("utf-8", "replace")


def is_renovate(login):
    """A GitHub App with "renovate" in its name. gh writes an App as `app/<slug>`, which
    no user name can match, and an App can only post where the owner installed it. The
    name alone is not enough: anyone can register `renovate-something`."""
    return re.fullmatch(r"app/[\w-]*renovate[\w-]*", (login or "").lower()) is not None


def pr_limit(config):
    """prConcurrentLimit as written in the config, else the default. 0 = no limit."""
    m = re.search(r"[\"']?prConcurrentLimit[\"']?\s*:\s*(\d+)", config or "")
    return int(m.group(1)) if m else DEFAULT_LIMIT


def sections(body):
    """Dashboard body -> {heading: text}."""
    parts = re.split(r"^## +(.+?)[ \t]*\r?$", body, flags=re.M)
    return dict(zip(parts[1::2], parts[2::2]))


def entries(text):
    """Checkbox updates in a section, without the "create all at once" boxes."""
    return [x for x in re.findall(r"^ *- \[[ x]\] *(.+)$", text or "", re.M) if "at once" not in x]


def problems_listed(text):
    """The bullets of Repository Problems, as plain text."""
    return [re.sub(r"\s+", " ", x).strip()[:200] for x in re.findall(r"^ *- (.+)$", text or "", re.M)]


def tracked(detected):
    """{workflow path: text of its Detected Dependencies blocks}. A file has one block
    per manager that reads it, so a workflow with a regex manager has two."""
    out = {}
    for m in re.finditer(r"<summary>([^<]+?) \(\d+\)</summary>(.*?)(?=<summary>|\Z)", detected or "", re.S):
        if WORKFLOW.fullmatch(m.group(1)):
            out[m.group(1)] = out.get(m.group(1), "") + m.group(2)
    return out


def untracked(workflows, detected):
    """[(path, action)] used in a workflow but missing from Renovate's list for it."""
    seen, out = tracked(detected), []
    for path, text in sorted(workflows.items()):
        for action in sorted(set(USES.findall(text))):
            if not re.search(rf"(?<![\w./-]){re.escape(action)}(?![\w.-])", seen.get(path, "")):
                out.append((path, action))
    return out


def failing(pr):
    """Names of failing checks, counting only the newest run of each."""
    newest = {}
    for c in pr.get("statusCheckRollup") or []:
        name, at = c.get("name") or c.get("context"), c.get("startedAt") or c.get("createdAt") or ""
        if name not in newest or at >= newest[name][0]:
            newest[name] = (at, (c.get("conclusion") or c.get("state") or "").upper())
    return sorted(n for n, (_, v) in newest.items() if v in BAD)


def judge(repo, config, prs, dashboard, workflows, runs, now):
    """[(severity, text)] and [problem] for one repo. `runs`: newest first, or [] when
    Renovate does not run from this repo (the hosted app)."""
    found, unread = [], []
    done = [r for r in runs if r.get("status") == "completed"]
    if done:
        age = (now - datetime.fromisoformat(done[0]["created_at"].replace("Z", "+00:00"))).days
        if done[0]["conclusion"] != "success":
            found.append(("High", f"`{repo}`: the latest Renovate run ended in `{done[0]['conclusion']}`, so no update can be trusted to arrive"))
        elif age > STALE_DAYS:
            found.append(("High", f"`{repo}`: Renovate last ran {age} days ago"))

    for pr in prs:
        ids = sorted(set(ADVISORY.findall(pr.get("body") or "")))
        if ids:
            more = f" and {len(ids) - 3} more" if len(ids) > 3 else ""
            found.append(("Medium", f"`{repo}` #{pr['number']} {pr['title']}: names {', '.join(ids[:3])}{more}"))
        if bad := failing(pr):
            found.append(("Low", f"`{repo}` #{pr['number']} {pr['title']}: failing {', '.join(f'`{b}`' for b in bad)}"))

    limit, waiting = pr_limit(config), []
    if dashboard is None:
        found.append(("Medium", f"`{repo}`: no open Dependency Dashboard issue, so problems and held updates cannot be seen"))
    else:
        s = sections(dashboard)
        for p in problems_listed(s.get("Repository Problems")):
            found.append(("Medium", f"`{repo}`: Renovate reports: {p}"))
        waiting = entries(s.get("Rate-Limited"))
        if len(dashboard) > BODY_LIMIT or "Detected Dependencies" not in s:
            unread.append(f"{repo}: the dashboard's dependency list is missing or cut short, so untracked actions were not checked")
        else:
            by_action = {}
            for path, action in untracked(workflows, s["Detected Dependencies"]):
                by_action.setdefault(action, []).append(path.rsplit("/", 1)[1])
            for action, files in sorted(by_action.items()):
                found.append(("Low", f"`{repo}`: Renovate does not track `{action}` in {', '.join(files)}, so it is never updated"))
    if limit and len(prs) >= limit:
        found.append(("Low", f"`{repo}`: {len(prs)} open Renovate PRs, at the limit of {limit}; {len(waiting)} more updates are held back"))
    return sorted(found, key=lambda f: ORDER[f[0]]), unread


def read_repo(repo, now):
    """None when the repo has no Renovate config."""
    tree = gh_json("api", f"repos/{repo}/git/trees/HEAD?recursive=1")
    if not isinstance(tree, dict) or "tree" not in tree:
        return {"repo": repo, "prs": 0, "findings": [], "unread": [f"{repo}: could not list its files"]}
    paths = [f["path"] for f in tree["tree"] if f["type"] == "blob"]
    configs = [p for p in paths if CONFIG.fullmatch(p)]
    if not configs:
        cut = [f"{repo}: the file list was cut short"] if tree.get("truncated") else []
        return {"repo": repo, "prs": 0, "findings": [], "unread": cut} if cut else None

    unread, workflows = [], {}
    config = file_text(repo, configs[0])
    if config is None:
        unread.append(f"{repo}: could not read {configs[0]}")
    for p in filter(WORKFLOW.fullmatch, paths):
        text = file_text(repo, p)
        if text is None:
            unread.append(f"{repo}: could not read {p}")
        else:
            workflows[p] = text

    prs = gh_json("pr", "list", "--repo", repo, "--state", "open", "--limit", "200", "--json",
                  "number,title,author,body,statusCheckRollup")
    if prs is None:
        unread.append(f"{repo}: could not list its PRs")
    prs = [p for p in prs or [] if is_renovate((p.get("author") or {}).get("login"))]

    issues = gh_json("issue", "list", "--repo", repo, "--state", "open", "--limit", "200", "--json", "title,author,body")
    if issues is None:
        unread.append(f"{repo}: could not list its issues")
    # By author, not title: anyone can open an issue on a public repo.
    boards = [i.get("body") or "" for i in issues or [] if is_renovate((i.get("author") or {}).get("login"))
              and (i["title"] == "Dependency Dashboard" or "## Detected Dependencies" in (i.get("body") or ""))]

    runs = []
    for p in (p for p in workflows if "renovate" in p.rsplit("/", 1)[1]):
        d = gh_json("api", f"repos/{repo}/actions/workflows/{p.rsplit('/', 1)[1]}/runs?per_page=5")
        if d is None:
            unread.append(f"{repo}: could not read the runs of {p}")
        else:
            runs += d["workflow_runs"]
    runs.sort(key=lambda r: r["created_at"], reverse=True)

    if issues is None:
        boards = [""]      # already listed as unread; do not also report a missing dashboard
    found, more = judge(repo, config, prs, boards[0] if boards else None, workflows, runs, now)
    return {"repo": repo, "prs": len(prs), "findings": [{"severity": s, "text": t} for s, t in found], "unread": unread + more}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("owners", nargs="+")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    repos, unread = [], []
    for o in a.owners:
        found = gh_json("repo", "list", o, "--limit", "1000", "--no-archived", "--source", "--json", "nameWithOwner")
        if not found:
            unread.append(f"{o}: no repos could be listed")
        repos += [r["nameWithOwner"] for r in found or []]
    now = datetime.now(timezone.utc)
    with ThreadPoolExecutor(8) as pool:
        data = [d for d in pool.map(lambda r: read_repo(r, now), repos) if d]
    unread += [x for d in data for x in d["unread"]]

    if a.json:
        print(json.dumps({"repos": len(repos), "renovate": data, "unread": unread}, indent=1))
    else:
        print("### Renovate\n")
        if not data:
            print(f"None of the {len(repos)} repos has a Renovate config.")
        for d in data:
            print(f"`{d['repo']}`: {d['prs']} open Renovate PRs.")
        print()
        for f in sorted((f for d in data for f in d["findings"]), key=lambda f: ORDER[f["severity"]]):
            print(f"- {f['severity']}: {f['text']}")
        for x in unread:
            print(f"- Not checked: {x}")
    return 1 if unread else 0


if __name__ == "__main__":
    sys.exit(main())
