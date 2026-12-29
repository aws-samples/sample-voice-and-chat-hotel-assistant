# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Tests for pr-report.py, junit-counts.py and the permissions of branch-env.yml (plain text, no YAML library).

Run: python3 -m unittest discover -s .github/scripts/tests
"""

import importlib.util
import os
import pathlib
import unittest

SCRIPTS = pathlib.Path(__file__).resolve().parents[1]
FIXTURES = pathlib.Path(__file__).resolve().parent / "fixtures"


def load(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


pr_report = load("pr_report", "pr-report.py")
junit_counts = load("junit_counts", "junit-counts.py")
REPO = "aws-samples/sample-voice-and-chat-hotel-assistant"
SHA = "0123456789abcdef0123456789abcdef01234567"


class FakeGitHub:
    """Answers GETs with `responses` in order (default: one comment listing); records every call."""

    def __init__(self, comments=(), responses=None):
        self.responses = list(responses) if responses is not None else [list(comments)]
        self.calls = []

    def __call__(self, method, path, body=None):
        self.calls.append((method, path, body))
        return self.responses.pop(0) if method == "GET" and self.responses else {}


class PrReportTests(unittest.TestCase):
    def setUp(self):
        self._env = {k: os.environ.get(k) for k in ("GITHUB_REPOSITORY", "GITHUB_SERVER_URL", "GITHUB_RUN_ID")}
        os.environ.update(GITHUB_REPOSITORY=REPO, GITHUB_SERVER_URL="https://github.com", GITHUB_RUN_ID="51389608980")

    def tearDown(self):
        for k, v in self._env.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v

    def check(self, *argv, existing=()):
        gh = FakeGitHub(responses=[{"check_runs": list(existing)}])
        rc = pr_report.main(["check", "--sha", SHA, *argv], call=gh)
        return rc, gh

    def test_first_check_is_created_on_the_head_sha(self):
        rc, gh = self.check("--kind", "deploying", "--env", "pr-175")
        self.assertEqual(rc, 0)
        self.assertEqual(
            gh.calls[0][:2],
            (
                "GET",
                f"/repos/{REPO}/commits/{SHA}/check-runs?check_name=Branch%20env%3A%20deploy%20%2B%20e2e&filter=latest",
            ),
        )
        method, path, body = gh.calls[-1]
        self.assertEqual((method, path), ("POST", f"/repos/{REPO}/check-runs"))
        self.assertEqual(body["name"], "Branch env: deploy + e2e")
        self.assertEqual((body["head_sha"], body["status"]), (SHA, "in_progress"))
        self.assertNotIn("conclusion", body)
        self.assertEqual(body["details_url"], f"https://github.com/{REPO}/actions/runs/51389608980")

    def test_later_updates_patch_the_same_check(self):
        ours = {"id": 77, "name": "Branch env: deploy + e2e", "app": {"slug": "github-actions"}}
        _, gh = self.check("--kind", "success", "--env", "pr-175", "--passed", "13", "--failed", "0", existing=[ours])
        method, path, body = gh.calls[-1]
        self.assertEqual((method, path), ("PATCH", f"/repos/{REPO}/check-runs/77"))
        self.assertEqual((body["status"], body["conclusion"]), ("completed", "success"))
        self.assertIn("13 passed, 0 failed", body["output"]["summary"])
        self.assertIn("`pr-175`", body["output"]["summary"])

    def test_a_check_from_another_app_is_not_updated(self):
        other = {"id": 5, "name": "Branch env: deploy + e2e", "app": {"slug": "some-other-app"}}
        _, gh = self.check("--kind", "failure", "--env", "pr-175", existing=[other])
        self.assertEqual(gh.calls[-1][0], "POST")

    def test_conclusions(self):
        expected = {
            "refused": "action_required",
            "docs-only": "success",
            "success": "success",
            "failure": "failure",
            "cancelled": "cancelled",
            "not-deployed": "cancelled",
        }
        for kind, conclusion in expected.items():
            with self.subTest(kind=kind):
                body = pr_report.check_payload(kind, "pr-1")
                self.assertEqual((body["status"], body["conclusion"]), ("completed", conclusion))
        self.assertIn("/deploy-env <full head sha>", pr_report.check_payload("refused")["output"]["summary"])
        self.assertIn("Run workflow", pr_report.check_payload("refused")["output"]["summary"])
        self.assertEqual(
            pr_report.check_payload("docs-only")["output"]["title"], "No deployable change: only docs changed"
        )
        self.assertNotIn("conclusion", pr_report.check_payload("approval", "pr-1"))

    def test_check_refuses_bad_input(self):
        for argv in (
            ["--sha", "abc"],
            ["--kind", "done"],
            ["--kind", "success", "--env", "arn:aws:iam::123456789012:x"],
        ):
            with self.subTest(argv=argv):
                full = {"--sha": SHA, "--kind": "deploying", "--env": "pr-1"}
                full.update(dict(zip(argv[::2], argv[1::2])))
                gh = FakeGitHub()
                self.assertEqual(pr_report.main(["check", *[x for kv in full.items() for x in kv]], call=gh), 1)
                self.assertEqual([c for c in gh.calls if c[0] != "GET"], [])

    def test_docs_only(self):
        def files(*names, prev=None):
            return [{"filename": n, **({"previous_filename": prev} if prev else {})} for n in names]

        cases = [
            (files("README.md", "documentation/cicd-roles.md", "packages/infra/README.md"), True),
            (files("README.md", "packages/infra/src/main.ts"), False),
            (files("documentation/diagrams/x.png"), True),
            (files("docs.md", prev="src/app.py"), False),  # a rename out of code is a code change
            ([], False),  # an empty PR is not "docs only"
        ]
        for listing, expected in cases:
            with self.subTest(listing=listing):
                self.assertIs(pr_report.docs_only(REPO, "1", FakeGitHub(responses=[listing])), expected)

    def test_comment_is_created_once_then_updated_in_place(self):
        gh = FakeGitHub(comments=[{"id": 9, "body": "unrelated", "user": {"login": "someone"}}])
        argv = ["comment", "--pr", "175", "--env", "pr-175", "--kind", "success", "--passed", "13", "--failed", "0"]
        pr_report.main(argv, call=gh)
        self.assertEqual(gh.calls[-1][:2], ("POST", f"/repos/{REPO}/issues/175/comments"))
        body = gh.calls[-1][2]["body"]
        self.assertIn(pr_report.MARKER, body)
        self.assertIn("`pr-175`", body)
        self.assertIn("13 passed, 0 failed", body)
        self.assertIn("/actions/runs/51389608980", body)
        # the second run finds its own sticky comment and edits it
        gh = FakeGitHub(comments=[{"id": 42, "body": body, "user": {"login": "github-actions[bot]"}}])
        pr_report.main(argv, call=gh)
        self.assertEqual(gh.calls[-1][:2], ("PATCH", f"/repos/{REPO}/issues/comments/42"))

    def test_a_marker_from_someone_else_is_not_edited(self):
        forged = {"id": 7, "body": pr_report.MARKER, "user": {"login": "someone"}}
        gh = FakeGitHub(comments=[forged])
        pr_report.main(["comment", "--pr", "175", "--env", "pr-175", "--kind", "failure"], call=gh)
        self.assertEqual(gh.calls[-1][0], "POST")

    def test_comment_without_counts_says_e2e_did_not_run(self):
        body = pr_report.comment_body("pr-175", "failure")
        self.assertIn("e2e: did not run.", body)
        self.assertNotRegex(body, r"arn:aws|[0-9]{12}")

    def test_comment_refuses_bad_input(self):
        for argv in (["--env", "demo", "--kind", "success"], ["--env", "pr-1", "--kind", "ok"]):
            with self.subTest(argv=argv):
                gh = FakeGitHub()
                self.assertEqual(pr_report.main(["comment", "--pr", "1", *argv], call=gh), 1)
                self.assertEqual(gh.calls, [])


class JunitCountsTests(unittest.TestCase):
    def test_recorded_pytest_report(self):
        # recorded from `pytest e2e --junitxml` with no deployment: 1 offline test passed, 9 errored
        path = FIXTURES / "e2e-junit.xml"
        self.assertIn('name="pytest tests"', path.read_text())  # pytest's own wrapper, not a hand-written file
        self.assertEqual(junit_counts.counts(str(path)), {"passed": 1, "failed": 9})

    def test_missing_report_prints_nothing(self):
        self.assertIsNone(junit_counts.counts(str(FIXTURES / "missing.xml")))


# The workflow permission invariants (branch-env.yml least privilege, no pull_request workflow writing checks)
# arrive with those workflows in a later PR.


if __name__ == "__main__":
    unittest.main()
