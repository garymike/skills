#!/usr/bin/env python3
"""Weekly digest of Dependabot auto-merge across an estate. Read-only.

For every active, non-fork repo of the given owners it reports:

  * the declared level (`automerge:` in .github/repo-metadata.yml) and whether
    the repo's real settings can support it;
  * what Dependabot merged in the window, split into auto-merged (merged by
    github-actions) and merged by a person;
  * open Dependabot PRs: stuck with auto-merge on, held by the policy (with the
    reason the workflow logged), or never evaluated;
  * failures of the two auto-merge workflows in the window;
  * every `garymike/security-workflows` pin that moved in the window, whoever
    moved it, and any pin to a commit that is not on that repo's main.

Usage:
  python automerge_digest.py garymike 0-midi            # markdown to stdout
  python automerge_digest.py garymike --days 7 --json   # raw data

Needs only the gh CLI, authenticated as the owner (variables and branch
protection need admin read). No jq: Git Bash on Windows ships without it.
"""
import argparse
import base64
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

AUTOMERGE_WF = "Dependabot auto-merge"
KEEP_WF = "Dependabot keep current"
# keep-current's backstop runs once a day, and GitHub can start a schedule many hours late, so a
# healthy auto-merge can wait more than a day.
STUCK_HOURS = 36
# Required checks that only scan. A `tested` repo needs at least one other.
SCAN_ONLY = re.compile(
    r"^(scan / |gha-security / |sast / |iac-security / |codeql / |skill-audit / )"
    r"|^(CodeQL|Semgrep OSS|Checkov|Analyze|analyze)\b|^CodeQL analyze"
)
LEVELS = ("tested", "scanned", "manual")
# The shared workflows every repo trusts. Their pin bumps skip the size rules and
# the release hold, so this digest is where a person sees them.
SHARED = "garymike/security-workflows"
PIN = re.compile(rf"^\s*(?:-\s*)?uses:\s*[\"']?{re.escape(SHARED)}/([^@\s\"']+)@([^\s\"'#]+)", re.M)


def gh(*args):
    p = subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8")
    return p.returncode, p.stdout, p.stderr


def gh_json(*args):
    rc, out, _ = gh(*args)
    if rc:
        return None
    try:
        return json.loads(out)
    except ValueError:
        return None


def file_text(repo, path, ref=None):
    q = f"repos/{repo}/contents/{path}" + (f"?ref={ref}" if ref else "")
    d = gh_json("api", q)
    if not isinstance(d, dict) or "content" not in d:
        return None
    return base64.b64decode(d["content"]).decode("utf-8", "replace")


def meta_field(text, key):
    if text is None:
        return None
    m = re.search(rf"^{key}:\s*([A-Za-z-]+)", text, re.M)
    return m.group(1) if m else None


def required_checks(repo, branch):
    """(contexts, strict) from classic protection and rulesets combined."""
    checks, strict = set(), False
    d = gh_json("api", f"repos/{repo}/branches/{branch}/protection/required_status_checks")
    if isinstance(d, dict):
        checks |= {c.get("context") for c in d.get("checks") or []}
        strict = strict or bool(d.get("strict"))
    for rule in gh_json("api", f"repos/{repo}/rules/branches/{branch}") or []:
        if rule.get("type") == "required_status_checks":
            p = rule.get("parameters") or {}
            checks |= {c.get("context") for c in p.get("required_status_checks") or []}
            strict = strict or bool(p.get("strict_required_status_checks_policy"))
    return sorted(c for c in checks if c), strict


def job_log(repo, job_id):
    """A job's log, or None. gh 2.108 refuses to print one without the flag, because
    logs carry colour codes; older versions do not know the flag."""
    path = f"repos/{repo}/actions/jobs/{job_id}/logs"
    rc, out, err = gh("api", "--allow-escape-sequences", path)
    if rc and "unknown flag" in err:
        rc, out, err = gh("api", path)
    return None if rc else out


