# GitHub Security Audit — Reference

## Free vs paid

| Feature | Free plan | Pro ($4/user/mo) | GHAS / Enterprise |
|---|---|---|---|
| Dependabot alerts | ✓ all repos | ✓ | ✓ |
| Dependabot auto-fix PRs | ✓ all repos | ✓ | ✓ |
| Dependabot malware alerts | ✓ all repos | ✓ | ✓ |
| Grouped security updates | ✓ all repos | ✓ | ✓ |
| Secret scanning (public repos) | ✓ | ✓ | ✓ |
| Secret scanning (private repos) | ✗ use gitleaks | ✗ | ✓ |
| Push protection (public repos) | ✓ | ✓ | ✓ |
| Push protection (private repos) | ✗ | ✗ | ✓ |
| CodeQL analysis (public repos) | ✓ | ✓ | ✓ |
| CodeQL analysis (private repos) | ✗ | ✗ | ✓ |
| Branch protection (public repos) | ✓ | ✓ | ✓ |
| Branch protection (private repos) | ✗ | ✓ | ✓ |
| Signed commits enforcement | ✓ public | ✓ | ✓ |
| Delete-branch-on-merge | ✓ all repos | ✓ | ✓ |
| GitHub Actions on hosted runners | ✓ public; private repos draw on a monthly included amount | ✓ larger amount | ✓ |
| SECURITY.md | ✓ all repos | ✓ | ✓ |
| Private vulnerability reporting | ✓ public repos | ✓ | ✓ |

**Never enable a paid feature without confirming with the user first.**

---

## Fix commands

### Dependabot alerts + auto-fix (free, all repos)

```bash
for repo in <repo1> <repo2>; do
  gh api repos/<owner>/$repo/vulnerability-alerts -X PUT
  gh api repos/<owner>/$repo/automated-security-fixes -X PUT
done
```

### Malware alerts (free, UI only)

Dependabot malware alerts flag a dependency that matches a malicious-package advisory in the GitHub Advisory Database (Composer, Go, Maven, npm, NuGet, pip, RubyGems, Rust). They are a separate toggle from Dependabot alerts, need alerts on first, and start **off**, a repo created from a template included.

There is no way to read or set the toggle from the API. Checked 2026-12-09: `security_and_analysis` on the repo has no malware key, an org's code security configuration has none either (and personal accounts have no configurations), and guessed endpoints such as `repos/<owner>/<repo>/malware-alerts` return 404. So:

- Ask the owner to switch it on per repo: Settings → Advanced Security → Dependabot → **Malware alerts**.
- Record the confirmation date in memory; it is a quarterly manual check, like 2FA.
- Each run, re-read `gh api repos/<owner>/<repo> --jq .security_and_analysis` on one repo and look for a new key. The day one appears, replace this manual step with a real check.

Malware alerts arrive as Dependabot alerts, so the existing alert-count checks cover them once the toggle is on.

### Grouped security updates (free, all repos)

Without grouping, Dependabot opens one security PR per advisory. Group them in `dependabot.yml`, one group per ecosystem entry:

```yaml
  - package-ecosystem: npm
    directory: /
    schedule:
      interval: weekly
    groups:
      security:
        applies-to: security-updates
        patterns: ["*"]
      # version-update groups follow; groups without applies-to cover version updates
```

Prefer this to the repo's **Grouped security updates** toggle (Settings → Advanced Security → Dependabot). The toggle cannot be read or set through any API, so the audit cannot verify it and a template cannot carry it; the file can be both. GitHub's own text on the toggle says to disable it and use `dependabot.yml` for advanced configuration.

Check:

```bash
gh api repos/<owner>/<repo>/contents/.github/dependabot.yml --jq .content | base64 -d   | python -c "import sys,re; y=sys.stdin.read(); print(len(re.findall(r'^\s*-\s*package-ecosystem:', y, re.M)), 'entries,', len(re.findall(r'applies-to:\s*security-updates', y)), 'security groups')"
```

Fewer security groups than entries is a Low finding. Skip repos that use Renovate (`renovate.json`, `.github/renovate.json`, `renovate.json5`, `.renovaterc`); Renovate groups its own PRs.

Trade-off to tell the owner: a grouped PR holds every fix for that ecosystem, so one bump that breaks the build holds back the rest. Closing the group PR makes Dependabot fall back to individual PRs.

### Delete-branch-on-merge (free, all repos)

```bash
gh api repos/<owner>/<repo> -X PATCH -f delete_branch_on_merge=true --jq '.delete_branch_on_merge'
```

### Actions default permissions — read-only (free, all repos)

Restricts all workflows to read-only by default. Individual workflows can still request write via `permissions:`.

```bash
gh api repos/<owner>/<repo>/actions/permissions/workflow -X PUT \
  -f default_workflow_permissions=read \
  -f can_approve_pull_request_reviews=false
```

Verify:
```bash
gh api repos/<owner>/<repo>/actions/permissions/workflow --jq '{default: .default_workflow_permissions, can_approve_prs: .can_approve_pull_request_reviews}'
```

### Check for unpinned actions in workflows (free)

Scan workflow files for `uses: owner/action@v1` style tags (unpinned). SHA-pinned looks like `uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683`.

List the workflow directory through the **contents API**, then read each file and keep every `uses:` whose ref is not a 40-character hex SHA:

```bash
for r in <owner>/<repo1> <owner>/<repo2>; do
  for f in $(gh api "repos/$r/contents/.github/workflows" --jq '.[]|select(.type=="file")|.name' 2>/dev/null); do
    gh api "repos/$r/contents/.github/workflows/$f" --jq '.content' 2>/dev/null | base64 -d 2>/dev/null \
      | grep -nE 'uses:\s*[A-Za-z0-9_.-]+/[A-Za-z0-9_./-]+@' | grep -vE '@[0-9a-f]{40}\b' \
      | sed "s|^|$r/.github/workflows/$f:|"
  done
done
```

Flag any `@v`, `@main`, `@master` or `@stable` references, including exact tags like `@v4.2.2`: a tag can be moved, a SHA cannot. Local `uses: ./...` paths are not refs and the pattern above skips them.

Do not list the files through the git trees API inside a `--jq` filter. An earlier version of this loop did (`git/trees/HEAD?recursive=1` with a `test("\\.ya?ml$")` filter) and returned **zero hits across 17 repos on two consecutive runs while 14 unpinned refs existed** on one of them; the first run was blamed on a jq escaping error, the second slipped through until a direct per-file grep caught it. Whatever the cause, the contents listing is one call per repo and has no escaping to get wrong.

### Check that pinned commits are releases (free)

A full-SHA pin can still be frozen or unreleased. Run:

