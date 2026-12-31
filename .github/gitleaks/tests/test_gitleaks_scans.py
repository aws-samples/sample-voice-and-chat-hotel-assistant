"""Regression checks for the PR secret scans in .github/workflows/pr-build.yml.

Each test builds a scratch git repository, puts a fake secret where the scan must
find it, and runs the same gitleaks command the workflow runs. The fake secret is
allowlisted for this file in .gitleaks.toml; scratch paths do not match that
allowlist, so gitleaks must report it there.
"""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
CONFIG = REPO_ROOT / ".gitleaks.toml"
FAKE_AWS_KEY = "AKIAABCDEFGHIJKLMNOP"
FAKE_ACCOUNT_ID = "210987654321"


def run(command, cwd, stdin=None):
    return subprocess.run(command, cwd=cwd, input=stdin, text=True, capture_output=True)


def git(repo, *args):
    result = run(["git", *args], repo)
    if result.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed:\n{result.stderr}")
    return result.stdout.strip()


def gitleaks(repo, *args, stdin=None):
    result = run(
        ["gitleaks", *args, "--config", str(CONFIG), "--redact", "--no-banner"],
        repo,
        stdin=stdin,
    )
    return result.returncode, result.stdout + result.stderr


class GitleaksScanTestCase(unittest.TestCase):
    def setUp(self):
        if shutil.which("gitleaks") is None:
            self.skipTest("gitleaks is not on PATH")
        self.repo = Path(tempfile.mkdtemp(prefix="gitleaks-scan-test-"))
        self.addCleanup(shutil.rmtree, self.repo, ignore_errors=True)
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "user.email", "test@example.com")
        git(self.repo, "config", "user.name", "Test")

    def commit_file(self, path, content, message):
        target = self.repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
        git(self.repo, "add", path)
        git(self.repo, "commit", "-q", "-m", message)


class MergeResolutionScanTest(GitleaksScanTestCase):
    """A secret saved only while resolving a conflict must fail the history scan."""

    def test_merge_only_secret_is_found_with_merge_diffs_enabled(self):
        self.commit_file("conflict.txt", "base\n", "base")
        git(self.repo, "checkout", "-q", "-b", "feature")
        self.commit_file("conflict.txt", "feature\n", "feature edit")
        git(self.repo, "checkout", "-q", "main")
        self.commit_file("conflict.txt", "main\n", "main change")
        base = git(self.repo, "rev-parse", "HEAD")

        git(self.repo, "checkout", "-q", "feature")
        merge = run(["git", "merge", "main"], self.repo)
        self.assertNotEqual(merge.returncode, 0, "the fixture must conflict")
        self.commit_file("conflict.txt", f"resolved with {FAKE_AWS_KEY}\n", "merge main")
        head = git(self.repo, "rev-parse", "HEAD")

        # Positive control: without a merge-diff option the merge patch is skipped,
        # so the secret is absent from everything the scan reads.
        code, output = gitleaks(self.repo, "git", f"--log-opts={base}..{head}")
        self.assertEqual(code, 0, output)
        self.assertIn("no leaks found", output)

        # The workflow's scan must fail on the same range.
        code, output = gitleaks(self.repo, "git", f"--log-opts=-m {base}..{head}")
        self.assertNotEqual(code, 0, output)
        self.assertIn("leaks found", output)


class CommitMessageScanTest(GitleaksScanTestCase):
    """A secret pasted only into a commit message must fail the message scan."""

    def test_message_only_secret_is_found_by_message_scan(self):
        self.commit_file("file.txt", "base\n", "base")
        base = git(self.repo, "rev-parse", "HEAD")
        self.commit_file("file.txt", "change\n", f"clean subject\n\ndeploy key {FAKE_AWS_KEY}\n")
        head = git(self.repo, "rev-parse", "HEAD")

        # Positive control: gitleaks git reads patches, not commit messages.
        code, output = gitleaks(self.repo, "git", f"--log-opts=-m {base}..{head}")
        self.assertEqual(code, 0, output)
        self.assertIn("no leaks found", output)

        # The workflow's message scan must fail on the same range.
        messages = git(self.repo, "log", "--format=%B", f"{base}..{head}")
        code, output = gitleaks(self.repo, "stdin", stdin=messages)
        self.assertNotEqual(code, 0, output)
        self.assertIn("leaks found", output)


class AccountIdRuleTest(unittest.TestCase):
    """The aws-account-id rule flags any standalone 12-digit number, prose included."""

    def setUp(self):
        if shutil.which("gitleaks") is None:
            self.skipTest("gitleaks is not on PATH")
        self.cwd = tempfile.mkdtemp(prefix="gitleaks-account-id-test-")
        self.addCleanup(shutil.rmtree, self.cwd, ignore_errors=True)

    def scan(self, text):
        # -v prints each finding with its RuleID.
        return gitleaks(self.cwd, "stdin", "-v", stdin=text + "\n")

    def test_flags_account_ids(self):
        for text in [
            f"Account {FAKE_ACCOUNT_ID} deploys the stacks.",
            f"The role lives in {FAKE_ACCOUNT_ID}.",
            f"arn:aws:iam::{FAKE_ACCOUNT_ID}:role/deploy",
            f"account_id={FAKE_ACCOUNT_ID}",
            f"{FAKE_ACCOUNT_ID}.dkr.ecr.us-east-1.amazonaws.com/repo",
        ]:
            with self.subTest(text=text):
                code, output = self.scan(text)
                self.assertNotEqual(code, 0, output)
                self.assertIn("aws-account-id", output)

    def test_flags_account_id_right_after_a_placeholder(self):
        # A match must not consume the separator the next ID needs, or a
        # placeholder in front of a real ID would hide it.
        placeholder = "123456789012"
        for text in [
            f"{placeholder} {FAKE_ACCOUNT_ID}",
            f"{placeholder},{FAKE_ACCOUNT_ID}",
            f"{placeholder}\n{FAKE_ACCOUNT_ID}\n{placeholder}",
            f"{placeholder}\n{placeholder}\n{FAKE_ACCOUNT_ID}\n{placeholder}",
            f"{placeholder}\n{placeholder}\n{placeholder}\n{FAKE_ACCOUNT_ID}",
        ]:
            with self.subTest(text=text):
                code, output = self.scan(text)
                self.assertNotEqual(code, 0, output)
                self.assertIn("aws-account-id", output)

    def test_ignores_non_account_numbers(self):
        for text in [
            "arn:aws:iam::123456789012:role/example and 111122223333",
            "Example IDs 000000000000 000000000001 111111111111 555555555555",
            "WhatsApp number +521234567890",
            "epoch ms 1798649330123 and epoch s 1798649330",
            "conversation 550e8400-e29b-41d4-a716-446655440000",
            f"sha deadbeef{FAKE_ACCOUNT_ID}cafe and base64 QUJD{FAKE_ACCOUNT_ID}RUZH",
            f"version 1.{FAKE_ACCOUNT_ID} and id_{FAKE_ACCOUNT_ID}",
        ]:
            with self.subTest(text=text):
                code, output = self.scan(text)
                self.assertEqual(code, 0, output)
                self.assertIn("no leaks found", output)


if __name__ == "__main__":
    unittest.main()