def stuck_reason(pr, now):
    """Why an auto-merge has not landed, or None while it is still within normal time."""
    armed = datetime.fromisoformat(pr["autoMergeRequest"]["enabledAt"].replace("Z", "+00:00"))
    hours = (now - armed).total_seconds() / 3600
    if hours < STUCK_HOURS:
        return None
    checks = pr.get("statusCheckRollup") or []
    bad = sorted({c.get("name") or c.get("context") for c in checks
                  if (c.get("conclusion") or c.get("state")) in ("FAILURE", "ERROR", "TIMED_OUT", "CANCELLED")})
    if bad:
        why = "failing: " + ", ".join(bad)
    elif pr["mergeStateStatus"] == "BLOCKED":
        why = "BLOCKED with no failed check, so a required check has not reported"
    else:
        why = pr["mergeStateStatus"]
    age = f"{hours:.0f} hours" if hours < 48 else f"{hours / 24:.0f} days"
    return f"auto-merge on for {age}; {why}"


def last_notice(repo, branch):
    """(decision dependabot-automerge.yml logged for a PR branch or None, whether it was readable)."""
    runs = gh_json("run", "list", "--repo", repo, "--workflow", AUTOMERGE_WF, "--branch", branch,
                   "--limit", "10", "--json", "databaseId,conclusion")
    if runs is None:
        return None, False
    # Runs that never decided anything: cancelled by a newer one, or created by a
    # bot's branch update and waiting for approval.
    run = next((x for x in runs if x.get("conclusion") not in ("action_required", "cancelled", "", None)), None)
    if run is None:
        return None, True
    if run["conclusion"] == "skipped":
        return "skipped (auto-merge already on, or switched off)", True
    jobs = gh_json("api", f"repos/{repo}/actions/runs/{run['databaseId']}/jobs") or {}
    for job in jobs.get("jobs", []):
        log = job_log(repo, job["id"])
        for line in reversed((log or "").splitlines()):
            m = re.search(r"##\[(notice|error)\](.*)", line)
            if m:
                return m.group(2).strip(), True
    return None, False  # it ran, but what it decided could not be read


def wf_failures(repo, name, since):
    """(failures in the window, whether the latest completed run failed)."""
    runs = gh_json("run", "list", "--repo", repo, "--workflow", name, "--limit", "40",
                   "--json", "conclusion,status,createdAt,event,url") or []
    done = [r for r in runs if r.get("status") == "completed" and r.get("conclusion") != "skipped"]
    latest_failed = bool(done) and done[0].get("conclusion") == "failure"
    return [r for r in runs if r.get("createdAt", "") >= since and r.get("conclusion") == "failure"], latest_failed


def shared_pins(repo, ref):
    """{(workflow file, shared workflow): {pinned refs}} at a ref, or None if unreadable."""
    files = gh_json("api", f"repos/{repo}/contents/.github/workflows?ref={ref}")
    if not isinstance(files, list):
        return None
    pins = {}
    for f in files:
        if not f["name"].endswith((".yml", ".yaml")):
            continue
        text = file_text(repo, f["path"], ref)
        if text is None:
            return None
        for path, sha in PIN.findall(text):
            pins.setdefault((f["name"], path.rsplit("/", 1)[-1]), set()).add(sha)
    return pins


def pin_moves(repo, branch, since):
    """(pins now, moves in the window as (file, shared workflow, old refs, new refs)).

    Compares the two ends of the window rather than reading PRs, so a change made
    by a direct push shows up too. Pins are None when they could not be read.
    """
    now_pins = shared_pins(repo, branch)
    if now_pins is None:
        return None, []
    changed = gh_json("api", f"repos/{repo}/commits?sha={branch}&path=.github/workflows&since={since[:19]}Z&per_page=1")
    if changed == []:
        return now_pins, []
    before = gh_json("api", f"repos/{repo}/commits?sha={branch}&until={since[:19]}Z&per_page=1")
    if changed is None or before is None:
        return None, []
    old_pins = shared_pins(repo, before[0]["sha"]) if before else {}
    if old_pins is None:  # the folder did not exist yet
        old_pins = {}
    return now_pins, [(f, w, sorted(old_pins.get((f, w), ())), sorted(refs))
                      for (f, w), refs in sorted(now_pins.items()) if refs != old_pins.get((f, w), set())]


