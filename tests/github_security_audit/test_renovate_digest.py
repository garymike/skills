"""Offline tests for skills/github-security-audit/scripts/renovate_digest.py.

Run: python -m unittest discover -s tests/github_security_audit -v
"""
import contextlib
import io
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parents[2] / "skills/github-security-audit/scripts"))
import renovate_digest as rd  # noqa: E402

NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)
OK_RUN = [{"status": "completed", "conclusion": "success", "created_at": "2026-12-22T17:00:00Z"}]
WORKFLOWS = {".github/workflows/ci.yml": "      - uses: actions/checkout@abc # v7\n"}
# ci.yml is listed twice, as homelab's is: once per manager that reads it.
BOARD = """intro

## Rate-Limited

 - [ ] <!-- x -->Update a
 - [ ] <!-- y -->Update b
 - [ ] <!-- z -->🔐 **Create all rate-limited PRs at once** 🔐

## Detected Dependencies

<details><summary>github-actions (1)</summary>
<details><summary>.github/workflows/ci.yml (1)</summary>

 - `actions/checkout v7@abc`

</details>
<details><summary>regex (1)</summary>
<details><summary>.github/workflows/ci.yml (1)</summary>

 - `aquasecurity/trivy 0.70.0`

</details>
"""


def judge(prs=(), board=BOARD, workflows=WORKFLOWS, runs=OK_RUN, config="{}"):
    return rd.judge("o/r", config, list(prs), board, workflows, runs, NOW)


def pr(n=1, body="", checks=()):
    return {"number": n, "title": f"Update {n}", "body": body, "statusCheckRollup": list(checks)}


class Judge(unittest.TestCase):
    def test_healthy_repo_has_no_findings(self):
        self.assertEqual(judge([pr()]), ([], []))

    def test_security_fix(self):
        found, _ = judge([pr(body="Fixes GHSA-pggv-vxjf-c8rh and CVE-2026-137940")])
        self.assertEqual([s for s, _ in found], ["Medium"])
        self.assertIn("CVE-2026-137940, GHSA-pggv-vxjf-c8rh", found[0][1])

    def test_routine_security_wording_is_not_an_advisory(self):
        self.assertEqual(judge([pr(body="Bump System.Security.Cryptography. ##### Security")])[0], [])

    def test_only_the_newest_run_of_a_check_counts(self):
        old = {"name": "t", "conclusion": "FAILURE", "startedAt": "2026-12-01T00:00:00Z"}
        new = {"name": "t", "conclusion": "SUCCESS", "startedAt": "2026-12-02T00:00:00Z"}
        self.assertEqual(judge([pr(checks=[new, old])])[0], [])
        self.assertEqual(judge([pr(checks=[old])])[0][0][0], "Low")

    def test_full_queue(self):
        found, _ = judge([pr(n) for n in range(10)])
        self.assertIn("at the limit of 10; 2 more updates", found[0][1])
        self.assertEqual(judge([pr(n) for n in range(10)], config='{"prConcurrentLimit": 0}')[0], [])
        self.assertEqual(len(judge([pr(n) for n in range(3)], config='{"prConcurrentLimit": 3}')[0]), 1)

    def test_untracked_action(self):
        wf = {**WORKFLOWS, ".github/workflows/security.yml": "    uses: o/shared/.github/workflows/x.yml@abc\n"}
        found, _ = judge(workflows=wf)
        self.assertEqual(found, [("Low", "`o/r`: Renovate does not track `o/shared` in security.yml, so it is never updated")])

    def test_similar_name_does_not_count_as_tracked(self):
        self.assertEqual(len(judge(workflows={".github/workflows/ci.yml": "- uses: actions/check@a\n"})[0]), 1)

    def test_dashboard_problems(self):
        found, _ = judge(board="## Repository Problems\n\n - WARN: No docker auth found\n\n" + BOARD)
        self.assertEqual(found, [("Medium", "`o/r`: Renovate reports: WARN: No docker auth found")])

    def test_missing_dashboard(self):
        self.assertEqual(judge(board=None)[0][0][0], "Medium")

    def test_cut_short_dashboard_is_not_a_pass(self):
        self.assertEqual(len(judge(board="## Open\n")[1]), 1)
        self.assertEqual(len(judge(board=BOARD + " " * rd.BODY_LIMIT)[1]), 1)

    def test_failed_or_stopped_renovate_is_high(self):
        self.assertEqual(judge(runs=[{**OK_RUN[0], "conclusion": "failure"}])[0][0][0], "High")
        self.assertEqual(judge(runs=[{**OK_RUN[0], "created_at": "2026-12-01T00:00:00Z"}])[0][0][0], "High")

    def test_running_now_does_not_hide_the_last_result(self):
        now = {"status": "in_progress", "conclusion": None, "created_at": "2026-12-22T23:00:00Z"}
        self.assertEqual(judge(runs=[now, *OK_RUN])[0], [])
        self.assertEqual(judge(runs=[now, {**OK_RUN[0], "conclusion": "failure"}])[0][0][0], "High")

    def test_hosted_app_has_no_runs(self):
        self.assertEqual(judge(runs=[])[0], [])


class Config(unittest.TestCase):
    def test_paths(self):
        for p in ("renovate.json", ".github/renovate.json5", ".renovaterc", ".renovaterc.json"):
            self.assertTrue(rd.CONFIG.fullmatch(p), p)
        for p in ("docs/renovate.md", "renovate/x.json", "pipelines/renovate.yml"):
            self.assertFalse(rd.CONFIG.fullmatch(p), p)


class Author(unittest.TestCase):
    def test_only_an_installed_app_counts(self):
        for login in ("app/renovate", "app/garymike-renovate"):
            self.assertTrue(rd.is_renovate(login), login)
        for login in ("renovate", "renovate-fan", "renovate[bot]", "app/dependabot", "x/app/renovate", "", None):
            self.assertFalse(rd.is_renovate(login), login)


class ReadRepo(unittest.TestCase):
    def test_unreadable_repo_is_not_a_pass(self):
        with mock.patch.object(rd, "gh_json", return_value=None):
            self.assertTrue(rd.read_repo("o/r", NOW)["unread"])

    def test_repo_without_renovate_is_skipped(self):
        with mock.patch.object(rd, "gh_json", return_value={"tree": [{"path": "a.py", "type": "blob"}]}):
            self.assertIsNone(rd.read_repo("o/r", NOW))

    def test_dashboard_must_be_written_by_renovate(self):   # a user can pick any name but not an App's
        def fake(*a):
            if a[0] == "api":
                return {"tree": [{"path": "renovate.json", "type": "blob"}]} if "/git/trees/" in a[1] else {"content": "e30="}
            return [] if a[0] == "pr" else [{"title": "Dependency Dashboard", "author": {"login": "renovate-fan"}, "body": BOARD}]
        with mock.patch.object(rd, "gh_json", side_effect=fake):
            self.assertIn("no open Dependency Dashboard", rd.read_repo("o/r", NOW)["findings"][0]["text"])

    def test_exit_status(self):
        for repos, want in ((None, 1), ([{"nameWithOwner": "o/r"}], 0)):
            with mock.patch.object(rd, "gh_json", return_value=repos), mock.patch.object(rd, "read_repo", return_value=None), \
                 mock.patch.object(sys, "argv", ["x", "o"]), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(rd.main(), want)


if __name__ == "__main__":
    unittest.main()