```bash
python scripts/check_action_pins.py garymike 0-midi          # markdown for the report
python scripts/check_action_pins.py garymike 0-midi --json   # raw data
```

It is read-only, needs `gh` and `git`, and takes under a minute. It looks up every pinned commit among the action's tags:

- **Medium, no version tag:** Dependabot reads no version from the pin, so it either never proposes an update or follows the action's development branch. Pin the commit of the newest release and label it with the full version (`# v4.39.7`). Read what changed first, because the pin may be months behind.
- **Low, wrong label:** the comment names a different version than the commit. Correct the comment.
- **Info, follows a branch:** the comment names a branch, so it is on purpose. List it; do not report it as a finding.

Exit status 1 means something could not be read; the *Not checked* lines say what. Report those as unchecked, never as clean.

**Why:** eight repos sat on a July 2026 `github/codeql-action` commit until December. Its only tag was `codeql-bundle-v2.26.0`, so Dependabot's log gave that same commit as the latest version every week, and nothing failed or alerted. `rust-cache` in 0midi was labelled `# v2` while pinned to unreleased commits.

### Enable push protection (free on public repos)

```bash
gh api repos/<owner>/<repo> -X PATCH \
  -f "security_and_analysis[secret_scanning_push_protection][status]=enabled"
```

Note: returns 422 on private repos without GHAS — do not attempt on private repos.

### Enable CodeQL (free on public repos)

Commit `.github/workflows/codeql.yml`. Fill in each `<SHA> # vX.Y.Z` with the newest release first, because a tag such as `@v4` is a finding under the unpinned-actions check above:

```bash
git ls-remote --tags --sort=-v:refname https://github.com/<owner>/<action> 'v*.*.*' | head -3
```

Take the first line that is not a pre-release (`^{}` marks the commit behind an annotated tag). The pattern also skips CodeQL's `codeql-bundle-*` tags, which Dependabot cannot follow.

```yaml
name: CodeQL analysis

on:
  push:
    branches: [main]
  pull_request:
  schedule:
    - cron: '0 8 * * 1'

jobs:
  analyze:
    runs-on: ubuntu-latest
    permissions:
      security-events: write
      actions: read
      contents: read
    strategy:
      matrix:
        language: [javascript, python]  # adjust to repo languages
    steps:
      - uses: actions/checkout@<SHA> # vX.Y.Z
      - uses: github/codeql-action/init@<SHA> # vX.Y.Z
        with:
          languages: ${{ matrix.language }}
      - uses: github/codeql-action/autobuild@<SHA> # vX.Y.Z
      - uses: github/codeql-action/analyze@<SHA> # vX.Y.Z
```

Adjust the `language` matrix to match the repo's primary languages. The built-in set is `actions`, `cpp`, `csharp`, `go`, `java`, `javascript`, `python`, `ruby`, `rust`, `swift` — with `typescript` → `javascript`, `kotlin` → `java`, and `c`/`c++` → `cpp` as aliases.

**Check the repo's languages before adding this workflow.** `Shell`, `PowerShell`, `Bicep`, and `Dockerfile` are not CodeQL languages, and a matrix naming one analyses nothing. For an infra repo with no supported language, `actions` alone is still worth running — it inspects the workflow files for script injection, excessive permissions, and untrusted-input flows. Verify the current set against `github/codeql-action` → `src/languages/builtin.json` rather than trusting this list.

```bash
gh api repos/<owner>/<repo>/languages --jq 'keys|join(", ")'
```

### Gitleaks secret scanning (free — for private repos)

Skip this workflow in a repo that calls the shared `security.yml` below: its `scan` job already runs betterleaks, which gitleaks' author now works on instead. Gitleaks itself gets security fixes only.

Use `gitleaks-action` v3 or later. v2 needs Node 20, which GitHub removed from its runners in September 2026. Look up the SHAs as for CodeQL above.

When prompting user for fail-hard vs warn-only, present both options:

**Fail-hard (recommended)** — blocks the PR/push if secrets found:
```yaml
name: Secret scanning

on:
  push:
    branches: ["**"]
  pull_request:

jobs:
  gitleaks:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@<SHA> # vX.Y.Z
        with:
          fetch-depth: 0
      - uses: gitleaks/gitleaks-action@<SHA> # vX.Y.Z
        env:
          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
```

**Warn-only** — reports findings but does not block merges:
```yaml
name: Secret scanning

on:
  push:
    branches: ["**"]
  pull_request:

jobs:
  gitleaks:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@<SHA> # vX.Y.Z
        with:
          fetch-depth: 0
      - uses: gitleaks/gitleaks-action@<SHA> # vX.Y.Z
        continue-on-error: true
        env:
          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
```

Use the GitHub MCP `create_or_update_file` tool to push this without cloning. Push to all private repos in parallel.

### Branch protection (public repos — free)

```bash
gh api repos/<owner>/<repo>/branches/main/protection -X PUT \
  --input - <<'EOF'
{
  "required_status_checks": null,
  "enforce_admins": true,
  "required_pull_request_reviews": {
    "required_approving_review_count": 1,
    "dismiss_stale_reviews": true
  },
  "required_signatures": true,
  "restrictions": null
}
EOF
```

`required_signatures: true` enforces GPG/SSH signed commits. Note: returns 403 for private repos on Free plan — do not attempt.

Commits created through the **contents API are unsigned**, so on a repo requiring signatures they cannot be pushed to the protected branch. A side-branch PR does not rescue them either: GitHub signs the merge commit it writes, but the branch's own commits stay unsigned and the PR is refused with `the base branch policy prohibits the merge` — green checks or not. Use the GraphQL `createCommitOnBranch` mutation instead, which GitHub signs server-side. See [landing signed commits from automation](#landing-signed-commits-from-automation).

### Add the `security.yml` caller (free, all repos)

Every repo that should be scanned carries `.github/workflows/security.yml`, calling the reusable workflows in `garymike/security-workflows` at a pinned SHA. This is the shape that passes its own scanners:

```yaml
name: Security

on:
  push:
    branches: [main]
  pull_request:
  schedule:
    - cron: '0 8 * * 1'
  workflow_dispatch:

concurrency:
  group: ${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true

# Required, even though every job below sets its own. See the note after the block.
permissions:
  contents: read

jobs:
  scan:
    permissions:
      contents: read
      packages: read          # the callee pulls the pinned betterleaks image from GHCR
      pull-requests: read
    uses: garymike/security-workflows/.github/workflows/security-scan.yml@<SHA>

  gha-security:
    permissions:
      contents: read
      packages: read
    uses: garymike/security-workflows/.github/workflows/gha-security.yml@<SHA>

  sast:                       # drop if Semgrep has no language here (PowerShell, Bicep, README-only)
    permissions:
      contents: read
      packages: read
      security-events: write  # the callee declares this even when SARIF upload is off
    uses: garymike/security-workflows/.github/workflows/sast.yml@<SHA>
    with:
      upload-sarif: false     # private repos only: code scanning needs GHAS there

  iac-security:               # drop if the tree has no IaC
    permissions:
      contents: read
      packages: read
      security-events: write
    uses: garymike/security-workflows/.github/workflows/iac-security.yml@<SHA>
    with:
      upload-sarif: false     # private repos only

  audit:
    if: github.event_name == 'schedule' || github.event_name == 'workflow_dispatch'
    permissions:
      contents: read
    uses: garymike/security-workflows/.github/workflows/security-audit.yml@<SHA>
```

