---
name: github-security-audit
description: Audit GitHub account and repositories for security misconfigurations, then fix findings interactively. Use when user asks to audit GitHub security, check repo security settings, harden GitHub account, review GitHub repos for vulnerabilities, or run a GitHub security check. Also use when user adds new repos and wants to bring them up to baseline.
---

# GitHub Security Audit

## Quick start

```bash
gh api user --jq '{login: .login, name: .name}'
gh repo list <owner> --limit 100 --json name,isPrivate,isArchived,isFork,isSecurityPolicyEnabled,defaultBranchRef,pushedAt,visibility,deleteBranchOnMerge,primaryLanguage
```

Skip archived repos and forks for most checks.

## Cost rule — always apply before fixing

**Before enabling any feature, state whether it's free or paid.** Never enable a paid feature without explicit user confirmation. See the [free vs paid table](REFERENCE.md#free-vs-paid) for the full breakdown. When in doubt: Dependabot, delete-on-merge, gitleaks, and Actions hardening are always free.

## Audit checklist

Run all checks per active non-fork repo. Run in parallel where possible.

### Identity & access (manual — ask user to verify)
- [ ] 2FA method is TOTP or a hardware key, not SMS — github.com/settings/security. **Quarterly, not weekly.** Record the date the owner confirms it in memory and only ask again when the last confirmation is more than ~90 days old; a weekly nag the owner has already answered trains them to skip the whole list.
- [ ] OAuth apps reviewed and unknown apps revoked — github.com/settings/applications
- [ ] Personal access tokens audited, unused ones revoked — github.com/settings/tokens
- [ ] SSH keys scoped to active machines only — github.com/settings/keys
- [ ] Collaborators reviewed, former contributors removed
- [ ] **Malware alerts on in every repo** — each repo's Settings → Advanced Security → Dependabot → *Malware alerts*. No REST, GraphQL or security-configuration field reads or writes it, so the audit cannot see it; a new repo (template included) starts with it off. **Quarterly, like 2FA:** record the date the owner confirms it in memory and ask again after ~90 days, or sooner for repos created since. Each run, re-read one repo's `security_and_analysis` for a new malware key and switch to an automated check if one appears. See [malware alerts](REFERENCE.md#malware-alerts-free-ui-only).

### Per-repo automated checks
- [ ] **Dependabot alerts** enabled (`gh api repos/<owner>/<repo>/vulnerability-alerts`)
- [ ] **Dependabot auto-fix** enabled (`gh api repos/<owner>/<repo>/automated-security-fixes`)
- [ ] **Open alerts, all states** — query `open` *and* `auto_dismissed`, never `open` alone, then probe the alert numbers above the highest one listed with direct GETs: the list endpoint has omitted an open alert under every filter. See [alert reality checks](REFERENCE.md#dependabot-alert-reality-checks).
- [ ] **Dependabot updater health** — check the run conclusions of the `Dependabot Updates` workflow. A failing updater invalidates the alert count.
- [ ] **Dependabot ecosystems** — compare declared `package-ecosystem` entries against the manifests present. Security updates fire without one; routine version updates do not.
- [ ] **Security updates grouped** — every `package-ecosystem` entry in `.github/dependabot.yml` has a group with `applies-to: security-updates`. Read it from the file, not the repo's *Grouped security updates* toggle, which no API exposes. Repos updated by Renovate (a `renovate.json` or similar) are exempt. See [grouped security updates](REFERENCE.md#grouped-security-updates-free-all-repos).
- [ ] **Secret scanning** — public repos: native (free); private repos: check for gitleaks workflow
- [ ] **Push protection** — public repos only on free plan (blocks secret commits natively)
- [ ] **Branch protection** — public repos: check rules; private repos: note Pro required
- [ ] **Signed commits** enforced on default branch (public repos only on free plan)
- [ ] **Actions default permissions** set to read-only
- [ ] **Action version pinning** — list `.github/workflows/` through the contents API and scan every file for `@tag` refs; the tree-API loop in older versions of this skill returned zero hits estate-wide while 14 unpinned refs existed. See [the scan](REFERENCE.md#check-for-unpinned-actions-in-workflows-free). Then confirm GitHub enforces it: `sha_pinning_required` is `true` in `gh api repos/<owner>/<repo>/actions/permissions`. Last, run `python scripts/check_action_pins.py <owner> [<owner>…]` (read-only) to catch pins that are not releases, which Dependabot silently never updates. See [release pins](REFERENCE.md#check-that-pinned-commits-are-releases-free).
- [ ] **Delete-branch-on-merge** enabled
- [ ] **SECURITY.md** — the repo has its own (root, `.github/` or `docs/`), or inherits the default from the owner's public `.github` repo. Either is ✅; mark an inherited one "inherited". Never add a copy to a repo that inherits one. See [the check](REFERENCE.md#add-securitymd-free-all-repos)
- [ ] **Private vulnerability reporting** — public repos only: `gh api repos/<owner>/<repo>/private-vulnerability-reporting --jq .enabled`. `false` is a finding, because the "Report a vulnerability" button that the shared SECURITY.md points to exists only while it is on. Private repos answer 404 and are not scored: mark them n/a. See [how to turn it on](REFERENCE.md#enable-private-vulnerability-reporting-free-public-repos).
- [ ] **CodeQL** analysis enabled (free for public repos)
- [ ] **Sensitive files** in public repos (scan git tree for `.env`, `.pem`, `.key`, credentials)
- [ ] **Visibility intent** — read `.github/repo-metadata.yml`; compare `visibility:` field against actual repo visibility; flag mismatches as a finding. If file is missing, note it and infer intent from README/description as a fallback. If user has explicitly confirmed visibility, treat as acknowledged.
- [ ] **Wiki off or declared** — read `has_wiki` from `gh api repos/<owner>/<repo>`. `false` passes. `true` passes only if `.github/repo-metadata.yml` has a top-level line `wiki: enabled`; otherwise it is a finding, and a commented-out or indented line does not count. `wiki: enabled` declared while the wiki is off is a finding too. The declaration decides because the API cannot tell an empty wiki from a used one, and a wiki publishes under the repo's name without pull requests or required checks. See [turn a wiki off](REFERENCE.md#turn-a-wiki-off-free-all-repos).
- [ ] **Caller shape** — every `security.yml` has a top-level `permissions: contents: read` block, no `secrets: inherit`, and `upload-sarif: false` on private repos. See [the caller shape](REFERENCE.md#add-the-securityyml-caller-free-all-repos).
- [ ] **Dependabot auto-merge** — run `python scripts/automerge_digest.py <owner> [<owner>…]` (read-only, `gh` only). It checks each repo's declared `automerge:` level (`tested` / `scanned` / `manual` in `repo-metadata.yml`) against its real settings: required checks, strict, Allow auto-merge, `DEPENDABOT_AUTOMERGE`, `AUTOMERGE_DISPATCH`, and the two workflows. It also lists what auto-merged, what the policy held for the owner, what it hasn't evaluated yet, what is stuck, and which shared-workflow pins moved. See [auto-merge](REFERENCE.md#dependabot-auto-merge).
- [ ] **Renovate** — run `python scripts/renovate_digest.py <owner> [<owner>…]` (read-only, `gh` only). In repos that Renovate updates, it lists only what needs a person: PRs with security fixes, PRs with failing checks, a full PR queue, problems on the dashboard, a Renovate run that failed or stopped, and actions Renovate does not track. Dependabot alerts do not cover container images, so "0 alerts" says little about these repos. See [Renovate](REFERENCE.md#renovate).
- [ ] **Paid Actions minutes** — private repos only: hosted runners are free on public ones. Look for shared scans on a hosted runner when the owner has a self-hosted one, a `dependabot-keep-current.yml` that reacts to every branch or runs more than daily, any schedule more often than daily, and CI that runs again after a merge the rules already forced to be up to date. The reverse is the serious one: a **public** repo with a self-hosted label in any workflow, or with `SECURITY_RUNNER` set to one. See [paid Actions minutes](REFERENCE.md#paid-actions-minutes).
- [ ] **Workflow run health** — a repo can have `security.yml` and still be scanning nothing. Check per trigger, not just the newest run, and when several repos fail the same trigger inside one window, check GitHub's incident feed before diagnosing the callers. See [workflow run health](REFERENCE.md#workflow-run-health).

#### Why workflow health needs its own check

Configuration presence is not coverage. Three failure modes hide from a normal glance, and all three have been found in this estate:

- **`startup_failure` is silent.** The workflow never starts, so there are no jobs, no logs, and no annotations — just a bare red X that reads like an infra blip. Most often caused by a reusable workflow requesting a permission the caller withheld: the caller's `permissions:` block is a hard ceiling, and GitHub rejects the mismatch before any job runs.
- **Schedule-gated jobs are invisible on PRs.** A job behind `if: github.event_name == 'schedule'` never runs on push or pull_request, so green PR checks can sit on top of a scheduled job that has failed every week for a month.
- **A `cancelled` job with zero steps is not a `startup_failure`.** The job existed and was waiting for a runner. Before scoring it, check whether a later schedule run scanned the same SHA green; if so the default branch is covered and it is Low at most.
- **Stale pins rot silently.** A caller pinned to an old SHA keeps running old logic, including bugs the shared workflow has since fixed. Pinning is still correct — but pins need a refresh cadence, and drifting pins fail in the opposite direction from `@main`.
- **A platform incident wears the `startup_failure` costume.** On 2026-11-09 five scheduled runs across five repos failed between 18:06 and 18:21 UTC with zero jobs and `gh run view` saying "likely failed because of a workflow file issue"; two more had a partial job list with every listed job green. No caller had changed. GitHub had a critical Actions incident from 18:12 to 18:59. Clustered failures on one trigger in one window are a reason to read `githubstatus.com/api/v2/incidents.json` before diffing a single permissions block. `gh run rerun` recovers Security runs; dynamic Dependabot runs cannot be retried and recover on their next schedule.

#### Why the alert count needs its own check

The same lesson one level down: a zero in the alerts list is not the same as nothing to find. Four mechanisms make it understate exposure, and all four have been hit here.

- **`state=open` hides `auto_dismissed`.** A high-severity `nanoid` advisory sat auto-dismissed for seven weeks behind a zero-length `state=open` response. The default auto-triage rule closes anything at `scope=development`, on the premise that dev dependencies never reach production — false for any bundled frontend, where the build output ships to users.
- **A failing updater stops alerts being *created*,** not just PRs being opened. One repo showed 8 open advisories while the true figure was 20; the other 12 appeared seconds after a merge finally gave the updater a clean rescan. A red updater is a reporting outage, not a patching delay.
- **Merging a Dependabot PR need not clear its advisory.** A second copy can sit at a hard pin elsewhere in the tree, so the count does not move. Confirm against the lockfile, not the merge.
- **Sequential lockfile merges can revert a landed fix,** silently, in seconds. Merge one at a time or require up-to-date branches.
- **The list endpoint can omit an open alert.** An open, medium, runtime `glob` alert on one repo was returned by a direct `GET /dependabot/alerts/175` and by the owner's digest email, but by no list query at all: not `state=open`, not `per_page=100`, not `package=glob`, not an unfiltered list that printed 174, 173, 172 and skipped 175. Two weekly reports counted that repo one short and concluded the updater was running a security job for a package with no alert. After the per-state counts, probe the numbers above the highest one listed with direct GETs.

### Stale / risky repos
- [ ] Old public repos with no apparent purpose (archive or make private)
- [ ] Public forks that are stale (archive)

## Reporting findings

Always use this exact three-section structure — do not deviate:

### Section 1 — Summary table (repo × check)

One row per active non-fork repo. Columns in this order:

| Repo | Visibility | Dependabot alerts | Auto-fix | Actions perms | Branch protection | Secret scanning | security.yml | Workflow health | SECURITY.md | Vulnerability reporting | repo-metadata.yml | Wiki | Delete-on-merge |

Use ✅ / ❌ / ⚠️ in each cell. Add a short inline note where context helps (e.g. "read-only", "native", "gitleaks", "n/a (Pro)", "mismatch"). Use footnotes (¹ ²) for exceptions that need more explanation. This table is the first thing the user sees.

**Dependabot alerts** is scored on `open` **plus** `auto_dismissed`, and only counts as ✅ when the updater's last run succeeded. Mark ⚠️ with the count where alerts are outstanding, and ❌ where the updater is failing — a zero taken from a red updater is not a zero.

**Workflow health** is scored on the last run of *each* trigger, not the newest run overall. Mark ❌ for `startup_failure` or a failing scheduled run, ⚠️ for a stale pin or a repo whose scheduled run has never fired, ✅ only when both push and schedule are green. Never let a green push run stand in for a scheduled one.

**Vulnerability reporting** is ✅ when on, ❌ when off, and "n/a (private)" on a private repo. **Wiki** is ✅ when it is off or "declared", ❌ when it is on without a declaration, and ⚠️ when it is declared but off. If the API gives no usable answer for either one, write "not scored".

After the table and its notes, paste the **auto-merge digest** the script prints: its table, then the *Held for you*, *Not yet evaluated*, *Stuck* and *Shared workflow pins moved* lists. Move its findings into Section 2 at the severity it gives them. *Held for you* is the owner's to-do list: say how many are waiting at the top of the report, not only in the digest.

Then paste the **Renovate digest** and move its findings into Section 2 at the severity it gives them. Raise a PR with security fixes to High if one of its advisories is high or critical and affects the version in use. Do not list routine bumps, and do not merge these PRs: merging an image update can deploy it.

### Section 2 — Findings by severity

After the table, list findings grouped under **High**, **Medium**, and **Low** headers. Each finding is a bullet with: what's wrong, which repos are affected, and one-line explanation of impact. Skip a severity group if there are no findings in it.

Severity definitions:
- **High** — Dependabot off, secrets hardcoded in public repo, 2FA method not confirmed at the quarterly check (never High in between), push protection off on public repo, `security.yml` failing at `startup_failure` (present but scanning nothing), an open or auto-dismissed high/critical advisory, a failing Dependabot updater (the alert count cannot be trusted while it is red), a public repo whose workflows can run on a self-hosted runner (a fork's pull request could run code on that machine)
- **Medium** — No branch protection on public repos, gitleaks missing on private repos, Actions permissions not read-only, unpinned action versions, an action pinned to a commit with no version tag, missing `security.yml` on repos that should have it, scheduled security run failing, caller pinned to a SHA with a known-fixed bug, auto-triage rule left on for a repo whose build output ships to users, no required status checks on a repo with CI, auto-merge switched on with no required checks, a `tested` repo whose required checks are all scans, `Dependabot keep current` whose latest run failed (the queue is stalled), a workflow in `AUTOMERGE_DISPATCH` without a `workflow_dispatch:` trigger
- **Low** — an action pin whose version label does not match its commit, auto-merge PR stuck (auto-merge on for over 36 hours), `Dependabot auto-merge` whose latest run failed, no `automerge:` level in `repo-metadata.yml`, a declared level with `DEPENDABOT_AUTOMERGE` not set, Delete-on-merge off, no SECURITY.md, private vulnerability reporting off on a public repo, a wiki that is on without `wiki: enabled` in `repo-metadata.yml`, `wiki: enabled` declared while the wiki is off, CodeQL not enabled, stale public repos, missing `repo-metadata.yml`, caller pin more than ~4 weeks behind the shared workflow, Dependabot ecosystems missing for manifests that are present (security updates still fire; routine bumps do not), an ecosystem entry with no `applies-to: security-updates` group (one PR per advisory instead of one per ecosystem), malware alerts not confirmed at the quarterly check, a private repo that spends hosted minutes it does not need to

Report a red Dependabot updater as its own finding, above the alerts it was supposed to raise. Like a broken `security.yml`, it reads as covered on every other check.

Report a broken workflow as its own finding with the failing step named, not as a footnote on the `security.yml` column. "Present but broken" is worse than absent, because it reads as covered on every other check.

### Section 3 — Proposed fixes table

One row per distinct fix. Columns: **Fix** | **Repos** | **Cost**. Only list free fixes unless the user has pre-approved paid ones. End with a one-line note: "Say the word and I'll batch-apply the free fixes (or a subset)."

Then add the account-level manual reminder (OAuth apps, PATs, SSH keys) as a brief bulleted list after the table. Include the 2FA method and the malware-alerts toggle only when their quarterly check is due, or, for malware alerts, when a repo was created since the last confirmation (name it); otherwise state the date each was last confirmed and when it is next due.

## Fixing findings

Offer to fix each finding. For every fix:
1. State whether it's free or requires a paid plan
2. Get confirmation before acting on anything paid
3. Apply free fixes in bulk where possible

See [REFERENCE.md](REFERENCE.md) for exact commands for every fix.

## Incremental audit (new repos only)

When user adds a new repo, check only that repo against the same checklist and apply the same fixes. Don't re-run the full audit unless asked.

A template copies files and not settings, so a new repo starts with the wiki on and private vulnerability reporting off, even when it was created from the template.

For a new private repo, run the [paid Actions minutes](REFERENCE.md#paid-actions-minutes) check before its first busy week, and ask whether it should use the owner's self-hosted runner for its scans. The runner has to serve the repo first.

Also check whether the new repo was created from `garymike/repo-template`. If not, it will be missing `.github/workflows/security.yml` — offer to add the caller workflow so it hooks into the reusable workflows in `garymike/security-workflows`. Use the [caller shape](REFERENCE.md#add-the-securityyml-caller-free-all-repos) in the reference: it must carry a top-level `permissions: contents: read` block, or the `iac-security` job it enables fails the file on its first run (Checkov `CKV2_GHA_1` fires on an absent block, not only on `write-all`).

## Scheduled routine

This skill should be run on a weekly schedule to catch:
- New repos not created from the template (missing `security.yml`)
- Drift in settings (Dependabot disabled, Actions permissions changed, etc.)
- Account-level items GHA cannot check (OAuth apps, PATs, SSH keys weekly; 2FA method quarterly)
- What Dependabot auto-merge did that week, and what it left for the owner (the digest)

The scheduled task (`weekly-github-security-audit`) simply invokes this skill — all logic lives here, not in the task prompt.

## Architecture reference

```
Prevention  →  garymike/repo-template (new repos start with security.yml pre-wired)
Enforcement →  garymike/security-workflows (reusable GHA — runs on every push/PR + weekly)
Detection   →  Claude weekly routine (cross-repo view, account-level, new repo detection)
```

See [garymike/security-workflows](https://github.com/garymike/security-workflows) for the reusable workflow source.
See [garymike/repo-template](https://github.com/garymike/repo-template) for the template all new repos should use.
