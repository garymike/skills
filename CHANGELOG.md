# Changelog

All notable changes to this repo are documented here. Versions match the
`version` field in `.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json`.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.14.6] - 2026-12-24

### Added
- **github-security-audit: checks what private repos spend on Actions.** It looks for shared scans on
  hosted runners when the owner has a self-hosted one, keep-current callers that run more than they
  need to, frequent schedules, and CI that repeats a PR's run after the merge. The new-repo check
  covers it too. A public repo that can run on a self-hosted runner is a High finding.

### Changed
- **github-security-audit: an auto-merge PR counts as stuck after 36 hours, not 8.** The keep-current
  backstop now runs once a day, so the old limit would have reported healthy PRs as stuck.

## [0.14.5] - 2026-12-23

### Added
- **github-security-audit: checks wikis and private vulnerability reporting.** The shared
  `security-audit.yml` in `garymike/security-workflows` has both checks, and the skill now uses the same
  rules. A wiki has to be off, or declared with `wiki: enabled` in `.github/repo-metadata.yml`. On public
  repos, private vulnerability reporting has to be on, because the "Report a vulnerability" button exists
  only then. Both are columns in the summary table and Low findings, and the reference says how to turn a
  wiki off.
- **github-security-audit: says what a new repo starts with.** A template copies files and not settings,
  so the wiki is on and private vulnerability reporting is off.

## [0.14.4] - 2026-12-23

### Changed
- **github-security-audit: a repo that inherits its security policy passes the SECURITY.md check.**
  GitHub shows the default from the owner's public `.github` repo on any repo without its own file.
  The skill used to look only for a file in the repo, so it would have reported every such repo and
  offered to add a copy back. It now checks for the account default first, says how, and gives
  wording for a shared policy.

### Removed
- This repo's own `SECURITY.md`. It inherits the policy from `garymike/.github`.

## [0.14.3] - 2026-12-23

### Fixed
- **mcp-security-review: the toolbox secret-scan command works with the current image.** The image now
  ships betterleaks 2.x, which replaced `dir` with `fs`. The command also turns off credential
  validation, so a credential it finds is not sent to its provider.

### Changed
- **github-security-audit: says where a false positive from the shared secret scan goes.** The scan runs
  betterleaks 2.x, which reads `.betterleaks-values` and no longer reads `.gitleaksignore`.

## [0.14.2] - 2026-12-23

### Fixed
- **mcp-security-review: the toolbox secret-scan command failed.** It ran `gitleaks`, which the image
  no longer contains; it ships betterleaks. The commands for a local install are updated too, with a
  warning that betterleaks 2.x sends found credentials to their providers when run with `-v`.
- **mcp-security-review, secure-mcp-builder: `mcp-scan` is now `snyk-agent-scan`.** The review skill
  also says what that scan needs: a Snyk token, and consent to send tool descriptions to Snyk.
- **github-security-audit: the workflow templates were out of date and broke the skill's own rules.**
  They used gitleaks-action v2, which needs the Node 20 that GitHub removed in September, and CodeQL
  Action v3, which GitHub plans to deprecate this month. They were pinned by tag, which the skill
  reports as a finding, and the shared-workflow callers carried date comments that the shared scan
  warns about.
- **skill-security-review: the SkillSpector results were out of date.** The skill said a write to agent
  memory scores 0/100 with no findings. SkillSpector now reports it as HIGH but still exits 0, so the
  skill says to read the findings, not the exit code. Re-measured on v2.14.0.
- **github-profile: the contribution-snake workflow uses ghaction-github-pages v5**, the first release
  built for Node 24.

## [0.14.1] - 2026-12-23

### Security
- **github-security-audit: the Renovate digest accepted any author with "renovate" in the name.** On a
  public repo a stranger could have posted a fake dashboard that hid findings. It now accepts only a
  GitHub App, which the repo owner has to install.

## [0.14.0] - 2026-12-23

### Added
- **github-security-audit: check repos that Renovate updates** (`scripts/renovate_digest.py`).
  Dependabot alerts do not cover container images, so homelab read as "0 alerts" while a
  changedetection.io update with nine advisories waited in a PR. Reports only what needs a person: PRs
  that fix security problems, PRs with failing checks, a full PR queue, dashboard problems, a Renovate
  run that failed or stopped, and actions Renovate does not track. Routine bumps are only counted.

## [0.13.0] - 2026-12-22

### Added
- **github-security-audit: check that pinned commits are releases** (`scripts/check_action_pins.py`).
  Dependabot silently never updates an action pinned to a commit with no version tag; eight repos sat
  on a July CodeQL action until December that way. Reports those as Medium, a version label that does
  not match its commit as Low, and lists pins that follow a branch on purpose. Anything it could not
  read is reported as not checked, never as clean.

## [0.12.2] - 2026-12-22