**The top-level `permissions:` block is not optional.** Checkov rule `CKV2_GHA_1` is titled *Ensure top-level permissions are not set to write-all*, but it fires when the block is **absent**, not only when it says `write-all`. An absent block means the repository default applies, and Checkov cannot see what that default is, so it fails the file. On 2026-10-12 all eleven callers generated without the block were flagged by the `iac-security` job they had just enabled ([garymike/repo-template#11](https://github.com/garymike/repo-template/pull/11) and ten siblings); a second commit adding the two lines turned every one green. The scanner proved itself on the PR that enabled it, which is the right order, but generating the block up front saves a round trip on every repo.

Keep the top-level block at `contents: read` and let each job raise its own permissions to exactly what its callee declares. The job-level block is the ceiling the callee sees; the top-level block is only the default for jobs that set nothing. Never add `secrets: inherit`; none of the callees need a secret. Pass `upload-sarif: false` on private repos, where code scanning needs GHAS and the upload step would fail; findings stay available as run artifacts.

**A value the `scan` job flags that is not a secret** goes in `.betterleaks-values` in that repo's root, as the SHA-256 of the value, one per line, with a comment saying why it is harmless. The job runs betterleaks 2.x, which does not read `.gitleaksignore`; only a repo on an older pin still uses that file. Never list a real credential: rotate it.

### Add SECURITY.md (free, all repos)

**Check for an account default first.** GitHub shows a repo's own policy (root, `.github/` or `docs/`). When the repo has none, it shows the default from the owner's **public** `.github` repo, on public and private repos alike. A repo that inherits one has a policy: score it ✅ "inherited" and do not add a file. Adding one back puts a copy where a single shared policy was the point.

```bash
gh api repos/<owner>/.github --jq '.visibility'                         # must be "public"; a 404 means no default
gh api repos/<owner>/.github/contents/SECURITY.md --jq '.path'          # also try .github/SECURITY.md and docs/SECURITY.md
```

The default covers every repo the owner has, so one file fixes this finding everywhere. Prefer it when several repos lack a policy. A repo keeps its own file when it says something the shared one cannot: supported versions, a threat model, or a different way to report. Repos in another organization do not inherit from a personal account's `.github`.

A shared policy cannot link to one repo, so word the report route generically:

```markdown
# Security Policy

## Reporting a vulnerability

Please do not open a public issue for security vulnerabilities.

Open the Security tab of the affected repository and choose "Report a vulnerability".
If that option is not available, contact @<owner> directly.
```

Minimal template for a repo that needs its own, committed at `SECURITY.md` in the repo root:

```markdown
# Security Policy

## Reporting a vulnerability

Please do not open a public issue for security vulnerabilities.

Use GitHub's private vulnerability reporting:
https://github.com/<owner>/<repo>/security/advisories/new

We will acknowledge receipt within 48 hours and aim to resolve critical issues within 14 days.
```

### Enable private vulnerability reporting (free, public repos)

```bash
gh api repos/<owner>/<repo>/private-vulnerability-reporting --jq '.enabled'   # private repos answer 404: n/a
gh api repos/<owner>/<repo>/private-vulnerability-reporting -X PUT
```

### Turn a wiki off (free, all repos)

```bash
gh api repos/<owner>/<repo> --jq '.has_wiki'
git ls-remote https://github.com/<owner>/<repo>.wiki.git HEAD   # a commit: it has pages; "not found": it is empty
gh repo edit <owner>/<repo> --enable-wiki=false
```

If it has pages, ask the owner before turning it off. A wiki in use stays on and is declared instead, with a top-level line `wiki: enabled` in `.github/repo-metadata.yml`. Turning a wiki off hides its pages without deleting them; they come back when it is turned on again.

### Scan for sensitive files in public repos

```bash
gh api repos/<owner>/<repo>/git/trees/main?recursive=1 \
  --jq '[.tree[] | select(.path | test("[.](env|pem|key|crt|p12|pfx)$")) | .path]'
```

Inspect any matches before flagging — `.env.example` is fine, `.env` is not. Source files whose names merely contain `credential` are usually legitimate code, not secrets; open them before reporting.

### Archive a stale repo

```bash
gh api repos/<owner>/<repo> -X PATCH -f archived=true
```

### Delete a repo (requires delete_repo scope)

```bash
gh auth refresh -h github.com -s delete_repo   # one-time scope grant
gh repo delete <owner>/<repo> --yes
```

---

## Workflow run health

A repo can have `security.yml` and still scan nothing. Check the last run of **each trigger**, not the newest run overall.

### 0. Rule out a platform incident first

When several repos fail the **same trigger inside one window**, do not start by diffing caller permissions. Read GitHub's incident feed for that day:

```bash
curl -s https://www.githubstatus.com/api/v2/incidents.json | python -I -c '
import json,sys
for i in json.load(sys.stdin)["incidents"]:
    if i["created_at"][:10] in ("<YYYY-MM-DD>",):
        print(i["created_at"], i["impact"], i["name"])
        for u in i["incident_updates"][:4]: print("   ", u["created_at"][:16], u["status"], (u["body"] or "")[:160])'
```

Observed 2026-11-09: five scheduled `Security` runs across five repos and two `Dependabot Updates` runs all started between 18:06 and 18:21 UTC. Three Security runs had **zero jobs** and `gh run view` said "This run likely failed because of a workflow file issue"; two had a partial job list with every listed job green and the `scan` job never materialised. `referenced_workflows` on every run resolved to the pinned SHAs and no caller had changed since its last green run. The feed showed "Incident with Actions and Checks API", impact `critical`, 18:12 to 18:59. That is the same shape as a real `startup_failure` (callee permission mismatch, invalid workflow file), and the only thing that tells them apart is the clustering plus the feed.

If it matches: `gh run rerun <RUN_ID>` the Security runs (it works unattended; score the health column from attempt 2), and note that dynamic `Dependabot Updates` runs answer `This workflow run cannot be retried`; they recover on their next schedule, or sooner on any commit that touches the ecosystem's manifest. Report the cause as the incident, not the caller, and keep the per-trigger table honest about which runs were reruns.

### 1. Per-trigger status

```bash
for r in <owner>/<repo1> <owner>/<repo2>; do
  echo "$r"
  echo "  push:     $(gh run list --repo $r --workflow Security --event push     --limit 1 --json conclusion --jq '.[0].conclusion // "none"')"
  echo "  schedule: $(gh run list --repo $r --workflow Security --event schedule --limit 1 --json conclusion --jq '.[0].conclusion // "none"')"
done
```

A green `push` next to a failing `schedule` is the signal to chase — the `audit` job is gated on `if: github.event_name == 'schedule' || github.event_name == 'workflow_dispatch'`, so it never runs on push or PR.

`schedule: none` on a repo that has had `security.yml` for over a week usually means the default branch is wrong: scheduled runs resolve against the default branch, so a workflow living only on `main` never fires if the default branch points elsewhere.

### 2. Diagnose a `startup_failure`

There are no logs, no jobs, and no annotations, so nothing is retrievable through the usual routes. Diagnose by inspection:

```bash
# Does the pinned reusable workflow request a permission the caller withheld?
gh api "repos/<owner>/security-workflows/contents/.github/workflows/security-scan.yml?ref=<PINNED_SHA>" \
  --jq '.content' | base64 -d | sed -n '/^jobs:/,/steps:/p'
```

Compare the reusable workflow's job-level `permissions:` against the caller's. Every permission the callee requests must also appear in the caller — the caller's block is a hard ceiling, and any gap is rejected before a job starts. `packages: read` is the usual culprit, added when a workflow starts pulling an image from GHCR.

### 3. Tell a `cancelled` job with zero steps from a `startup_failure`

A push run whose `scan` job shows `cancelled` with **no steps** looks like a startup failure at a glance: red, no logs. It is not one. A `startup_failure` has no jobs at all; a cancelled job exists and was waiting for a runner when something killed it. The run-level conclusion from step 1 reads `failure` in this case, not `cancelled`, so the shape only shows at the job level:

```bash
gh api repos/<owner>/<repo>/actions/runs/<RUN_ID>/jobs \
  --jq '.jobs[]|{name, conclusion, steps: (.steps|length)}'
```

Then, before reporting it, check whether a later `schedule` run scanned the same SHA green. Scheduled runs resolve against the default branch, so if the cancelled push was to `main`, the next Monday's run covers exactly that commit:

```bash
SHA=$(gh run view <RUN_ID> --repo <owner>/<repo> --json headSha --jq .headSha)
gh run list --repo <owner>/<repo> --workflow Security --event schedule --limit 5 \
  --json headSha,conclusion,createdAt \
  --jq ".[]|select(.headSha==\"$SHA\")|\"\(.createdAt) \(.conclusion)\""
```

If that returns a `success`, the default branch is covered and the cancellation is Low at most. Observed on OpenShows: the 2026-10-05 push run was cancelled with zero steps fifteen minutes after start, and the 2026-10-12 schedule run scanned the same SHA green, so the repo's health column scored ⚠️ with a footnote rather than ❌. If no later run covers the SHA, treat it as a gap and re-run the workflow with `gh run rerun <RUN_ID>`, or dispatch it.

Two causes, told apart by the step count and by what else happened on the ref. The caller sets `cancel-in-progress: true`, so a push superseded by another push to the same ref is cancelled by design: the job has steps, the run-level conclusion reads `cancelled`, and the newer run is the one to score. A job cancelled with **zero** steps, a run-level `failure`, and no successor run on the ref points at runner availability, not at the workflow; if it recurs, that is where to look.

### 4. Diagnose a failing job step

```bash
JID=$(gh api repos/<owner>/<repo>/actions/runs/<RUN_ID>/jobs \
  --jq '.jobs[]|select(.conclusion=="failure")|.id')
gh api repos/<owner>/<repo>/actions/jobs/$JID/logs --allow-escape-sequences \
  | sed 's/\x1b\[[0-9;]*m//g' | tail -40
```

Without `--allow-escape-sequences` the call errors out; without the `sed` the output is unreadable.

### 5. Compare pins across callers

```bash
for r in <repo list>; do
  c=$(gh api repos/$r/contents/.github/workflows/security.yml --jq '.content' 2>/dev/null | base64 -d 2>/dev/null)
  [ -z "$c" ] && { echo "$r | NO security.yml"; continue; }
  echo "$r | top-perms=$(echo "$c" | grep -cE '^permissions:') | packages:read=$(echo "$c" | grep -c 'packages: read') | ref=$(echo "$c" | grep -oE 'security-scan\.yml@[^ ]+' | head -1 | sed 's/.*@//' | cut -c1-12)"
done
```

`top-perms=0` means the caller has no top-level `permissions:` block and will fail `CKV2_GHA_1` the moment `iac-security` runs on it. Fix it in the same PR as any pin refresh.

Then check whether an old pin predates a known fix in the shared workflow:

```bash
gh api "repos/<owner>/security-workflows/contents/.github/workflows/security-audit.yml?ref=<SHA>" \
  --jq '.content' | base64 -d | grep -m1 'PERMS=\$('
```

An advisory step that captures command output must use `|| true` — under `bash -e`, a failed command inside `VAR=$(...)` aborts the job even when the step only meant to emit a `::warning::`.

---

## Landing signed commits from automation

A branch requiring signed commits rejects anything `git commit` produces inside Actions, because `GITHUB_TOKEN` is not a signing key. This is not a one-off to force through: a weekly job that pushes a branch produces an unmergeable branch *every week*, which trains whoever is on the other end to treat `--admin` as routine in the repo that guards everything else.

GitHub's GraphQL `createCommitOnBranch` signs server-side. Same token, same `contents: write`, no bot signing key to store or rotate, and the result comes back `Verified` and mergeable with no bypass.

The branch must already exist and `expectedHeadOid` must match its current tip, so reset the ref first to replicate a force-push:

```bash
gh api repos/<owner>/<repo>/git/refs/heads/<branch> -X PATCH -f sha=$BASE -F force=true
```

Then commit:

```bash
gh api graphql --input payload.json --jq '.data.createCommitOnBranch.commit.signature'
```

`payload.json` holds the query plus `variables.input` with `branch` (`repositoryNameWithOwner` + `branchName`), `expectedHeadOid`, `message` (`headline` + `body`), and `fileChanges.additions[]` as `{path, contents}` with contents base64-encoded. Deletions go in `fileChanges.deletions[]` as `{path}`. The mutation body:

```graphql
mutation($input: CreateCommitOnBranchInput!) {
  createCommitOnBranch(input: $input) { commit { oid signature { isValid state } } }
}
```

### Without jq

The `--jq` flag above is `gh`'s built-in filter and works everywhere, but building `payload.json` is usually shown with `jq`, and Git Bash on Windows ships without it. Build the payload in Python instead, which is on every machine `gh` is, and feed it to `gh api graphql --input -` on stdin:

```python
import base64, json, subprocess, sys

repo, branch, head, headline, *paths = sys.argv[1:]   # owner/name  branch  expectedHeadOid  "message"  file...

additions = [
    {"path": p, "contents": base64.b64encode(open(p, "rb").read()).decode()}
    for p in paths
]
payload = {
    "query": """
      mutation($input: CreateCommitOnBranchInput!) {
        createCommitOnBranch(input: $input) { commit { oid signature { isValid state } } }
      }""",
    "variables": {"input": {
        "branch": {"repositoryNameWithOwner": repo, "branchName": branch},
        "expectedHeadOid": head,
        "message": {"headline": headline},
        "fileChanges": {"additions": additions},   # add "deletions": [{"path": ...}] as needed
    }},
}

out = subprocess.run(["gh", "api", "graphql", "--input", "-"],
                     input=json.dumps(payload), text=True, stdout=subprocess.PIPE, check=True)
commit = json.loads(out.stdout)["data"]["createCommitOnBranch"]["commit"]
if commit["signature"]["state"] != "VALID":
    sys.exit(f"commit {commit['oid']} is not signed: {commit['signature']}")
print(commit["oid"])
```

```bash
python sign-commit.py <owner>/<repo> <branch> "$(gh api repos/<owner>/<repo>/git/ref/heads/<branch> --jq .object.sha)" \
  "ci: restore the dropped scanner jobs" .github/workflows/security.yml SECURITY.md
```

`path` is the path inside the repo, and the file is read from the same relative path on disk, so run it from the checkout root. `gh` exits non-zero on a GraphQL error and `check=True` surfaces it. The script reads working-copy bytes, so the `core.autocrlf` gotcha below applies: on a Windows checkout, normalise to the blob's line endings before committing, or the commit rewrites every line.

**Always assert the result.** Require `signature.state == "VALID"` and fail otherwise. An unsigned commit cannot merge, and the failure stays invisible until someone tries weeks later.

To prove two branches carry identical content, compare `.commit.tree.sha` — the commit SHAs differ, a three-dot compare still lists every file, but matching trees are conclusive.

## Dependabot alert reality checks

The alert list is the least trustworthy part of a Dependabot setup. Five mechanisms make it understate exposure, and all five have been hit in this estate. **Never report a repo clean on a single `state=open` query, and never on the list endpoint alone.**

### 1. `state=open` is not the whole picture

Alerts live in four states: `open`, `fixed`, `dismissed`, `auto_dismissed`. A `state=open` query returns zero while `auto_dismissed` holds real, unpatched, high-severity advisories — and the default GitHub alerts view hides them too.

```bash
for st in open auto_dismissed dismissed; do
  echo "  $st => $(gh api "repos/<owner>/<repo>/dependabot/alerts?state=$st&per_page=100" --jq 'length')"
done
```

Treat `dismissed` as a deliberate human decision and leave it alone (read `dismissed_reason`). Treat `auto_dismissed` as a finding until proven otherwise.

### 2. The auto-triage rule's premise is wrong for bundled frontends

GitHub's default auto-triage rule, *dismiss low impact issues for development dependencies*, closes anything at `scope=development`. Its premise is that a dev dependency never reaches production. **That is false for any bundled frontend.** In a SvelteKit, Next.js, Vite or Tauri project the build output ships to users, and the packages that produced it contribute runtime code to that bundle. npm's `devDependency` means build-time *installation*, not absence from the shipped artifact.

A **high**-severity `nanoid` advisory sat auto-dismissed for seven weeks in a SvelteKit + Tauri desktop app on `adapter-static`, alongside `@sveltejs/kit` and `devalue` — the last being SvelteKit's serialization library, which executes in the webview at runtime.

Read `.dependency.scope` on each auto-dismissed alert, then judge against the project's shape rather than the label. There is **no REST API** for auto-triage rules: disabling one is a manual change under Settings → Advanced Security → Dependabot alerts → auto-triage rules, so hand it to the user. Check it per repo — turning it off on one leaves the rest armed.

### 3. A failing updater suppresses alert *creation*

The worst of the four, because the list stays authoritative-looking while it lies. `Dependabot Updates` failing does not merely stop PRs being opened — it stops alerts being created. A single advisory the resolver cannot compute exits the run non-zero and starves the whole cycle.

Observed: a repo displayed **8** open advisories all day. The moment one merge gave the updater a clean rescan, **12 more appeared within seconds**, including a critical. True exposure was 20. That updater had been failing 15 of its last 30 runs for a month.

```bash
gh run list --repo <owner>/<repo> --workflow "Dependabot Updates" --limit 30 \
  --json conclusion --jq '[.[]|.conclusion]|group_by(.)|map("\(.[0]):\(length)")|join("  ")'
```

**A red updater invalidates the alert count.** Report it as a finding in its own right, and never record a repo clean on a count taken while its last updater run failed.

### 4. Merging the PR is not the same as clearing the advisory

A second copy of the package can sit elsewhere in the tree at a hard pin. `mailparser@3.9.23` pins `nodemailer` at exactly `10.0.1` — no caret — so bumping the declared `nodemailer` to 10.0.9 left the transitive copy inside both advisory ranges, and the alert count did not move at all.

Verify by reading the lockfile for resolved versions rather than trusting the merge:

```bash
gh api "repos/<owner>/<repo>/contents/pnpm-lock.yaml" --jq '.content' | base64 -d \
  | grep -E "^  (<pkg1>|<pkg2>)@"
```

### Fixing what Dependabot cannot

**Read the repo's own documented procedure first.** One monorepo records in `pnpm-workspace.yaml` that `pnpm.overrides` is inert in its build and that two historical pins were silently dead because of it. The working fix there is to update the **parent** package until the patched version resolves — which is also the general shape for a transitive advisory.

```bash
pnpm -r update <transitive-pkg> --lockfile-only                # parent's range already allows the fix
pnpm -C <workspace-pkg> update <parent-pkg> --lockfile-only    # parent pins it hard
npm update <pkg> --package-lock-only                           # npm equivalent
```

Check the parent's declared range before accepting that a fix is unreachable. Dependabot reported `security_update_not_possible` for undici with `latest-resolvable-version: 7.29.0` against a 7.29.1 floor; undici arrived only via `jsdom@29.1.1`, which declares `^7.25.0` and permits it. The diagnosis was simply wrong, and a plain re-resolution fixed it.

### Sequential lockfile merges can silently revert a fix

Several Dependabot PRs touching one lockfile were each generated against an older base. Merging them in quick succession lets a textual auto-merge overwrite a landed fix.

Observed: three npm PRs squash-merged within 14 seconds. The first reverted `adm-zip` to a vulnerable version, five alerts opened, and the later merges happened to restore it — the whole window lasting nine seconds and leaving only a stale notification email. Had the order differed, the revert would have stuck behind a green dashboard.

Merge one at a time and let Dependabot rebase between, or set `required_status_checks.strict=true` so a stale branch must update first. After any such sequence, re-read the lockfile for the expected versions **and** re-query the alerts — the window can open and close in seconds.

### 5. The list endpoint can omit an open alert

`GET /repos/{o}/{r}/dependabot/alerts` is not guaranteed to return every alert that `GET /repos/{o}/{r}/dependabot/alerts/{n}` does. On `OpenShows`, alert #175 (open, medium, `runtime`, transitive `glob`, GHSA-3g3m-2fjr-6pw4, created 2026-11-02) came back from a direct GET and appeared in the owner's weekly digest email, while **no list query returned it**: `?state=open`, `&per_page=100`, `&ecosystem=npm`, `&package=glob`, `&scope=runtime`, `&manifest=pnpm-lock.yaml`, `&severity=medium`, `&sort=created`, and an unfiltered `?per_page=100` that printed 174, 173, 172 … and skipped 175. The 11-02 and 11-10 reports both counted the repo one alert short because of it, and both wrote "the updater runs a `glob` security job but no alert exists", which was exactly backwards.

After the per-state counts, take the highest alert number seen across all states and probe above it (and into any gap in the numbering below it):

```bash
MAX=$(gh api "repos/<owner>/<repo>/dependabot/alerts?state=open,fixed,dismissed,auto_dismissed&per_page=100&sort=created&direction=desc" --jq '[.[].number]|max // 0')
for n in $(seq $((MAX+1)) $((MAX+5))); do
  gh api "repos/<owner>/<repo>/dependabot/alerts/$n" --jq '"#\(.number) \(.state) \(.security_advisory.severity) \(.dependency.package.name) \(.dependency.scope)"' 2>/dev/null \
    || echo "#$n: $(gh api "repos/<owner>/<repo>/dependabot/alerts/$n" 2>&1 | grep -oE 'withdrawn|No alert found' || echo other)"
done
```

`200` is a hidden alert to score, `410 withdrawn` is an advisory GitHub pulled back (not exposure), `404 No alert found` is past the end. Cross-check against the `Dependabot Updates` run titles too: `npm_and_yarn in /. for glob` with no listed `glob` alert means a hidden one, not an orphan job. Note that `page=` is rejected by this endpoint (`Pagination using the page parameter is not supported`); use `per_page` with `before`/`after` cursors if a state really has more than 100.

### Security updates run without a declared ecosystem; version updates do not

A `dependabot.yml` listing only `github-actions` still receives security PRs for npm or pip, because security updates need no ecosystem entry. Routine version updates do. The effect is that application dependencies never move until an advisory forces them, so every bump arrives as an emergency. Compare declared ecosystems against the manifests actually present and flag the gap.

---

## Paid Actions minutes

Hosted runners are free on public repos. On a private repo every job is rounded up to a whole minute and draws on the plan's included amount, then on the budget. Self-hosted minutes were free when this was written (December 2026); GitHub has postponed a charge for them, so check the current pricing page. Small jobs add up: in one account, four or five short scan jobs per PR across a dozen private repos were about half of a month's spend.

List what to look at, for each private repo (read-only):

```bash
r=<owner>/<repo>
gh variable list --repo "$r" | grep -E 'SECURITY_RUNNER|DEPENDABOT_AUTOMERGE'
for f in $(gh api "repos/$r/contents/.github/workflows" --jq '.[].name'); do
  gh api "repos/$r/contents/.github/workflows/$f" -H 'Accept: application/vnd.github.raw' |
    grep -nE 'runs-on:|runner:|cron:|uses: garymike/security-workflows|workflow_run.head_branch' | sed "s|^|$f:|"
done
```

| Look for | Fix | Trade-off |
|---|---|---|
| Shared scans that end up on a hosted runner (no `runner:` line, or it falls back to `ubuntu-latest` and `SECURITY_RUNNER` is not set) while the owner has a disposable self-hosted runner. A fallback to a self-hosted label is fine | Let the runner serve the repo first, then set `SECURITY_RUNNER` to its label (older callers need `runner: ${{ vars.SECURITY_RUNNER \|\| 'ubuntu-latest' }}` on each scan job) | Scans wait while the runner is down, and block merges where they are required |
| `dependabot-keep-current.yml` with no `workflow_run.head_branch` test, or a cron more than once a day | Copy the current caller from `repo-template` | A Dependabot PR left behind by another merge can wait a day |
| Any other schedule more than once a day | Ask the owner what it protects before slowing it | Slower detection |
| CI on `push: main` where a ruleset requires an up-to-date PR and nobody can bypass it | Limit the push trigger to the lockfile and the workflow file, which keeps the dependency cache | None while the rule holds |

A workflow that holds credentials or a write token (Renovate, keep-current, releases) stays on hosted runners.

**Never point a public repo at a self-hosted runner**, and never set `SECURITY_RUNNER` there: a fork's pull request could run code on that machine. When a private repo is about to go public, delete the variable, or put `ubuntu-latest` back, first.

For real figures, ask the owner for GitHub's **Billing and licensing > Usage** page, grouped by repository. To estimate from the API, take each job's `started_at` and `completed_at`, round up to a minute, skip jobs with `conclusion: skipped`, and count only jobs whose `runner_group_name` is `GitHub Actions`. Don't use `/actions/runs/<id>/timing`: it returned zero for billed runs (December 2026).

---

## Dependabot auto-merge

Since 2026-12-19, Dependabot PRs auto-merge in most repos, gated by required checks. Two reusable workflows in `garymike/security-workflows` do it. Each switched-on repo carries only short callers pinned to a SHA (`repo-template` has them), so a logic change is one PR there plus a pin bump in each caller. A pin bump that needs a new permission must change the caller's `permissions:` in the same PR, or the workflow will not start:

- **`dependabot-automerge.yml`** runs on each Dependabot PR. It reads the repo's level from `automerge:` in `.github/repo-metadata.yml` at the base commit, so a PR cannot raise its own level. It then turns on GitHub auto-merge for what that level allows, and GitHub merges once every required check passes.

  | Level | Auto-merges | Use when the required checks… |
  |---|---|---|
  | `tested` | minor/patch in every ecosystem, Actions, security updates at any size | run the code (tests, type check, build) |
  | `scanned` | Actions (minor/patch) and minor/patch security updates | are scans only |
  | `manual` | nothing (also the default) | — |

  Majors wait for a person, except in the grouped security updates of a `tested` repo, and **below 1.0 a minor bump counts as a major**: Dependabot labels `windows` 0.58 → 0.62 as minor, but Cargo and npm treat it as breaking. The `garymike/security-workflows` pins always go through; Dependabot labels them `semver-major` because a branch ref has no version. The job refuses to act, and fails visibly, when the base branch requires no checks, because `gh pr merge --auto` there merges at once.

  Actions updates have one more rule, the **release-workflow hold**: an update that changes a workflow able to reach a secret or to publish or sign is left for the owner, so a compromised action cannot reach a signing key or publish token unreviewed. This is deliberate; report it under *Held for you*, not as a fault.
- **`dependabot-keep-current.yml`** keeps strict queues moving. Every auto-merge leaves the other open PRs `BEHIND`, and neither Dependabot nor GitHub updates them. Merge queues would, but they are organisation-only. So this job updates the oldest auto-merge PR that is behind, one at a time, dispatches the workflows in `AUTOMERGE_DISPATCH`, waits for them, and posts each required check's result as a commit status. The caller must grant `statuses: write`.

**To pause it**, open an issue labelled `automerge-freeze` in the repo. While one is open, no Dependabot PR gets auto-merge, and keep-current switches it off on the PRs that already had it. Closing the issue re-arms it for PRs evaluated from then on; a PR that was switched off needs `@dependabot rebase`. Nothing reverts a bad merge automatically, because Dependabot would propose the same version again and it would merge again. Roll back by hand and comment `@dependabot ignore this patch version` (or minor) on the update. An open freeze issue explains a queue that is not moving, so check for one before reporting a stall.

Per-repo setup:

- `main` requires checks, through a ruleset or classic protection.
- *Allow auto-merge* is on.
- `DEPENDABOT_AUTOMERGE=true`.
- If strict, `AUTOMERGE_DISPATCH` lists every workflow file that provides a required check, and each of those files has a `workflow_dispatch:` trigger.

### The digest

```bash
python scripts/automerge_digest.py garymike 0-midi            # markdown for the report
python scripts/automerge_digest.py garymike --days 7 --json   # raw data
```

It is read-only and needs only `gh` (variables and branch protection need admin read). For each repo it reports the level, whether auto-merge is live, and what merged in the window, split between `github-actions` and a person. Open Dependabot PRs fall into three groups:

- **Held for you:** the workflow declined to auto-merge it, and the reason it logged is quoted. These are the owner's to-do list. They merge normally once their checks pass and the branch is up to date. Nothing needs bypassing. Use the PR's *Update branch* button, or `PUT /pulls/N/update-branch`.
- **Not yet evaluated:** opened before the repo was switched on, or never updated since. `@dependabot rebase` makes the policy decide. Dependabot can take an hour or more to act on it.
- **Stuck:** auto-merge has been on for more than 36 hours without merging (keep-current's backstop runs once a day, and GitHub can start a schedule many hours late). The reason names the failing checks, or says that a required check has not reported.

If the script cannot read what the workflow decided, it says so as a **Medium** finding rather than guessing. gh 2.108 refuses to print job logs, which carry colour codes, without `--allow-escape-sequences`; before that was handled, every held PR was listed as not yet evaluated.

Workflow failures are escalated only when the latest run failed; older failures followed by a green run are shown as information.

It also lists every `garymike/security-workflows` pin that moved in the window. Those bumps skip the size rules, the release hold and Dependabot's cooldown (a branch-ref pin has no release date to wait on: one moved ten hours after its commit), and they run with write tokens, so this list is where a person sees them: every new SHA should be a version the owner merged there. It compares the workflow files at both ends of the window, so a direct push shows up as well as a PR. A pin to a commit that is not on that repo's `main` is **High**: GitHub serves a fork's commits under the parent's name, so such a pin can look right and run code nobody merged.

### Require SHA pinning (free, all repos)

A scan reports an unpinned action after the fact. This setting makes GitHub refuse to run it, including actions nested inside other actions:

```bash
gh api -X PUT repos/<owner>/<repo>/actions/permissions -F enabled=true -f allowed_actions=all -F sha_pinning_required=true
gh api repos/<owner>/<repo>/actions/permissions --jq .sha_pinning_required   # re-read it
```

The PUT replaces the whole object, so send the current `enabled` and `allowed_actions` values. Pin every `uses:` first, nested ones included, then prove it with a real run.

### Why it is built this way (all hit between 2026-12-19 and 2026-12-21)

- **A branch update made with `GITHUB_TOKEN` creates only runs that wait for approval**, so its required checks never report. `workflow_dispatch` runs do start, but **GitHub ignores their checks for required checks**, even on the PR's head commit with the same names: everything is green and the PR stays `BLOCKED` (FlipDial #103, 2026-12-21). Commit statuses do count, so keep-current posts the results as statuses. Nor do those runs fire `workflow_run` when they finish, so it waits for them itself.
- **On a private repo, `GITHUB_TOKEN` cannot read a PR's `statusCheckRollup`** without `checks: read` and `statuses: read`. The error is `Resource not accessible by integration`. Public repos expose it anyway, so the bug showed up only in the first private repo.
- **`fetch-metadata` rejects a PR containing a commit Dependabot did not write**, such as the merge commit from a branch update. keep-current's updates do not hit this, because a `GITHUB_TOKEN` push starts no run. When a run does start on a PR that already has auto-merge, `dependabot-automerge.yml` switches it off first and decides again on the new head, so an approval never carries over to content it did not check. If a person updates the branch by hand, the run fails here and auto-merge stays off until `@dependabot recreate`.
- **Auto-merges made with `GITHUB_TOKEN` do not trigger push-to-main workflows** (Pages, image publish, CodeQL on push). `deploys-on-merge:` in `repo-metadata.yml` records where that matters; the weekly schedule still scans `main`.

---

## Renovate

```bash
python scripts/renovate_digest.py garymike 0-midi          # markdown for the report
python scripts/renovate_digest.py garymike 0-midi --json   # raw data
```

It is read-only and needs only `gh`. It covers repos with a Renovate config and leaves routine bumps to the owner's own review.

| Finding | Severity | What to do |
|---|---|---|
| The latest Renovate run failed, or none for over 8 days | High | Read the run's log. Like a red Dependabot updater, nothing else here can be trusted until it is fixed |
| A PR's notes name an advisory (GHSA or CVE) | Medium | Look up each one: its severity, and whether the version in use is affected. Notes cover every release in the range, so some may already be fixed. High if one is high or critical and applies |
| The dashboard lists a problem, or there is no dashboard | Medium | Fix the problem it names |
| A PR has failing checks | Low | Read the failing step before calling it flaky; see below |
| The PR queue is full | Low | Later updates, security fixes included, wait until PRs are merged or closed |
| An action Renovate does not track | Low | Renovate skips a bare SHA with no version comment. Move the pin by hand or teach Renovate about it |

Never merge these PRs from the audit. An image update can deploy on merge.

Two failures that looked like flaky tests on 2026-12-23 and were not:

- **A signature check** (`Error: verifying with issuer "sigstore.dev"`). The image's publishing had moved to another workflow file, and the check still trusted the old one. Verify the image against the new workflow with `gh attestation verify --signer-workflow` before changing what is trusted.
- **A version without its checksum.** Renovate moved `gha_runner_version` but not the `gha_runner_sha256` beside it. Take the new value from the release's own asset digest.

Exit status 1 means something could not be read; the *Not checked* lines say what. Report those as unchecked, never as clean. A Renovate that runs under a personal token posts as that person, so its PRs and dashboard are not recognised.

---

## Gotchas

- `hasVulnerabilityAlertsEnabled` is not a valid `--json` field in `gh repo list` — use the API endpoint instead
- Branch protection returns **403** (not 404) for private repos on Free plan
- Secret scanning returns **422** when enabled on private repos without GHAS — offer gitleaks instead, never try to enable it on private repos
- Push protection returns **422** on private repos without GHAS — same as above
- `gh repo delete` requires the `delete_repo` scope — default login token won't have it
- The vulnerability-alerts API returns 404 when disabled (not a 200 with a `false` field) — treat 404 as "disabled"
- CodeQL `autobuild` works for compiled languages; interpreted languages (JS, Python) don't need it, and with `build-mode: none` the step should be omitted entirely
- Gitleaks `fetch-depth: 0` is required — without it only the latest commit is scanned, not the full history
- `startup_failure` yields no jobs, no logs, and no annotations — `gh run view --log` returns "log not found". Diagnose by inspecting the workflow files, not the run
- A reusable workflow cannot request a permission its caller withheld; the caller's `permissions:` block is a hard ceiling and the mismatch is rejected at startup
- Scheduled runs resolve against the **default branch** — a workflow on `main` never fires on a schedule if the default branch points at some other branch
- `gh run list --workflow` matches on the workflow's `name:` field, not the filename
- Reading Actions job logs needs `--allow-escape-sequences`; strip ANSI with `sed 's/\x1b\[[0-9;]*m//g'`
- CodeQL's built-in languages are `actions, cpp, csharp, go, java, javascript, python, ruby, rust, swift`. **Shell, PowerShell, Bicep, and Dockerfile are not among them** — do not add a CodeQL workflow for those and call it coverage. `actions` analyses workflow files themselves and is often the only applicable language for an infra repo. Verify against `github/codeql-action` → `src/languages/builtin.json` rather than assuming
- Dependabot rarely opens a PR for a **transitive** Rust dependency, even with security updates on. Check `Cargo.lock` for the vulnerable crate, confirm the parent's version requirement already allows the patched release, and fix with `cargo update -p <crate> --precise <version>` — a lockfile-only change
- **Force-resetting a PR branch to its base auto-closes the PR.** Pushing commits afterwards leaves them on the branch but the PR stays `CLOSED` and `gh pr checks` reports "no commit found on the pull request". Either reset and commit as one operation, or `gh pr reopen` after — and re-check the state rather than assuming the push reopened it
- **`gh api -f` sends every value as a string.** `-f strict=true` is rejected with `422 "true" is not a boolean`; use `-F strict=true` for real booleans and numbers
- **`core.autocrlf=true` plus the GitHub API will reflow an entire file.** Git converts LF to CRLF on checkout, but the contents API and `createCommitOnBranch` bypass git's smudge/clean filters, so committing the working-copy bytes rewrites every line of an LF-stored file. `git diff` hides this — it normalises, so it still shows a small diff. Compare the local bytes against the actual blob before committing: `gh api "repos/<o>/<r>/contents/<path>" --jq '.content' | base64 -d`, count `\r\n` in both, and normalise to match the blob
- **Check allowed merge methods before merging.** `gh pr merge --squash` fails with `Squash merges are not allowed on this repository`; read `allow_squash_merge`, `allow_merge_commit` and `allow_rebase_merge` from the repo API and pick one that is enabled
- **Checkov `CKV2_GHA_1` fires on a missing top-level `permissions:` block, not only on `write-all`.** Every `security.yml` caller needs `permissions: contents: read` at the top level even when every job sets its own. Eleven freshly generated callers failed their own first `iac-security` run on exactly this
- **A `cancelled` job with zero steps is not a `startup_failure`.** The job existed and was waiting for a runner. Check whether a later schedule run scanned the same SHA green before reporting it; see [workflow run health](#workflow-run-health)
- **Required status checks can be empty on a repo with extensive CI.** `required_status_checks: null` while CodeQL, Semgrep, Checkov and tests all run means none of them gate a merge. Verify the checks are *configured*, not merely that the workflows exist
- **Clustered scheduled failures with zero jobs are a platform incident until the incident feed says otherwise.** Five repos, one trigger, one fifteen-minute window, "likely failed because of a workflow file issue", no caller changed: read `githubstatus.com/api/v2/incidents.json` before diffing permissions. `gh run rerun` fixes the Security runs; Dependabot runs cannot be retried
- **The alerts list endpoint can omit an open alert.** Probe alert numbers above the highest listed one with direct GETs; a Dependabot security job for a package with no listed alert means a hidden alert, not an orphan job
- **List workflow files through the contents API, not the trees API, when scanning for unpinned refs.** The trees-based loop returned zero hits on two consecutive runs while 14 unpinned refs existed
- **The shared `audit` job's annotations are noise at pins before 2026-11-12.** "Dependabot alerts are disabled", "Actions permissions are '{403 json}'", "Delete-branch-on-merge is disabled" and "Branch protection requires GitHub Pro" fired on every repo at every pin because `GITHUB_TOKEN` cannot read those endpoints; the fix makes them notices and reads rulesets first. Score those settings from your own API reads, never from the job
- **Checkov inline `skip` comments do not close code-scanning alerts.** Checkov honours them when scanning but writes the finding into its SARIF as a result with an `inSource` suppression, which GitHub ignores; two alerts sat open for four months with the skip in place. Use a `skip-check` in `.checkov.yaml` at the repo root (removed from the SARIF entirely), or strip suppressed results before upload
- When choosing which checks to require, prefer jobs with no path or event gating. A job skipped by an `if:` still creates a check run with conclusion `skipped`, which counts as passing; a workflow skipped by a top-level `paths:` filter never creates the check run at all and blocks the PR forever. Exclude anything conditional — a `needs: changes` test job can skip on an unrelated PR