def foreign_pins(results):
    """Flag pins to anything but a commit on the shared repo's main.

    GitHub serves a fork's commits under the parent's name, so a pin can look
    right and still point at code that was never merged there.
    """
    where = {}
    for r in results:
        for refs in (r["pins"] or {}).values():
            for ref in refs:
                where.setdefault(ref, []).append(r)
    for ref, rs in where.items():
        if not re.fullmatch(r"[0-9a-f]{40}", ref):
            sev, why = "High", "is not a full commit SHA"
        else:
            d = gh_json("api", f"repos/{SHARED}/compare/main...{ref}?per_page=1")
            status = d.get("status") if isinstance(d, dict) else None
            if status in ("identical", "behind"):
                continue
            sev, why = (("High", f"is not on its main ({status})") if status else
                        ("Medium", "could not be compared with its main; check it by hand"))
        for r in {x["repo"]: x for x in rs}.values():
            r["findings"].append((sev, f"`{SHARED}` pin `{ref[:12]}` {why}"))


def audit(repo, branch, since, now):
    r = {"repo": repo, "findings": []}

    def find(sev, text):
        r["findings"].append((sev, text))

    meta = file_text(repo, ".github/repo-metadata.yml")
    r["level"] = meta_field(meta, "automerge")
    r["deploys"] = meta_field(meta, "deploys-on-merge")
    variables = {v["name"]: v["value"] for v in gh_json("variable", "list", "--repo", repo, "--json", "name,value") or []}
    r["switch"] = variables.get("DEPENDABOT_AUTOMERGE") == "true"
    r["dispatch"] = variables.get("AUTOMERGE_DISPATCH", "").split()
    info = gh_json("api", f"repos/{repo}") or {}
    r["allow_auto_merge"] = bool(info.get("allow_auto_merge"))
    r["required"], r["strict"] = required_checks(repo, branch)
    wfs = {f["name"] for f in gh_json("api", f"repos/{repo}/contents/.github/workflows") or [] if isinstance(f, dict)}
    r["has_automerge_wf"] = "dependabot-automerge.yml" in wfs
    r["has_keep_wf"] = "dependabot-keep-current.yml" in wfs
    live = r["switch"] and r["level"] in ("tested", "scanned") and r["has_automerge_wf"]
    r["live"] = live

    # --- level vs settings ---
    if r["level"] is None:
        find("Low", "no `automerge:` level in repo-metadata.yml")
    elif r["level"] not in LEVELS:
        find("Medium", f"unknown level `{r['level']}`; the workflow treats it as manual")
    if r["level"] in ("tested", "scanned") and not r["switch"]:
        find("Low", f"declared `{r['level']}` but DEPENDABOT_AUTOMERGE is not true, so nothing auto-merges")
    if r["switch"] and r["level"] in (None, "manual"):
        find("Low", "DEPENDABOT_AUTOMERGE is true but the level is manual; remove the variable")
    if live:
        if not r["has_automerge_wf"]:
            find("Medium", "switched on but dependabot-automerge.yml is missing")
        if not r["required"]:
            find("Medium", "auto-merge is on but main requires no checks; the workflow refuses every PR")
        if not r["allow_auto_merge"]:
            find("Medium", "Allow auto-merge is off, so enabling auto-merge fails")
        if r["level"] == "tested" and r["required"] and all(SCAN_ONLY.search(c) for c in r["required"]):
            find("Medium", "level `tested` but every required check is a scan; nothing tests the code a bump touches")
        if r["strict"]:
            if not r["has_keep_wf"]:
                find("Medium", "strict branches without dependabot-keep-current.yml: every auto-merge stalls the rest of the queue")
            elif not r["dispatch"]:
                find("Medium", "AUTOMERGE_DISPATCH is empty: keep-current fails on every run")
            for wf in r["dispatch"]:
                t = file_text(repo, f".github/workflows/{wf}")
                if t is None:
                    find("Medium", f"AUTOMERGE_DISPATCH lists `{wf}`, which does not exist")
                elif "workflow_dispatch" not in t:
                    find("Medium", f"`{wf}` has no `workflow_dispatch:` trigger, so keep-current cannot re-run it")
        if r["deploys"] not in (None, "none"):
            find("Info", f"deploys-on-merge `{r['deploys']}`: auto-merges use GITHUB_TOKEN, which does not trigger push-to-main deploys")

    # --- merged in the window ---
    merged = gh_json("pr", "list", "--repo", repo, "--state", "merged", "--limit", "100",
                     "--search", f"author:app/dependabot merged:>={since[:10]}",
                     "--json", "number,title,mergedAt,mergedBy") or []
    r["auto_merged"] = [m for m in merged if (m.get("mergedBy") or {}).get("login") in ("app/github-actions", "github-actions")]
    r["hand_merged"] = [m for m in merged if m not in r["auto_merged"]]

    # --- open PRs ---
    prs = gh_json("pr", "list", "--repo", repo, "--author", "app/dependabot", "--state", "open", "--limit", "100",
                  "--json", "number,title,createdAt,mergeStateStatus,autoMergeRequest,headRefName,statusCheckRollup") or []
    r["stuck"], r["held"], r["unevaluated"], r["unreadable"] = [], [], [], []
    for p in prs:
        if p.get("autoMergeRequest"):
            p["reason"] = stuck_reason(p, now)
            if p["reason"]:
                r["stuck"].append(p)
            continue
        if not live:
            continue
        notice, readable = last_notice(repo, p["headRefName"])
        if not readable:
            r["unreadable"].append(p)
        elif notice and notice.startswith("Left for review"):
            p["reason"] = notice.split(":", 1)[1].strip()
            r["held"].append(p)
        else:
            p["reason"] = notice or "no auto-merge run yet: opened before the switch-on, or Dependabot has not updated it"
            r["unevaluated"].append(p)
    for p in r["stuck"]:
        find("Low", f"#{p['number']} is stuck: {p['reason']}")
    if r["unreadable"]:
        find("Medium", "could not read what the auto-merge workflow decided for "
             + ", ".join(f"#{p['number']}" for p in r["unreadable"]) + "; check them by hand")

    # --- shared workflow pins ---
    r["pins"], r["pin_moves"] = pin_moves(repo, branch, since)
    if r["pins"] is None and wfs:
        find("Medium", f"could not read the `{SHARED}` pins, so pin moves are not listed")

    # --- workflow health ---
    # Escalate only when the latest run failed: older failures followed by a
    # green run were fixed, and repeating them weekly is noise.
    r["automerge_failures"], am_red = wf_failures(repo, AUTOMERGE_WF, since) if r["has_automerge_wf"] else ([], False)
    r["keep_failures"], keep_red = wf_failures(repo, KEEP_WF, since) if r["has_keep_wf"] else ([], False)
    for name, fails, red, sev in ((KEEP_WF, r["keep_failures"], keep_red, "Medium"),
                                  (AUTOMERGE_WF, r["automerge_failures"], am_red, "Low")):
        if red:
            extra = "; the queue is stalled" if name == KEEP_WF else ""
            find(sev, f"`{name}`: latest run failed ({len(fails)} failures this window){extra}")
        elif fails:
            find("Info", f"`{name}` failed {len(fails)}× this window, but its latest run succeeded")
    return r


