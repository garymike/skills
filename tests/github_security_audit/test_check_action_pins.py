"""Offline tests for skills/github-security-audit/scripts/check_action_pins.py.

Run: python -m unittest discover -s tests/github_security_audit -v
"""
import contextlib
import io
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parents[2] / "skills/github-security-audit/scripts"))
import check_action_pins as cap  # noqa: E402

A, B, C, D, TAG = ("a" * 40, "b" * 40, "c" * 40, "d" * 40, "e" * 40)
REFS = "\n".join([
    f"{A}\trefs/tags/v4.39.7", f"{A}\trefs/tags/v4",
    f"{B}\trefs/tags/codeql-bundle-v2.26.0",
    f"{TAG}\trefs/tags/v2.9.3", f"{C}\trefs/tags/v2.9.3^{{}}",   # annotated: TAG is the tag object, C the commit
    f"{D}\trefs/heads/main", f"{D}\trefs/heads/stable", f"{D}\trefs/heads/v5",
])


class Judge(unittest.TestCase):
    def verdict(self, sha, label):
        r = cap.judge(sha, label, *cap.parse_refs(REFS))
        return r and r[0]

    def test_labelled_release_is_fine(self):
        for label in ("v4.39.7", "4.39.7", "v4.39", "v4", ""):
            self.assertIsNone(self.verdict(A, label), label)

    def test_annotated_tag_resolves_to_its_commit(self):
        self.assertIsNone(self.verdict(C, "v2.9.3"))

    def test_bundle_tag_is_not_a_version(self):   # codeql-action, stuck July to December 2026
        self.assertEqual(self.verdict(B, "codeql-bundle-v2.26.0"), "Medium")

    def test_unreleased_commit_labelled_as_a_version(self):   # rust-cache `# v2`, December 2026
        self.assertEqual(self.verdict(D, "v2"), "Medium")
        self.assertEqual(self.verdict(D, ""), "Medium")

    def test_version_named_branch_does_not_excuse_an_unreleased_commit(self):
        self.assertEqual(self.verdict(D, "v5"), "Medium")

    def test_branch_label_is_only_listed(self):
        self.assertEqual(self.verdict(D, "stable"), "Info")

    def test_wrong_label(self):
        for label in ("v3", "v4.3", "v4.39.6"):   # v4.3 is not a prefix of v4.39 in version terms
            self.assertEqual(self.verdict(A, label), "Low", label)


class FindPins(unittest.TestCase):
    def test_forms(self):
        text = f"""
      - uses: actions/checkout@{A} # v4.39.7
        uses: "github/codeql-action/init@{B}"  # codeql-bundle-v2.26.0 (old)
      # - uses: commented/out@{C} # v1
      - uses: ./local/action
      - uses: actions/setup-node@v4
      - uses: owner/repo/.github/workflows/x.yml@{D}
"""
        self.assertEqual(cap.find_pins(text), [
            ("actions/checkout", A, "v4.39.7"),
            ("github/codeql-action", B, "codeql-bundle-v2.26.0"),
            ("owner/repo", D, ""),
        ])


class ExitStatus(unittest.TestCase):
    def run_main(self, pins, refs):
        listing = mock.Mock(returncode=0, stdout='[{"nameWithOwner": "o/r"}]')
        with mock.patch.object(cap.subprocess, "run", return_value=listing), \
             mock.patch.object(cap, "repo_pins", return_value=pins), \
             mock.patch.object(cap, "action_refs", side_effect=lambda a: (a, refs)), \
             mock.patch.object(sys, "argv", ["x", "o"]), contextlib.redirect_stdout(io.StringIO()) as out:
            return cap.main(), out.getvalue()

    def test_clean(self):
        rc, out = self.run_main(([("o/r", "w.yml", "x/y", A, "v4")], []), cap.parse_refs(REFS))
        self.assertEqual(rc, 0)
        self.assertIn("labelled release", out)

    def test_unreadable_tags_are_not_a_pass(self):
        rc, out = self.run_main(([("o/r", "w.yml", "x/y", A, "v4")], []), None)
        self.assertEqual(rc, 1)
        self.assertIn("Not checked: x/y", out)

    def test_unreadable_file_is_not_a_pass(self):
        rc, _ = self.run_main(([("o/r", "w.yml", "x/y", A, "v4")], ["o/r: could not read w2.yml"]), cap.parse_refs(REFS))
        self.assertEqual(rc, 1)

    def test_no_pins_at_all_is_not_a_pass(self):
        self.assertEqual(self.run_main(([], []), cap.parse_refs(REFS))[0], 1)


if __name__ == "__main__":
    unittest.main()