### Fixed
- **github-security-audit: the auto-merge reference matched an older design.** It said each repo
  carries copies of the workflows (they are callers of `garymike/security-workflows`), that majors
  never auto-merge (grouped security updates can, at `tested`), and that a PR with auto-merge already
  on is skipped (it is switched off and judged again).
- **github-security-audit: `SKILL.md` still called a PR stuck after 3 days** and left the *Stuck* list
  out of the report. The script has used 8 hours since 0.12.1.

### Added
- **github-security-audit: how to pause auto-merge** with an `automerge-freeze` issue, how to roll back
  a bad update, and why updates to release workflows are held.

## [0.12.1] - 2026-12-21

### Fixed
- **github-security-audit: the auto-merge digest listed held PRs as "not yet evaluated".** gh 2.108
  refuses to print job logs without `--allow-escape-sequences`, so the script never saw the reason
  the workflow logged, and suggested a rebase that changes nothing. It now reads them, and reports a
  decision it cannot read as a Medium finding instead of guessing.
- **github-security-audit: the digest reports a stuck auto-merge after 8 hours, not 3 days,** and
  says why: the failing checks, or a required check that has not reported.
- **github-security-audit: the reference said dispatched runs satisfy required checks.** GitHub
  ignores them; `dependabot-keep-current.yml` now posts the results as commit statuses.

## [0.12.0] - 2026-12-21

### Added
- **github-security-audit: the auto-merge digest lists shared workflow pins that moved.** Bumps of the
  `garymike/security-workflows` pins skip the size rules and the release hold, run with write tokens,
  and are not delayed by Dependabot's cooldown, so the weekly report is where a person sees them. It
  compares the workflow files at both ends of the window, so direct pushes show up too. A pin that is
  not a full SHA, or is not on that repo's `main` (a fork's commit can pass for one), is **High**.
- **github-security-audit: check that GitHub enforces SHA pinning** (`sha_pinning_required`), with the
  command to turn it on. Until now a scan only reported unpinned actions.

## [0.11.1] - 2026-12-19