def repos_of(owner):
    rows = gh_json("repo", "list", owner, "--limit", "200", "--json", "nameWithOwner,isArchived,isFork,defaultBranchRef") or []
    return [(x["nameWithOwner"], (x.get("defaultBranchRef") or {}).get("name") or "main")
            for x in rows if not x["isArchived"] and not x["isFork"]]


def markdown(results, days):
    out = [f"### Dependabot auto-merge — last {days} days", "",
           "| Repo | Level | Live | Auto-merged | Merged by you | Held for you | Not yet evaluated | Stuck | Workflow failures |",
           "|---|---|---|---|---|---|---|---|---|"]
    for r in sorted(results, key=lambda x: (x["level"] or "~", x["repo"])):
        fails = len(r["automerge_failures"]) + len(r["keep_failures"])
        out.append(f"| `{r['repo'].split('/')[-1]}` | {r['level'] or '—'} | {'✅' if r['live'] else '—'} | "
                   f"{len(r['auto_merged'])} | {len(r['hand_merged'])} | {len(r['held'])} | {len(r['unevaluated'])} | "
                   f"{'⚠️ ' + str(len(r['stuck'])) if r['stuck'] else 0} | {'❌ ' + str(fails) if fails else 0} |")
    total = sum(len(r["auto_merged"]) for r in results)
    hand = sum(len(r["hand_merged"]) for r in results)
    out += ["", f"{total} Dependabot PRs auto-merged and {hand} merged by hand in the window."]

    held = [(r["repo"], p) for r in results for p in r["held"]]
    if held:
        out += ["", "**Held for you** (the policy declined these on purpose):"]
        out += [f"- `{repo.split('/')[-1]}` #{p['number']} {p['title'][:70]}: {p['reason']}" for repo, p in held]
    une = [(r["repo"], p) for r in results for p in r["unevaluated"]]
    if une:
        out += ["", "**Not yet evaluated** (a `@dependabot rebase` makes the policy decide):"]
        out += [f"- `{repo.split('/')[-1]}` #{p['number']} {p['title'][:70]}: {p['reason']}" for repo, p in une]
    stuck = [(r["repo"], p) for r in results for p in r["stuck"]]
    if stuck:
        out += ["", "**Stuck** (approved, but not merging):"]
        out += [f"- `{repo.split('/')[-1]}` #{p['number']} {p['title'][:70]}: {p['reason']}" for repo, p in stuck]
    moves = {}
    for r in results:
        for _file, _wf, old, new in r["pin_moves"]:
            for ref in set(new) - set(old):
                moves.setdefault(ref, set()).add(r["repo"].split("/")[-1])
    out += ["", f"**Shared workflow pins moved** to these `{SHARED}` commits (expect only ones you merged):"]
    rows = []
    for ref, rs in moves.items():
        c = (gh_json("api", f"repos/{SHARED}/commits/{ref}") or {}).get("commit") or {}
        date = ((c.get("committer") or {}).get("date") or "unknown date")[:10]
        rows.append((date, f"- `{ref[:7]}` ({date}, {(c.get('message') or 'unreadable').splitlines()[0][:80]}): {', '.join(sorted(rs))}"))
    out += [text for _, text in sorted(rows, reverse=True)] or ["- none"]
    finds = [(sev, r["repo"], t) for r in results for sev, t in r["findings"]]
    if finds:
        out += ["", "**Findings** (fold these into Section 2 at the stated severity):"]
        order = {"High": 0, "Medium": 1, "Low": 2, "Info": 3}
        out += [f"- {sev}: `{repo.split('/')[-1]}`: {t}" for sev, repo, t in sorted(finds, key=lambda f: (order[f[0]], f[1]))]
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("owners", nargs="+")
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    # The digest prints ✅ ⚠️ ❌; a Windows console defaults to cp1252 and cannot.
    sys.stdout.reconfigure(encoding="utf-8")
    now = datetime.now(timezone.utc)
    since = (now - timedelta(days=a.days)).isoformat()
    repos = [x for o in a.owners for x in repos_of(o)]
    with ThreadPoolExecutor(6) as ex:
        results = list(ex.map(lambda rb: audit(rb[0], rb[1], since, now), repos))
    foreign_pins(results)
    if a.json:
        for r in results:  # JSON has no tuple keys or sets
            r["pins"] = [{"file": f, "workflow": w, "refs": sorted(v)} for (f, w), v in (r["pins"] or {}).items()]
        json.dump(results, sys.stdout, indent=1, default=str)
    else:
        print(markdown(results, a.days))


if __name__ == "__main__":
    main()