### Changed
- **secure-mcp-builder: evaluation harness moved to the `mcp` 2.x SDK** (`mcp` 1.30.0 → 2.3.0,
  superseding Dependabot's #43). That bump broke the harness at import, because
  `streamablehttp_client` was removed, but every check passed, since nothing in CI imported it.
  `connections.py` now uses `streamable_http_client` over an `httpx2.AsyncClient` it owns, keeping
  v1's 30 s / 300 s timeouts, and reads `Tool.input_schema` (v2 model fields are snake_case).
  `httpx2` is pinned as a direct dependency. `references/python-server.md` and SKILL.md now teach
  `MCPServer` (formerly `FastMCP`, whose import fails on 2.x), and `stateless_http` as a `run()`
  argument.

### Added
- **`Harness smoke` CI job.** It installs the harness's pinned requirements and connects
  `connections.py` to a real MCP server over stdio and streamable HTTP. It lists tools, calls one,
  and imports `evaluation.py`. It is path-filtered to the harness and its test, so it runs on every
  Dependabot bump there, and is deliberately not a required check. The test lives in `tests/`,
  outside the skill package.

## [0.11.0] - 2026-12-19

### Added
- **github-security-audit: Dependabot auto-merge digest.** The estate now auto-merges Dependabot PRs
  through two workflows in repo-template: `dependabot-automerge.yml`, which applies a per-repo
  level, `tested` / `scanned` / `manual`, read from `repo-metadata.yml`; and
  `dependabot-keep-current.yml`, which keeps strict queues moving. A new read-only script,
  `scripts/automerge_digest.py`, checks each repo's declared level against its real settings
  (required checks, strict, Allow auto-merge, the switch and dispatch variables, both workflows). It
  reports what auto-merged and what was merged by hand in the window, what the policy held for the
  owner and why, and what it has not evaluated yet. The weekly report pastes the digest into
  Section 1 and its findings into Section 2. New Medium findings: auto-merge on with no required
  checks, a `tested` repo whose required checks are all scans, a stalled `keep-current`, a dispatch
  workflow without `workflow_dispatch:`. Failures are escalated only when the latest run failed. The
  reference documents the levels, the setup, and four behaviours found on the rollout day:
  `GITHUB_TOKEN` branch updates start no runs, private repos need `checks: read`/`statuses: read`,
  `fetch-metadata` rejects non-Dependabot commits, and `GITHUB_TOKEN` merges trigger no push deploys.

## [0.10.0] - 2026-12-09

### Added
- **github-security-audit: malware alerts and grouped security updates.** Neither was checked, and
  the 2026-12-07 audit's follow-up found malware alerts off and security updates ungrouped across
  the estate. (1) *Malware alerts* are a separate Dependabot toggle that starts off, a repo created
  from a template included, and no REST, GraphQL or security-configuration field reads or writes it.
  The checklist adds it as a quarterly manual item, like 2FA, and has every run re-read
  `security_and_analysis` so it becomes an automated check as soon as GitHub exposes a field.
  (2) *Grouped security updates* are checked in `dependabot.yml`: every `package-ecosystem` entry
  needs an `applies-to: security-updates` group. Read from the file, not the repo toggle, which
  no API exposes. Renovate repos are exempt. A missing group, or malware alerts unconfirmed at the
  quarterly check, is Low. The reference adds both fixes and the free-vs-paid rows.

## [0.9.4] - 2026-11-12

### Changed
- **github-security-audit: the 2FA-method check is quarterly, not weekly.** The weekly report
  carried "2FA method is TOTP or a hardware key, not SMS" as a manual High item every run, and
  the owner confirmed it on 2026-11-12. A nag that has already been answered trains the reader to
  skip the whole account-level list. The checklist now says to record the confirmation date in
  memory and ask again only when it is more than ~90 days old; the severity table scores an
  unconfirmed method High only at that quarterly check; the report's manual reminder lists OAuth
  apps, PATs and SSH keys weekly and states when the 2FA check is next due.

## [0.9.3] - 2026-11-12

### Changed
- **github-security-audit: three lessons from the 2026-11-10 run, written into the checks they
  change.** (1) *Workflow health* now starts by ruling out a platform incident: five scheduled
  runs across five repos failed inside a fifteen-minute window with zero jobs and "likely failed
  because of a workflow file issue", which is the exact shape of a caller `startup_failure`, and
  the only thing that told them apart was `githubstatus.com/api/v2/incidents.json` (critical
  Actions incident, 18:12 to 18:59 UTC). The reference records the shape, the feed command, and
  that `gh run rerun` recovers Security runs while Dependabot runs cannot be retried. (2) *Alert
  reality checks* gains a fifth mechanism: the alerts list endpoint omitted an open, medium,
  runtime alert under every filter while a direct GET by number returned it, so two reports ran
  one alert short and called the updater's security job orphaned. The checklist now probes the
  numbers above the highest listed alert. (3) The unpinned-action scan lists workflow files
  through the contents API; the trees-API loop returned zero hits on two consecutive runs while
  14 unpinned refs existed.
- **github-security-audit: two more gotchas.** The shared `audit` job's four settings warnings
  are noise at pins before 2026-11-12 (`GITHUB_TOKEN` cannot read those endpoints; score from
  direct API reads), and Checkov inline `skip` comments never close code-scanning alerts because
  the SARIF carries them as suppressed results GitHub ignores; use `.checkov.yaml`.

### Fixed
- **mcp-security-review `render_report.py`: GitHub detection by host, not substring.** The
  `/tree/<sha>` link was added whenever the source URL *contained* `github.com`, so
  `https://evil.example/github.com/x` qualified (CodeQL `py/incomplete-url-substring-sanitization`
  ×2). Now `urlparse(...).hostname` must be `github.com` or `www.github.com`.
- **secure-mcp-builder `evaluation.py`: parse the evaluation XML with `defusedxml`.** The file is
  an input, and the stdlib parser expands entity bombs and external entities (Semgrep
  `use-defused-xml-parse`). `defusedxml==0.7.1` added to `scripts/requirements.txt`.
- **Dependabot version updates for the one Python manifest** (`skills/secure-mcp-builder/scripts`),
  weekly with a seven-day cooldown, grouped by minor/patch. Security updates fired without it;
  routine bumps did not.

## [0.9.2] - 2026-10-19

### Changed
- **skill-security-review: re-measured what a scanner has actually already caught.** The previous
  guidance said skill-scanner coverage of the developer-execution surface was "carrier-dependent",
  citing SkillSpector blocking a `.test.ts` payload at 73/100 while clearing `.husky/pre-commit` at
  28/100. That gap closed in SkillSpector v2.11, which added a shebang/mode fallback to its
  executable classification. Measured on v2.13.0: the test-file carrier blocks at 64/100, the
  git-hook carrier at 76/100, and auto-run agent config at 100/100 (`.claude/`) and 51/100
  (`.cursor/` + `.vscode/`).

  This matters for a review skill, because it changes what a clean scan is worth. On those carriers
  a clean SkillSpector run is now real evidence. The exception is a **write to persistent agent
  memory**, which scores **0/100 `SAFE`, "no security issues detected"** at `Coverage 100.0%` with
  the carrying file typed `Executable: Yes`. Holding the mechanism fixed and varying only the
  payload: 0/100 inert, 35/100 with a literal injection string, against 27/100 for that same string
  as inert `SKILL.md` prose with no write at all. The write is worth about 8 points of prose
  matching and nothing blocks, so a runtime-assembled or differently-phrased payload scores like the
  inert one. The skill now tells reviewers to read memory writes by hand and to infer nothing from a
  clean scan there. `.vscode/tasks.json` with `runOn: folderOpen` + `reveal: silent` is also still
  unmatched.

  Corrected in the `description` and the source mapping; the two-surface methodology, checklist and
  assessment schema are unchanged. See
  [security-workflows#81](https://github.com/garymike/security-workflows/pull/81) for the
  measurements and [security-agents#23](https://github.com/garymike/security-agents/pull/23) for the
  worked example, which moved its target to this carrier for the same reason.

## [0.9.1] - 2026-10-12

### Added
- **github-security-audit: the `security.yml` caller shape, with the top-level `permissions:`
  block it cannot omit.** Checkov rule `CKV2_GHA_1` is titled *Ensure top-level permissions are
  not set to write-all*, but it fires when the block is **absent**, not only when it says
  `write-all`. All eleven callers generated by the 2026-10-12 scheduled audit were flagged by the
  `iac-security` job they had just enabled ([garymike/repo-template#11](https://github.com/garymike/repo-template/pull/11)
  and ten siblings); a second commit adding `permissions: contents: read` turned every one green.
  The reference now shows the full caller, the checklist has a caller-shape item, and the
  compare-pins loop reports `top-perms=0` so the gap is caught before the PR is opened.
- **github-security-audit: `createCommitOnBranch` without jq.** The signed-commit section assumed
  `jq` for building the payload, and Git Bash on Windows has none. Added a Python variant that
  base64-encodes the additions, feeds the mutation to `gh api graphql --input -`, and exits
  non-zero unless `signature.state == "VALID"`.

### Changed
- **github-security-audit: a `cancelled` job with zero steps is not a `startup_failure`.** The
  job existed and was waiting for a runner when it was killed. The workflow-health section now
  has a step for telling the two apart and for checking whether a later schedule run scanned the
  same SHA green before reporting it: OpenShows' 2026-10-05 push run was cancelled with no steps,
  and the 2026-10-12 schedule run covered the same commit, so it scored ⚠️ with a footnote rather
  than ❌.

## [0.9.0] - 2026-10-02

### Added
- **github-security-audit: the alert count gets its own scrutiny.** Three new checklist items
  (all alert states, updater health, declared ecosystems versus manifests present) and a
  `Dependabot alert reality checks` reference section, because a zero in the alerts list turned
  out to mean four different things. `state=open` does not return `auto_dismissed`, where a
  **high**-severity `nanoid` advisory had sat for seven weeks behind GitHub's default
  *dismiss low impact issues for development dependencies* rule — a rule whose premise, that a
  dev dependency never reaches production, is false for any bundled frontend, since in a
  SvelteKit, Next.js, Vite or Tauri project the build output ships to users. Separately, a
  failing `Dependabot Updates` run stops alerts being **created**, not just PRs being opened:
  one repo displayed 8 open advisories while the true figure was 20, the other 12 appearing
  seconds after a merge finally gave the updater a clean rescan. A red updater is a reporting
  outage, not a patching delay, and it is now a High finding in its own right.
- **github-security-audit: `Landing signed commits from automation`.** A branch requiring signed
  commits rejects anything `git commit` produces in Actions, because `GITHUB_TOKEN` is not a
  signing key — so a weekly job that pushes a branch produces an unmergeable branch every week
  and makes `--admin` routine. The GraphQL `createCommitOnBranch` mutation signs server-side on
  the same token and permission, with no bot key to store. Includes the ref-reset step,
  `expectedHeadOid` handling, the requirement to assert `signature.state == "VALID"`, and
  comparing `.commit.tree.sha` to prove two branches carry identical content.

### Changed
- **github-security-audit: corrected the contents-API signing guidance.** The previous text said
  to land API-created commits on a side branch and merge through GitHub, on the basis that the
  merge commit is signed. The branch's own commits stay unsigned, so the PR is refused with
  `the base branch policy prohibits the merge` regardless of how green the checks are. Points at
  `createCommitOnBranch` instead.

### Fixed
- **github-security-audit: six gotchas that each cost real time.** Force-resetting a PR branch to
  its base auto-closes the PR, and commits pushed afterwards land on a closed PR that reports
  "no commit found". `gh api -f` sends every value as a string, so `-f strict=true` is rejected
  as not a boolean — use `-F`. `core.autocrlf=true` plus the contents API or
  `createCommitOnBranch` reflows an entire LF-stored file, and `git diff` hides it by
  normalising, so local bytes must be compared against the actual blob. `gh pr merge --squash`
  fails outright where squash is disabled, so read the repo's allowed merge methods first.
  Required status checks can be empty on a repo with extensive CI, meaning none of it gates a
  merge. And when choosing checks to require, prefer unconditional jobs: an `if:`-skipped job
  still creates a check run that counts as passing, while a workflow skipped by a top-level
  `paths:` filter never creates one and blocks the PR forever.
- **github-security-audit: how to fix what Dependabot cannot.** Read the repo's own documented
  procedure first — one monorepo records that `pnpm.overrides` is inert in its build and that two
  historical pins were silently dead because of it, the working fix being to update the parent
  package. Check the parent's declared range before accepting `security_update_not_possible`:
  it was reported for undici against a 7.29.1 floor while the only path in, `jsdom@29.1.1`,
  declared `^7.25.0` and permitted it. Merging a Dependabot PR also need not clear its advisory,
  since a second copy can sit at a hard pin (`mailparser@3.9.23` pins `nodemailer` at exactly
  `10.0.1`), so confirm against the lockfile. And sequential lockfile merges can silently revert
  a landed fix — three PRs merged inside 14 seconds reverted `adm-zip` to a vulnerable version
  for a nine-second window that left only a stale email.

## [0.8.1] - 2026-09-07

### Changed
- **skill-security-review: corrected the developer-execution-surface framing again.** The 0.4.1
  correction below replaced one wrong claim with another. "Advisory scanners flag but don't gate
  on it, exit 0, no fail-on" is false and always was: SkillSpector gates on exit code, exit 1
  above a `risk_score` of 50. Measured against the security-workflows fixtures on both the pinned
  v2.3.11 and v2.5.0, it **blocks** the `.test.ts` carrier at 73/100 (`DO NOT INSTALL`, exit 1)
  and **clears** the `.husky/pre-commit` carrier at 28/100 (`CAUTION`, exit 0), having found the
  payload in both and classified the git hook as `Executable: No`. So the real gap is carrier
  coverage, not enforcement versus advice, and it is narrower than what this skill told reviewers.
  Corrected in the `description` and the source mapping. The two-surface methodology is unchanged;
  what changed is what a reviewer should expect a scanner to have already caught.
  See [security-workflows#65](https://github.com/garymike/security-workflows/pull/65) for the
  measurements and [security-agents#17](https://github.com/garymike/security-agents/pull/17) for
  the matching worked-example fix.

## [0.8.0] - 2026-08-11

### Added
- **github-security-audit: workflow run health is now a first-class check.** A repo could hold
  `security.yml`, pass every other check, and scan nothing — the audit had no way to see it.
  Three failure modes were found live in the estate and each is now checked explicitly.
  `startup_failure` produces no jobs, no logs, and no annotations (`gh run view --log` returns
  "log not found"), so it reads as an infra blip; its usual cause is a reusable workflow
  requesting a permission the caller withheld, which GitHub rejects before any job starts.
  Jobs gated on `if: github.event_name == 'schedule'` never run on push or PR, so green PR
  checks sat on top of a scheduled job that had failed weekly for a month. And a caller pinned
  to a stale SHA keeps running bugs the shared workflow already fixed. Health is now scored per
  trigger rather than on the newest run, has its own summary-table column, and appears in the
  severity definitions — `startup_failure` as High, a failing scheduled run as Medium.
- **github-security-audit: `REFERENCE.md` gained a workflow run health section** with the
  per-trigger status sweep, how to diagnose a `startup_failure` by inspection (there is nothing
  to fetch), how to read a failing job's log (`--allow-escape-sequences` plus ANSI stripping,
  both required), and how to compare pins across callers against a known-fixed bug.

### Fixed
- **Restored `.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json`.** v0.7.1
  emptied both files — 31 deletions, leaving two zero-byte manifests committed — so the
  marketplace entry has been broken since 2026-07-28 and the version field that release
  claimed to bump was in fact deleted rather than set. Contents restored from v0.7.0 and
  bumped to 0.8.0.

### Changed
- **Local installs are junctions now, not copies, and `CLAUDE.md` says so.**
  `~/.claude/skills/github-security-audit` had been a copied folder and had drifted from this
  repo in *both* directions — the repo ahead in `SKILL.md`, the copy ahead in `REFERENCE.md`.
  Nothing warned about it, and the copy was what actually ran, so repo edits silently did
  nothing while the audit used stale guidance. It is now a directory junction into
  `skills/github-security-audit`, which makes divergence structurally impossible. The
  installed-only `REFERENCE.md` content has been folded back in: the read-only Actions
  explanation and its verify command, what a SHA pin looks like versus a tag, the full
  warn-only gitleaks workflow, and several sharpened gotchas.
- **github-security-audit: recorded CodeQL's real language set.** `Shell`, `PowerShell`,
  `Bicep`, and `Dockerfile` are not CodeQL languages, so adding a CodeQL workflow to an infra
  repo and calling it coverage is wrong. The reference now names the built-in set, points at
  `github/codeql-action` → `src/languages/builtin.json` as the thing to verify against, and
  notes that `actions` is frequently the only applicable language for such repos.
- **github-security-audit: noted Dependabot's transitive-dependency gap.** Dependabot rarely
  opens a PR for a transitive Rust dependency even with security updates enabled; the
  reference now describes confirming the parent's version requirement and fixing with a
  lockfile-only `cargo update -p <crate> --precise <version>`.

## [0.7.1] - 2026-07-28

### Fixed
- **mcp-security-review: `domain` is now explained rather than just named.** The MCP Apps
  checklist item listed `_meta.ui.domain` without saying what it does, because its
  semantics were not verified when the item was written, and the schema's
  `mcp_apps_status` criteria omitted it entirely. Confirmed against the MCP Apps
  documentation: a sandboxed iframe has no same-origin server, so `domain` gives the app a
  stable origin that external API servers can CORS-allowlist, derived in the reference
  implementation from a SHA-256 of the MCP server's own URL. The checklist now asks the two
  questions that follow, whether the value is genuinely derived from the server under
  review rather than asserted as another app's origin, and which of your APIs allowlist it.

### Changed
- **secure-mcp-builder: renumbered the UI surface section.** It shipped unnumbered between
  sections 7 and 8, so the outline read 1 through 7, unnumbered, 8. It is now section 8 and
  agentic composition risks is section 9. No control ids changed.
- **mcp-security-review: documented why `tasks_status` scores differently.**
  `verified_unbounded` raises Capability by one relative step where every other unknown or
  negative state uses a raise-to-at-least-4 floor. That was deliberate and is now said so:
  Capability is already scored from the tool surface, and unbounded tasks add reach on top
  of it rather than defining it, so a floor would score a read-only server with sloppy task
  limits the same as a destructive one.

## [0.7.0] - 2026-07-28

### Added
- **secure-mcp-builder: AUTH-12, deprovisioning propagation.** New MUST for any server
  holding per-user state. When a principal is removed at the identity provider,
  everything the server holds for them must be torn down rather than left to expire:
  stored refresh tokens and downstream credentials, live cross-call handles (`ST-2`),
  and durable tasks still running under that identity (`AGT-5`). Closes a real gap in
  this catalog's own advice: `auth-patterns.md` tells builders to store per-user refresh
  tokens keyed to the user, and nothing said to delete them. Names the two traps that
  make this look solved when it is not, IdP revocation typically blocking only new
  authentication, and `AUTH-1`'s stateless local JWT validation keeping a revoked token
  valid until `exp` because nothing calls the IdP per request. The 2026-07-28 stateless
  core sharpens it further: with no session to drop, per-user residue is entirely the
  server's to track. Matching ship-gate line, and a matching assess-side checklist item
  in `mcp-security-review` Part D, which previously covered only the reverse direction
  (killing the server's access to you, not clearing your deprovisioned users out of it).

### Changed
- **secure-mcp-builder: AGT-1 now says authorization scoping is not an injection
  defense.** Per-user RBAC, CRUD restrictions, and pre-filtered views bound the blast
  radius of a hijacked agent to what that user could already reach, which is worth
  having, but an agent manipulated into acting entirely within its own permissions still
  completes the lethal trifecta. The claim that scoping "handles" prompt injection is
  common in managed-platform vendor material, so the control now names it and says how
  to read it, since for a broadly-privileged user the bound is weak.
- **secure-mcp-builder: LOG-3 gains retention and preservation.** It covered SIEM
  shipping and trace IDs but said nothing about how long logs live or whether they can
  be rewritten. Now requires an explicit retention period outlasting the realistic
  detection window, an append-only or tamper-evident store (an audit trail a compromised
  server can rewrite is not evidence), and preserving logs before any containment action
  that could rotate or age them out.

## [0.6.0] - 2026-07-28

### Fixed
- **Tool-definition hashing missed the MCP Apps declaration.** MCP's 2026-07-28
  spec declares a tool's interactive UI in `_meta.ui.resourceUri`, which
  `sha256-canon-v1` did not hash, so a server could repoint an approved tool at
  entirely different UI without changing its definition hash: a rug pull through
  the control this project treats as its highest-value one.
  `hash_tool_definitions.py` (both copies, which stay byte-identical) now hashes
  `_meta.ui` and reports `sha256-canon-v2`. Only `_meta.ui` is hashed, never the
  whole open `_meta` namespace, so benign metadata churn does not fire.
  **Migration:** a v1 hash and a v2 hash of the same unchanged tool set differ;
  that alone is not a rug-pull signal. Re-baseline once at v2, then compare v2 to
  v2, and record the algorithm id alongside the hash (the `--set-hash-only` flag
  prints a bare hash with no algorithm context, so a decision record holding only
  that value cannot tell the two apart). Honest scope: the tool carries only the
  `resourceUri` pointer, so a widened CSP on the UI resource is not detected by
  the hash and needs the new manual review step.

### Added
- **mcp-security-review: coverage for the 2026-07-28 stateless spec.** Three
  optional fields, all additive so recorded assessments stay valid unmodified:
  `handle_security` on the auth block, `tasks_status` and `mcp_apps_status` on the
  protocols block. Four checklist items, each beside its nearest existing sibling:
  MCP Apps in Part B, routing-header hygiene and Tasks resource discipline in Part
  C, stateless handle security in Part D. Two overrides force CRITICAL,
  `mcp_apps_status: reviewed_unsafe` and `handle_security: verified_broken`, both
  authorization or injection bypasses. `tasks_status` deliberately gets no
  override: unbounded task creation is an availability problem, and forcing a
  verdict on it would be crying wolf. New eval 5 (`unsafe-mcp-app-csp`) exercises
  the MCP Apps override against a server whose every problem lives on the UI
  resource rather than the tool definition, the exact failure the definition hash
  cannot see.
- **secure-mcp-builder: SEC-5, UI-1, and AGT-5.** `SEC-5` (MUST, remote HTTP)
  keeps credentials and PII out of the `Mcp-Method` and `Mcp-Name` routing headers
  every proxy and log captures, and requires rejecting header/body mismatches.
  `UI-1` opens a new control family for MCP Apps: static reviewed UI artifacts, no
  HTML built from runtime data, CSP limited to origins you control, minimal
  permissions. `AGT-5` bounds the Tasks extension, since a task outlives the
  request `INP-6` bounds, and the spec makes `tasks/cancel` cooperative so
  status-only cancellation is compliant and still strands work. Stateless handles
  get no new control: `ST-1` and `ST-2` already cover them. `SUP-6` now states that
  the manifest covers `_meta.ui` but that each UI resource needs its own hash.
- The repo's first mechanical test (`test_hash_tool_definitions.py`), stdlib-only
  to match the script it covers.

### Changed
- **secure-mcp-builder: the recommended build target is now 2026-07-28.**
  `spec-versions.md` previously labelled 2025-11-25 as the build target while the
  2026 revision was still a release candidate. Now that it is final, new servers
  should target it, with 2025-11-25 kept as a documented fallback where SDK or
  client support is not yet there. This changes what builders are told to build
  against, so it is called out rather than folded into the currency pass.
- **mcp-security-review: report labels for the three new fields.**
  `render_report.py` gained explicit `LABELS` entries for `tasks_status`,
  `mcp_apps_status`, and `handle_security`, so they render as "Tasks status",
  "MCP Apps status", and "Handle security" rather than falling through to
  title-casing, which produced "Mcp Apps Status" and mis-cased the acronym. All
  four reference outputs re-rendered.

## [0.5.1] - 2026-07-26

### Fixed
- **mcp-security-review: render `permissions`, `hosting`, and `protocols`.** These three
  `technical_assessment` fields were schema-valid but never reached either report body,
  HTML or Markdown, only the raw JSON appendix; pre-existing since the skill's original
  2026-07-08 publish. Both renderers now show a subsection for each, in the schema's
  declared field order.
- **mcp-security-review: Markdown report parity with HTML.** `render_md` built field
  labels and boolean values inline instead of through the shared `label()`/`fmt_val()`
  helpers `render_html` already used, so `ema_status` showed as "Ema status" in Markdown
  against "EMA status" in HTML, and `token_passthrough` showed Python's `True`/`False`
  instead of "Yes"/"No". Both formats now derive from the same helpers, plus a new
  `prep_kv()` shared by both for the hosting/protocols fields, so hardcoding either
  renderer's exact key list can no longer let a schema-valid extra key silently vanish
  from one format but not the other.
- **mcp-security-review: Markdown auth section had no heading.** A first attempt at the
  fix above gave Permissions, Hosting, and Protocols their own bold headings but left the
  existing authentication section unlabeled; under CommonMark, a blank line alone does
  not end a bullet list, so the auth fields, including `ema_status`, rendered as trailing
  items of the Protocols list rather than their own section. Caught by an independent
  review before merge and verified fixed with a CommonMark-compliant parser.
- Two em-dashes fixed in `evals/evals.json` and `evals/reference-outputs/2-critical-findings-crm.assessment.json`;
  the latter was in the `permissions` field, previously invisible since permissions was
  never rendered before this fix.

## [0.5.0] - 2026-07-21

### Added
- **mcp-security-review: Enterprise-Managed Authorization (EMA) awareness.** New
  `ema_status` field on `technical_assessment.authentication_and_credential_risk`
  (not_declared / declared_unverified / verified_correct / verified_broken),
  additive so every existing recorded assessment stays schema-valid unmodified.
  New Part D checklist item: check whether a server declares
  `io.modelcontextprotocol/enterprise-managed-authorization`, and if so, verify
  (source or live) that it actually validates the ID-JAG's signature, issuer,
  expiration, `aud` (the Resource Authorization Server's own issuer identifier)
  and `resource` (the MCP server's canonical resource identifier). A
  declared-but-broken implementation is now an automatic Critical override in
  `risk-scoring.md`, worse than not declaring the extension at all: it creates
  false assurance that centralized IdP policy is enforced. New eval 4
  (`broken-ema-audience-check`) exercises a first-party server whose ID-JAG
  validation checks neither `aud` nor `resource`, a real, common PyJWT gotcha,
  and confirms the override forces CRITICAL / do_not_connect even though the
  raw weighted composite would otherwise round to MODERATE.
- **secure-mcp-builder: AUTH-11, Enterprise-Managed Authorization.** New control
  (SHOULD, remote HTTP, enterprise deployment), scoped like AUTH-7 rather than a
  blanket MUST since real-world EMA adoption is about a month old with one
  identity provider (Okta). If declared, ID-JAG validation must meet the same
  bar AUTH-1 already sets for bearer tokens (JWKS signature, `iss`, `exp`,
  `aud` against the Resource Authorization Server's own issuer identifier, and
  `resource` against this server's canonical resource identifier: two distinct
  claims, two distinct values, and `resource` is the one that says the token is
  for you). A short addendum to `auth-patterns.md` Pattern A (not a new pattern,
  since EMA is the same resource-server shape with an added grant type), and a
  new ship-gate line in `review-gate-checklist.md`: declaring AUTH-11 without
  confirmed-correct validation does not pass review.

Trigger: MCP's Enterprise-Managed Authorization extension went stable on
2026-06-19 (github.com/modelcontextprotocol/ext-auth), replacing per-server
OAuth consent with IdP-centralized policy for enterprise deployments.

### Changed
- **secure-mcp-builder: em-dash cleanup** in `auth-patterns.md` and
  `security-requirements.md`. Three pre-existing lines reworded to drop stray
  em-dashes the earlier plain-language pass missed. Wording only, no semantic
  change to any control.

## [0.4.1] - 2026-07-11

### Changed
- **skill-security-review:** corrected the developer-execution-surface framing from "the blind spot every skill
  scanner misses" to the accurate "a surface advisory scanners flag but don't *gate* on." SkillSpector v2.3+ scans
  bundled `.husky/`/`package.json` and reports the payload (HIGH), but exits 0 (no fail-on), so a CI gate on exit
  codes still lets it through; the enforcing gate (`skill-testfile-gate`) is what stops it, and the research SOTA
  still misses the surface by scope. Wording only; the two-surface methodology is unchanged.

## [0.4.0] - 2026-07-11

### Added
- **skill-security-review** (new, model-invoked): assess any agent skill across both execution surfaces: the
  agent-execution surface (`SKILL.md` + agent-invoked scripts: prompt injection, tool poisoning, memory poisoning)
  and the **developer-execution surface** (bundled test files, git hooks, npm/pip lifecycle scripts that auto-run
  on `npm test` / `git commit` / `npm install`, outside the agent, the blind spot skill scanners miss). Ships a
  two-surface inspection checklist, factor-based risk scoring (developer-execution criticals override), a data-first
  report pipeline with `schema/assessment.schema.json` (`skill-assessment/v1`), and
  `scripts/hash_skill_definitions.py` for rug-pull detection. The assessor-side methodology behind the
  `skill-auditor` agent ([security-agents](https://github.com/garymike/security-agents)); sibling of
  `mcp-security-review`.

## [0.3.2] - 2026-07-08

### Changed
- **secure-mcp-builder:** harden deployment/supply-chain controls against the Wiz
  MCP security best-practices cheat sheet. `SUP-2` now names Sigstore/cosign + SLSA
  attestation and CI rejection of unsigned artifacts; `SUP-3` adds seccomp/AppArmor,
  `no-new-privileges` + capability drop, and CPU/memory limits (denial-of-wallet);
  `ST-3` and the gateway-topology guide name mutual TLS (mTLS) for fronted and
  service-to-service deployments; the review-gate checklist mirrors the expanded
  `SUP-3`. Added Wiz to the sources list.

## [0.3.1] - 2026-07-08

### Changed
- **secure-mcp-builder:** add explicit third-party attribution for the bundled
  capability-eval harness (`scripts/evaluation.py`, `scripts/connections.py`), adapted
  from the `mcp-builder` skill in anthropics/skills (Apache-2.0). Adds per-file
  "modified from" headers and a third-party note in the README License section
  (Apache-2.0 §4(b)/(c) compliance). No functional change.

## [0.3.0] - 2026-07-08

### Added
- **mcp-security-review** skill: assess any MCP server (vendor, open-source, or
  first-party) as a security architect and produce a standardized, risk-rated
  assessment: review modes (code / live / sandbox), a computed risk model, and a
  schema-valid `assessment.json` rendered to HTML + Markdown. Previously developed
  privately; now public.
- **secure-mcp-builder** skill: design, threat-model, build, and harden
  production-grade MCP servers (Python or TypeScript, stdio or remote HTTP) through
  four phases with a required threat model and review gate, a normative
  security-requirements catalog, and a bundled capability-eval harness. Previously
  developed privately; now public.

## [0.2.1] - 2026-07-02

### Added
- **github-profile:** substance-intake prompts: Signature achievements
  (quantified), Credentials, and Collaboration.
- **github-profile:** assembly rule preferring quantified impact over adjectives.
- **github-profile:** privacy guard so a private repo's name or description is
  never surfaced in a public README without explicit confirmation.
- Release tracking: `CHANGELOG.md` and a Releases convention in `CLAUDE.md`.

## [0.2.0] - 2026-07-02

### Added
- **github-security-audit** skill: audit and harden a GitHub account and its
  repositories, then fix findings interactively.

## [0.1.0] - 2026-07-02

### Added
- Initial skills repo with the **github-profile** skill: design, build, and
  deploy a GitHub profile README.
