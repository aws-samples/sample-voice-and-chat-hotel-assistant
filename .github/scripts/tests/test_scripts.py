# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Tests for gate.py, env-name.sh and reap.py. Run: python3 -m unittest discover -s .github/scripts/tests"""

import datetime as dt
import fnmatch
import io
import json
import os
import pathlib
import subprocess
import sys
import types
import unittest
import urllib.error

SCRIPTS = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
import capacity  # noqa: E402
import gate  # noqa: E402
import reap  # noqa: E402

REPO = "aws-samples/sample-voice-and-chat-hotel-assistant"
SHA = "0123456789abcdef0123456789abcdef01234567"
NOW = dt.datetime(2026, 12, 22, tzinfo=dt.timezone.utc)


def mutant(module_file: str, old: str, new: str) -> types.ModuleType:
    """Load a copy of a script with one edit. The anchor must occur exactly once, or the mutation proves nothing."""
    src = (SCRIPTS / module_file).read_text()
    assert src.count(old) == 1, f"mutation anchor {old!r} occurs {src.count(old)} times in {module_file}"
    mod = types.ModuleType("mutant_" + module_file.removesuffix(".py"))
    mod.__file__ = str(SCRIPTS / module_file)
    exec(compile(src.replace(old, new), module_file, "exec"), mod.__dict__)
    return mod


# ---- gate ---------------------------------------------------------------------------------------------------------

def make_get(user="maintainer", utype="User", head_repo=REPO, permission="write", state="open", head=SHA, lookup_error=None):
    def get(path):
        if path.endswith("/permission"):
            if lookup_error:
                raise urllib.error.HTTPError(path, lookup_error, "err", {}, io.BytesIO())
            return {"permission": permission}
        return {"state": state, "user": {"login": user, "type": utype},
                "head": {"sha": head, "repo": {"full_name": head_repo} if head_repo else None}}
    return get


class GateTests(unittest.TestCase):
    def decide(self, mod=gate, sha=SHA, **kw):
        return mod.decide(REPO, "12", sha, get=make_get(**kw))

    def test_same_repo_writer_is_trusted(self):  # positive control
        out = self.decide()
        self.assertEqual(out["trusted"], "true")
        self.assertEqual(out["environment"], "branch-env-auto")
        self.assertEqual(out["head_sha"], SHA)

    def test_render_outputs(self):
        self.assertEqual(gate.render(self.decide()), ["trusted=true", "environment=branch-env-auto", f"head_sha={SHA}", "pr=12",
                         "reason=same-repository PR by a user with write or admin permission"])
        self.assertIn("trusted=false", gate.render(self.decide(head_repo="x/y")))
        for kw in (dict(head_repo="x/y"), dict(user="d[bot]", utype="Bot"), dict(permission="read"), dict(lookup_error=500)):
            self.assertNotIn("unknown", gate.render(self.decide(**kw))[-1])

    def test_admin_is_trusted(self):
        self.assertEqual(self.decide(permission="admin")["trusted"], "true")

    def test_untrusted_cases(self):
        for label, kw in {
            "fork": dict(head_repo="someone/fork"),
            "deleted fork": dict(head_repo=None),
            "read permission": dict(permission="read"),
            "triage permission": dict(permission="triage"),
            "none permission": dict(permission="none"),
            "dependabot": dict(user="dependabot[bot]", utype="Bot", permission="write"),
            "lookup 404 fails closed": dict(lookup_error=404),
        }.items():
            with self.subTest(label):
                out = self.decide(**kw)
                self.assertEqual(out["trusted"], "false")
                self.assertEqual(out["environment"], "branch-env-approval")

    def test_refusals(self):
        for label, kw in {"stale head": dict(head="f" * 40), "closed": dict(state="closed")}.items():
            with self.subTest(label), self.assertRaises(ValueError):
                self.decide(**kw)
        for sha in ["abc1234", SHA.upper(), SHA + "0", "", "main"]:
            with self.subTest(sha), self.assertRaises(ValueError):
                self.decide(sha=sha)
        for n in ["0", "-1", "1a", "", "12345678", "1;rm"]:
            with self.subTest(n), self.assertRaises(ValueError):
                gate.decide(REPO, n, SHA, get=make_get())

    def test_mutations_each_guard_is_load_bearing(self):
        cases = {
            "fork check": ("same_repo = (", "same_repo = True or ("),
            "permission check": ("if permission not in ALLOWED_PERMISSIONS:", "if False:"),
            "bot check": ("elif is_bot:", "elif False:"),
            "fail closed on lookup error": ("reason = \"permission lookup for the author failed\"  # fail closed", "permission = 'write'"),
            "sha pin": ("if head != sha:", "if False:"),
            "open check": ('if pr.get("state") != "open":', "if False:"),
        }
        scenario = {
            "fork check": dict(head_repo="someone/fork"),
            "permission check": dict(permission="read"),
            "bot check": dict(user="dependabot[bot]", utype="Bot"),
            "fail closed on lookup error": dict(lookup_error=500),
            "sha pin": dict(head="f" * 40),
            "open check": dict(state="closed"),
        }
        for name, (old, new) in cases.items():
            with self.subTest(name):
                m = mutant("gate.py", old, new)
                try:
                    out = self.decide(mod=m, **scenario[name])
                except ValueError:
                    self.fail(f"mutant '{name}' was still refused")
                self.assertEqual(out["trusted"], "true", f"mutant '{name}' should wrongly trust or accept")


# ---- env-name -----------------------------------------------------------------------------------------------------

class EnvNameTests(unittest.TestCase):
    def run_sh(self, *args):
        return subprocess.run([str(SCRIPTS / "env-name.sh"), *args], capture_output=True, text=True)

    def test_names(self):
        self.assertEqual(self.run_sh("pr", "123").stdout, "pr-123\n")
        self.assertEqual(self.run_sh("stack", "pms", "pr", "123").stdout, "pr-123-HotelPmsStack\n")
        self.assertEqual(self.run_sh("stack", "va", "pr", "123").stdout, "pr-123-VirtualAssistantStack\n")
        # deploy order: PMS exports what VA imports
        self.assertEqual(self.run_sh("stacks", "pr", "123").stdout, "pr-123-HotelPmsStack pr-123-VirtualAssistantStack\n")

    def test_stack_names_match_the_reaper(self):
        names = self.run_sh("stacks", "pr", "9999999").stdout.split()
        self.assertEqual(len(names), 2)
        for name in names:
            self.assertRegex(name, reap.STACK_RE)
        # the reaper deletes in the reverse of deploy order
        self.assertEqual(names[::-1], reap.env_stacks(9999999))

    def test_rejects_bad_numbers(self):
        for bad in ["", "0", "01", "abc", "1 2", "12345678", "1;id", "-5"]:
            for args in (("pr", bad), ("stack", "pms", "pr", bad), ("stack", "va", "pr", bad), ("stacks", "pr", bad)):
                with self.subTest(args=args):
                    r = self.run_sh(*args)
                    self.assertEqual(r.returncode, 2)
                    self.assertEqual(r.stdout, "")

    def test_rejects_bad_usage(self):
        for args in (("stack", "pr", "1"), ("stack", "x", "pr", "1"), ("stacks", "1"), ("nope",), ()):
            with self.subTest(args=args):
                r = self.run_sh(*args)
                self.assertEqual((r.returncode, r.stdout), (2, ""))


# ---- reap ---------------------------------------------------------------------------------------------------------

PMS, VA = "HotelPmsStack", "VirtualAssistantStack"


def stack(name, env=None, pr=None, age_days=1, repo=REPO):
    given = {"cicd:env": env, "cicd:pr": pr, "cicd:repo": repo if env else None}
    tags = [{"Key": k, "Value": v} for k, v in given.items() if v]
    return {"StackName": name, "Tags": tags, "Outputs": [], "CreationTime": (NOW - dt.timedelta(days=age_days)).isoformat()}


def pr_stack(n, suffix, **kw):
    return stack(f"pr-{n}-{suffix}", env=f"pr-{n}", pr=str(n), **kw)


def pr_env(n, **kw):
    """Both stacks of environment pr-<n>, PMS listed first so the delete order cannot come from the listing."""
    return [pr_stack(n, PMS, **kw), pr_stack(n, VA, **kw)]


def envs(count):
    return [s for n in range(1, count + 1) for s in pr_env(n)]


def deleted(aws):
    return [c[3] for c in aws.mutating if c[1] == "delete-stack"]


# The demo stacks carry cicd:env=pr-7 on purpose (a tagging mistake) and are old: only the name guard saves them.
DEMO = [stack(PMS, env="pr-7", pr="7", age_days=400), stack(VA, env="pr-7", pr="7", age_days=400)]
LOOKALIKE = stack(f"pr-7-{VA}-extra", env="pr-7", pr="7", age_days=400)


class FakeAws:
    def __init__(self, stacks, fail_wait=False, log_groups=(), logs_denied=False):
        self.stacks, self.calls, self.fail_wait = stacks, [], fail_wait
        self.log_groups, self.logs_denied, self.gone = list(log_groups), logs_denied, set()

    def __call__(self, *args):
        self.calls.append(args)
        if args[:2] == ("cloudformation", "delete-stack") and not self.fail_wait:
            self.gone.add(args[args.index("--stack-name") + 1])
        if args[0] == "logs" and self.logs_denied:
            raise subprocess.CalledProcessError(254, "aws", stderr="An error occurred (AccessDeniedException)")
        if args[:2] == ("logs", "describe-log-groups"):
            prefix = args[args.index("--log-group-name-prefix") + 1]
            return {"logGroups": [{"logGroupName": g} for g in self.log_groups if g.startswith(prefix)]}
        if args[:2] == ("logs", "delete-log-group"):
            self.log_groups.remove(args[args.index("--log-group-name") + 1])
            return {}
        if args[:2] == ("cloudformation", "describe-stacks"):
            if "--stack-name" in args:  # like the CLI: one stack, or a ValidationError when it does not exist
                name = args[args.index("--stack-name") + 1]
                found = [s for s in self.stacks if s["StackName"] == name and name not in self.gone]
                if not found:
                    raise subprocess.CalledProcessError(
                        254, "aws", stderr=f"An error occurred (ValidationError): Stack with id {name} does not exist"
                    )
                return {"Stacks": found}
            return {"Stacks": self.stacks}
        if args[:2] == ("cloudformation", "wait") and self.fail_wait:
            raise subprocess.CalledProcessError(255, "aws", stderr="Waiter failed")
        return {}

    @property
    def mutating(self):
        reads = {("cloudformation", "describe-stacks"), ("logs", "describe-log-groups")}
        return [c for c in self.calls if c[:2] not in reads]


def deleted_log_groups(aws):
    return [c[3] for c in aws.mutating if c[1] == "delete-log-group"]


class ReapBase:
    def go(self, stacks, open_prs, argv=(), mod=reap, env=None, **kw):
        aws, logs = FakeAws(stacks, **kw), []
        old = {k: os.environ.pop(k, None) for k in ("REAP_ARMED", "REAP_MAX", "REAP_PER_RUN")}
        os.environ.update(env or {})
        try:
            rc = mod.main(["--repo", REPO, *argv], aws=aws, prs=lambda r: set(open_prs), now=NOW, log=logs.append)
        finally:
            for k in old:
                os.environ.pop(k, None)
                if old[k] is not None:
                    os.environ[k] = old[k]
        return rc, aws, "\n".join(logs)


class ReapTests(ReapBase, unittest.TestCase):
    def test_plan_only_by_default_deletes_nothing(self):
        rc, aws, log = self.go(pr_env(1), open_prs=[])
        self.assertEqual(rc, 0)
        self.assertEqual(aws.mutating, [])
        self.assertIn(f"would delete pr-1 (pr-1-{VA}, pr-1-{PMS})", log)

    def test_armed_deletes_closed_env_va_first_then_pms(self):  # positive control with the demo present
        rc, aws, _ = self.go([*DEMO, LOOKALIKE, *pr_env(1), *pr_env(2)], open_prs=[2], argv=["--armed"])
        self.assertEqual(rc, 0)
        self.assertEqual(aws.mutating, [
            ("cloudformation", "delete-stack", "--stack-name", f"pr-1-{VA}"),
            ("cloudformation", "wait", "stack-delete-complete", "--stack-name", f"pr-1-{VA}"),
            ("cloudformation", "delete-stack", "--stack-name", f"pr-1-{PMS}"),
            ("cloudformation", "wait", "stack-delete-complete", "--stack-name", f"pr-1-{PMS}"),
        ])

    def test_pms_kept_when_va_delete_fails(self):
        # PMS cannot go while VA imports its exports; trying would only bury the first error
        rc, aws, log = self.go(pr_env(1), [], argv=["--armed"], fail_wait=True)
        self.assertEqual(rc, 1)
        self.assertEqual(deleted(aws), [f"pr-1-{VA}"])
        self.assertIn("FAILED to delete", log)

    def test_half_deleted_env_is_finished(self):
        # a run that deleted VA and then failed on PMS leaves PMS alone; the next run finishes it
        rc, aws, _ = self.go([pr_stack(1, PMS)], [], argv=["--armed"])
        self.assertEqual((rc, deleted(aws)), (0, [f"pr-1-{PMS}"]))

    def test_env_var_arms_and_plan_only_flag_wins(self):
        _, aws, _ = self.go(pr_env(1), [], env={"REAP_ARMED": "1"})
        self.assertTrue(aws.mutating)
        _, aws, _ = self.go(pr_env(1), [], argv=["--plan-only"], env={"REAP_ARMED": "1"})
        self.assertEqual(aws.mutating, [])

    def test_ttl(self):
        _, aws, log = self.go([*pr_env(1, age_days=15), *pr_env(2, age_days=13)], open_prs=[1, 2], argv=["--armed"])
        self.assertIn("older than 14 days", log)
        self.assertEqual(deleted(aws), [f"pr-1-{VA}", f"pr-1-{PMS}"])

    def test_ttl_counts_from_the_older_stack(self):
        # VA recreated yesterday, PMS created 15 days ago: the environment is 15 days old
        _, aws, _ = self.go([pr_stack(1, PMS, age_days=15), pr_stack(1, VA, age_days=1)], open_prs=[1], argv=["--armed"])
        self.assertEqual(deleted(aws), [f"pr-1-{VA}", f"pr-1-{PMS}"])

    def test_demo_never_touched_even_when_all_prs_closed(self):
        _, aws, log = self.go([*DEMO, LOOKALIKE], open_prs=[], argv=["--armed"])
        self.assertEqual(aws.mutating, [])
        self.assertNotIn("REFUSED", log)

    def test_round_trip_guard_refuses_and_fails_run(self):
        bad = [
            stack(f"pr-3-{VA}", env="pr-3", pr="4"),
            stack(f"pr-5-{PMS}", env="pr-6", pr="5"),
            stack(f"pr-8-{VA}"),  # untagged
        ]
        rc, aws, log = self.go(bad, open_prs=[], argv=["--armed"])
        self.assertEqual(rc, 1)
        self.assertEqual(aws.mutating, [])
        self.assertEqual(log.count("REFUSED"), 3)

    def test_one_refused_stack_refuses_its_sibling(self):
        stacks = [pr_stack(3, PMS), stack(f"pr-3-{VA}", env="pr-3", pr="3", repo="someone/fork"), *pr_env(1)]
        rc, aws, log = self.go(stacks, open_prs=[], argv=["--armed"])
        self.assertEqual(rc, 1)
        self.assertEqual(log.count("REFUSED"), 1)
        # positive control: the healthy env in the same run is still deleted; pr-3's well-tagged PMS is not
        self.assertEqual(deleted(aws), [f"pr-1-{VA}", f"pr-1-{PMS}"])

    def test_round_trip_guard_refuses_another_repository(self):
        foreign = [
            stack(f"pr-3-{VA}", env="pr-3", pr="3", repo="someone/fork"),
            stack(f"pr-4-{VA}", env="pr-4", pr="4", repo=None),  # no cicd:repo tag
        ]
        rc, aws, log = self.go(foreign + pr_env(1), open_prs=[], argv=["--armed"])
        self.assertEqual(rc, 1)
        self.assertEqual(log.count("REFUSED"), 2)
        self.assertIn("cicd:repo='someone/fork'", log)
        self.assertEqual(deleted(aws), [f"pr-1-{VA}", f"pr-1-{PMS}"])

    def test_max_guard_counts_environments_and_acts_on_nothing(self):
        rc, aws, log = self.go(envs(6), open_prs=[], argv=["--armed"])  # 6 envs, 12 stacks
        self.assertEqual(rc, 1)
        self.assertEqual(aws.mutating, [])
        self.assertIn("REAP_MAX", log)
        # 5 envs is 10 stacks and is within REAP_MAX=5: environments count, not stacks
        rc, aws, log = self.go(envs(5), open_prs=[], argv=["--armed"], env={"REAP_PER_RUN": "5"})
        self.assertEqual(rc, 0, log)
        self.assertEqual(len(deleted(aws)), 10)

    def test_per_run_cap_defers_the_rest(self):
        rc, aws, log = self.go(envs(4), open_prs=[], argv=["--armed"])
        self.assertEqual(rc, 0)
        self.assertEqual(deleted(aws), [f"pr-1-{VA}", f"pr-1-{PMS}", f"pr-2-{VA}", f"pr-2-{PMS}"])
        self.assertIn("pr-3 deferred to the next run", log)
        self.assertIn("deferred=2", log)
        _, aws, _ = self.go(envs(4), open_prs=[], argv=["--armed"], env={"REAP_PER_RUN": "1"})
        self.assertEqual(deleted(aws), [f"pr-1-{VA}", f"pr-1-{PMS}"])

    def test_mutations_each_guard_is_load_bearing(self):
        def broke(mod_edit, stacks, open_prs, argv=("--armed",), env=None, check=None, **kw):
            m = mutant("reap.py", *mod_edit)
            _, aws, _ = self.go(stacks, open_prs, argv=list(argv), mod=m, env=env, **kw)
            self.assertTrue(check(aws), f"mutant {mod_edit[0]!r} did not break the guard")

        # name guard, two layers: STACK_RE decides what is enumerated, and only names from env_stacks() are deleted.
        # Each layer alone keeps the lookalike; with both loosened a stack whose tags happen to agree is deleted.
        loose_re = ('STACK_RE = re.compile(r"^pr-([0-9]+)-(VirtualAssistantStack|HotelPmsStack)$")',
                    'STACK_RE = re.compile(r"^pr-([0-9]+)-(VirtualAssistantStack|HotelPmsStack).*$")')
        loose_names = ("ordered = [name for name in env_stacks(n) if name in names]", "ordered = sorted(names)")
        for edit in (loose_re, loose_names):
            _, aws, _ = self.go([LOOKALIKE], [], argv=["--armed"], mod=mutant("reap.py", *edit))
            self.assertEqual(aws.mutating, [], f"one loosened layer ({edit[1]!r}) already deletes the lookalike")
        src = (SCRIPTS / "reap.py").read_text()
        both = types.ModuleType("mutant_reap_both")
        exec(compile(src.replace(*loose_re).replace(*loose_names), "reap.py", "exec"), both.__dict__)
        _, aws, _ = self.go([LOOKALIKE], [], argv=["--armed"], mod=both)
        self.assertEqual(deleted(aws), [LOOKALIKE["StackName"]], "both layers loosened should delete the lookalike")
        guard = 'if tags.get(TAG_ENV) != f"pr-{n}" or tags.get(TAG_PR) != str(n):'
        broke((guard, "if False:"), [stack(f"pr-3-{VA}", env="pr-3", pr="4")], [], check=lambda a: bool(a.mutating))
        broke((guard, 'if tags.get(TAG_ENV) != f"pr-{n}":'),
              [stack(f"pr-3-{VA}", env="pr-3", pr="4")], [], check=lambda a: bool(a.mutating))
        broke((guard, "if tags.get(TAG_PR) != str(n):"),
              [stack(f"pr-5-{VA}", env="pr-6", pr="5")], [], check=lambda a: bool(a.mutating))
        # repo guard: without it a stack another repository deployed into the account is reaped
        broke(("elif tags.get(TAG_REPO) != repo:", "elif False:"),
              [stack(f"pr-3-{VA}", env="pr-3", pr="3", repo="someone/fork")], [], check=lambda a: bool(a.mutating))
        broke(('TAG_REPO, TAG_ENV, TAG_PR = "cicd:repo", "cicd:env", "cicd:pr"',
               'TAG_REPO, TAG_ENV, TAG_PR = "cicd:repository", "cicd:env", "cicd:pr"'),
              pr_env(1), [], check=lambda a: not a.mutating)
        # sibling refusal: without it the well-tagged PMS of a half-refused env is deleted
        broke(("        if bad:\n", "        if False:\n"),
              [pr_stack(3, PMS), stack(f"pr-3-{VA}", env="pr-3", pr="3", repo="someone/fork")], [],
              check=lambda a: bool(a.mutating))
        broke(("if len(reap) > limit:", "if False:"), envs(6), [], check=lambda a: bool(a.mutating))
        broke(('armed = (args.armed or os.environ.get("REAP_ARMED") == "1") and not args.plan_only', "armed = True"),
              pr_env(1), [], argv=(), check=lambda a: bool(a.mutating))
        broke(("elif now - min(_created(s) for s in members) > dt.timedelta(days=ttl_days):", "elif False:"),
              pr_env(1, age_days=30), [1], check=lambda a: not a.mutating)
        broke(("if n not in open_prs:", "if False:"), pr_env(1), [], check=lambda a: not a.mutating)
        # per-run cap: without it every candidate is deleted in one run, past the role session
        broke(("now_batch, deferred = reap[:per_run], reap[per_run:]", "now_batch, deferred = reap, []"),
              envs(4), [], check=lambda a: len(deleted(a)) == 8)
        # order: PMS first would fail on the export VA still imports
        broke(('STACKS = ("VirtualAssistantStack", "HotelPmsStack")', 'STACKS = ("HotelPmsStack", "VirtualAssistantStack")'),
              pr_env(1), [], check=lambda a: deleted(a)[0] == f"pr-1-{PMS}")
        # stop at the first failure: without it PMS is attempted while VA still exists
        broke(("            return False\n        log(f\"reap: deleted {name}\")",
               "            continue\n        log(f\"reap: deleted {name}\")"),
              pr_env(1), [], fail_wait=True, check=lambda a: f"pr-1-{PMS}" in deleted(a))


# Real leftovers seen after destroying pr-9001 and pr-9002, plus neighbours the cleanup must not touch.
LEFTOVER_PR1 = [
    f"/aws/lambda/pr-1-{PMS}-HotelPmsApiHandler22D02995-7K0zuK4Y9UOR",
    f"/aws/lambda/pr-1-{VA}-delete-processed-messages",
    "/aws/vendedlogs/bedrock-agentcore/pr-1-HotelAssistantMCP",
    "/aws/bedrock-agentcore/runtimes/pr1HotelPmsStack_HotelAssistantMCP_7AE130A5-3wqzn65rNI-DEFAULT",
    "/aws/bedrock-agentcore/runtimes/pr_1_VirtualAssistantRuntime-POhaJSE6MY-DEFAULT",
    # recreated by the custom-resource providers during the stack delete (seen on pr-83 and pr-87)
    f"pr-1-{PMS}-CustomCDKBucketDeployment8693BB64968944B69AAFB0CC9EB8756COwnedLogGroupC70E1B9F-X7OebtXB4byg",
    f"pr-1-{PMS}-CustomS3AutoDeleteObjectsCustomResourceProviderHandlerOwnedLogGroupA9A85E86-uf4JGBmIBz8M",
    f"pr-1-{VA}-AWS679f53fac002430cb0da5b7982bd2287OwnedLogGroup90DD8AD0-fIQSBrJ9AFCH",
]
NOT_PR1 = [
    f"/aws/lambda/pr-12-{PMS}-HotelPmsApiHandler22D02995-AAAA",
    "/aws/bedrock-agentcore/runtimes/pr12HotelPmsStack_HotelAssistantMCP_1-DEFAULT",
    "/aws/bedrock-agentcore/runtimes/pr_12_VirtualAssistantRuntime-X-DEFAULT",
    f"/aws/lambda/{PMS}-HotelPmsApiHandler22D02995-DEMO",  # the demo
    "/aws/bedrock-agentcore/runtimes/HotelPmsStack_HotelAssistantMCP_1-DEFAULT",
    "/aws/lambda/pr-1-other-app-handler",
    # cut by CloudFormation, outside the role's grant: left alone (see log_group_prefixes)
    "/aws/lambda/pr-1-VirtualAssistantS-AWS679f53fac002430cb0da5-fhMV3kH3c2u2",
    "/aws/vendedlogs/bedrock-agentcore/pr-12-HotelAssistantMCP",
    f"pr-12-{PMS}-CustomS3AutoDeleteObjectsCustomResourceProviderHandlerOwnedLogGroupA9A85E86-AAAA",
    f"pr-12-{VA}-AWS679f53fac002430cb0da5b7982bd2287OwnedLogGroup90DD8AD0-AAAA",
    f"{PMS}-CustomS3AutoDeleteObjectsCustomResourceProviderHandlerOwnedLogGroupA9A85E86-DEMO",  # the demo
    f"{VA}-AWS679f53fac002430cb0da5b7982bd2287OwnedLogGroup90DD8AD0-DEMO",  # the demo
    "pr-1-OtherStack-SomethingOwnedLogGroup-AAAA",
]


class LeftoverLogGroupTests(ReapBase, unittest.TestCase):
    def test_deleted_after_both_stacks_and_only_pr1(self):
        rc, aws, log = self.go([*pr_env(1), *pr_env(12)], open_prs=[12], argv=["--armed"],
                               log_groups=LEFTOVER_PR1 + NOT_PR1)
        self.assertEqual(rc, 0, log)
        self.assertEqual(sorted(deleted_log_groups(aws)), sorted(LEFTOVER_PR1))
        last_stack = max(i for i, c in enumerate(aws.mutating) if c[1] == "delete-stack")
        first_group = min(i for i, c in enumerate(aws.mutating) if c[1] == "delete-log-group")
        self.assertLess(last_stack, first_group)  # only after both stacks are gone

    def test_pr_flag_cleans_too(self):
        rc, aws, _ = self.go(pr_env(1), [], argv=["--armed", "--pr", "1"], log_groups=LEFTOVER_PR1 + NOT_PR1)
        self.assertEqual((rc, sorted(deleted_log_groups(aws))), (0, sorted(LEFTOVER_PR1)))

    def test_kept_when_a_stack_delete_fails(self):
        rc, aws, _ = self.go(pr_env(1), [], argv=["--armed"], fail_wait=True, log_groups=LEFTOVER_PR1)
        self.assertEqual((rc, deleted_log_groups(aws)), (1, []))
        self.assertNotIn(("logs", "describe-log-groups"), [c[:2] for c in aws.calls])

    def test_plan_only_touches_no_log_group(self):
        _, aws, _ = self.go(pr_env(1), [], log_groups=LEFTOVER_PR1)
        self.assertEqual(aws.mutating, [])

    def test_missing_permission_is_a_warning(self):
        rc, aws, log = self.go(pr_env(1), [], argv=["--armed"], logs_denied=True, log_groups=LEFTOVER_PR1)
        self.assertEqual(rc, 0, log)
        self.assertEqual(deleted(aws), [f"pr-1-{VA}", f"pr-1-{PMS}"])
        self.assertIn("WARNING could not list the log groups under /aws/lambda/pr-1-", log)

    def test_rerun_after_stacks_are_gone_cleans_only_this_env(self):
        rc, aws, log = self.go([*DEMO], [], argv=["--armed", "--pr", "1"], log_groups=LEFTOVER_PR1 + NOT_PR1)
        self.assertEqual((rc, sorted(deleted_log_groups(aws))), (0, sorted(LEFTOVER_PR1)), log)
        self.assertNotIn("delete-stack", [c[1] for c in aws.mutating])

    def test_rerun_leaves_an_open_prs_log_groups_alone(self):
        rc, aws, _ = self.go([], [1], argv=["--armed", "--pr", "1"], log_groups=LEFTOVER_PR1)
        self.assertEqual((rc, aws.mutating), (0, []))

    def test_rerun_plan_only_touches_no_log_group(self):
        rc, aws, _ = self.go([], [], argv=["--pr", "1"], log_groups=LEFTOVER_PR1)
        self.assertEqual((rc, aws.mutating), (0, []))

    def test_prefixes_stay_inside_the_role_grant(self):
        for n in (1, 9999999):
            for prefix in reap.log_group_prefixes(n):
                # any name under the prefix must match a granted pattern; the prefix plus a sample tail stands in
                with self.subTest(prefix=prefix):
                    self.assertTrue(any(fnmatch.fnmatchcase(prefix + "x-DEFAULT", g) for g in reap.LOG_GROUP_GRANTS))
        for name in LEFTOVER_PR1:
            self.assertTrue(any(fnmatch.fnmatchcase(name, g) for g in reap.LOG_GROUP_GRANTS), name)

    def test_one_denied_delete_does_not_stop_the_rest(self):
        class DenyOne(FakeAws):
            def __call__(self, *args):
                if args[:2] == ("logs", "delete-log-group") and args[3] == LEFTOVER_PR1[0]:
                    self.calls.append(args)
                    raise subprocess.CalledProcessError(254, "aws", stderr="AccessDeniedException")
                return super().__call__(*args)

        aws, logs = DenyOne(pr_env(1), log_groups=LEFTOVER_PR1), []
        rc = reap.main(["--repo", REPO, "--armed", "--pr", "1"], aws=aws, prs=lambda r: set(), now=NOW, log=logs.append)
        self.assertEqual(rc, 0)
        self.assertEqual(aws.log_groups, [LEFTOVER_PR1[0]])
        self.assertIn(f"WARNING could not delete log group {LEFTOVER_PR1[0]}", "\n".join(logs))

    def test_prefixes_end_in_a_non_digit(self):
        for prefix in reap.log_group_prefixes(1):
            self.assertFalse(prefix[-1].isdigit(), prefix)
            self.assertIn("1", prefix)

    def test_recheck_mutation(self):
        # without the startswith re-check, a listing that returns another environment's group would delete it
        m = mutant("reap.py", "if not name.startswith(prefix):", "if False:")

        class Sloppy(FakeAws):
            def __call__(self, *args):
                if args[:2] == ("logs", "describe-log-groups"):
                    self.calls.append(args)
                    return {"logGroups": [{"logGroupName": g} for g in self.log_groups]}
                return super().__call__(*args)

        for mod, expected in ((reap, sorted(LEFTOVER_PR1)), (m, None)):
            aws, logs = Sloppy(pr_env(1), log_groups=LEFTOVER_PR1 + NOT_PR1), []
            mod.main(["--repo", REPO, "--armed", "--pr", "1"], aws=aws, prs=lambda r: set(), now=NOW, log=logs.append)
            got = sorted(set(deleted_log_groups(aws)))
            if expected is not None:
                self.assertEqual(got, expected)
            else:
                self.assertTrue(set(NOT_PR1) & set(got))  # the mutant deletes a neighbour, so the check matters


class LateLogsAws(FakeAws):
    """A stack delete that fails while late access logs keep landing in the logs bucket.

    `late` logs arrive one per delete attempt of `stack_name`: an attempt fails while the bucket holds any object.
    """

    def __init__(self, stacks, late=1, bucket="pr-1-virtualassistantstack-accesslogsbucket9c4d-abc",
                 status="DELETE_FAILED", stack_name=f"pr-1-{VA}"):
        super().__init__(stacks)
        self.bucket, self.status, self.late, self.objects, self.stack_name = bucket, status, late, [], stack_name

    def __call__(self, *args):
        self.calls.append(args)
        name = args[args.index("--stack-name") + 1] if "--stack-name" in args else None
        if args[:2] == ("cloudformation", "describe-stacks"):
            return {"Stacks": [s for s in self.stacks if name in (None, s["StackName"])]}
        if args[:2] == ("cloudformation", "delete-stack") and name == self.stack_name and self.late > 0:
            self.late -= 1
            self.objects.append({"Key": f"logs-{self.late}", "VersionId": f"v{self.late}"})
        if args[:2] == ("cloudformation", "wait") and name == self.stack_name and self.objects:
            raise subprocess.CalledProcessError(255, "aws", stderr="Waiter StackDeleteComplete failed: DELETE_FAILED")
        if args[:2] == ("cloudformation", "describe-stack-resources"):
            return {"StackResources": [
                {"ResourceType": "AWS::S3::Bucket", "ResourceStatus": self.status, "PhysicalResourceId": self.bucket},
                {"ResourceType": "AWS::Lambda::Function", "ResourceStatus": "DELETE_FAILED", "PhysicalResourceId": "x"},
            ]}
        if args[:2] == ("s3api", "list-object-versions"):
            return {"Versions": list(self.objects)}
        if args[:2] == ("s3api", "delete-objects"):
            gone = {o["VersionId"] for o in json.loads(args[args.index("--delete") + 1])["Objects"]}
            self.objects = [o for o in self.objects if o["VersionId"] not in gone]
        return {}


class LateAccessLogTests(unittest.TestCase):
    def run_reap(self, aws, mod=reap):
        sleeps, logs = [], []
        rc = mod.main(["--repo", REPO, "--armed", "--pr", "1"], aws=aws, prs=lambda r: set(), now=NOW,
                      log=logs.append, sleep=sleeps.append)
        return rc, sleeps, "\n".join(logs)

    def test_late_log_is_emptied_and_both_deletes_finish_on_the_first_run(self):
        aws = LateLogsAws(pr_env(1), late=2)  # two VA attempts each meet a fresh late log
        rc, sleeps, log = self.run_reap(aws)
        self.assertEqual(rc, 0, log)
        self.assertEqual(deleted(aws), [f"pr-1-{VA}"] * 3 + [f"pr-1-{PMS}"])
        self.assertEqual(sleeps, [reap.SETTLE_SECONDS, reap.SETTLE_SECONDS])  # waits for delivery before emptying
        self.assertEqual(aws.objects, [])

    def test_late_log_in_the_pms_bucket(self):
        aws = LateLogsAws(pr_env(1), late=1, bucket="pr-1-hotelpmsstack-accesslogsbucket83a1-xyz", stack_name=f"pr-1-{PMS}")
        rc, _, log = self.run_reap(aws)
        self.assertEqual(rc, 0, log)
        self.assertEqual(deleted(aws), [f"pr-1-{VA}", f"pr-1-{PMS}", f"pr-1-{PMS}"])

    def test_clean_delete_does_not_wait(self):
        rc, sleeps, _ = self.run_reap(LateLogsAws(pr_env(1), late=0))
        self.assertEqual((rc, sleeps), (0, []))

    def test_gives_up_after_the_attempt_limit(self):
        aws = LateLogsAws(pr_env(1), late=99)
        rc, _, _ = self.run_reap(aws)
        self.assertEqual(rc, 1)
        self.assertEqual(deleted(aws), [f"pr-1-{VA}"] * reap.DELETE_ATTEMPTS)  # PMS never attempted

    def test_never_empties_a_bucket_outside_the_stack(self):
        for bucket in ("virtualassistantstack-accesslogsbucket-demo", "pr-12-virtualassistantstack-accesslogs",
                       "pr-1-hotelpmsstack-accesslogsbucket-sibling", "x"):
            with self.subTest(bucket=bucket):
                aws = LateLogsAws(pr_env(1), late=1, bucket=bucket)
                rc, _, _ = self.run_reap(aws)
                self.assertEqual(rc, 1)
                self.assertFalse([c for c in aws.calls if c[0] == "s3api"])

    def test_bucket_names_truncated_by_cloudformation_qualify(self):
        # CloudFormation lower-cases the stack name and shortens it to fit the logical id
        for bucket in ("pr-1-virtualassist-accesslogsbucket6fcac-jptmqhwsebby",
                       "pr-1-virtualassistantstac-gatewayspecsbucket7b6df88a-trnj9xk505kd"):
            with self.subTest(bucket=bucket):
                aws = LateLogsAws(pr_env(1), late=1, bucket=bucket)
                rc, _, log = self.run_reap(aws)
                self.assertEqual(rc, 0, log)
                self.assertTrue([c for c in aws.calls if c[1] == "delete-objects"])

    def test_only_buckets_that_failed_to_delete(self):
        aws = LateLogsAws(pr_env(1), late=1, status="DELETE_COMPLETE")
        rc, _, _ = self.run_reap(aws)
        self.assertEqual(rc, 1)
        self.assertFalse([c for c in aws.calls if c[0] == "s3api"])

    def test_mutations(self):
        # without the retry loop the first late log fails the run again
        m = mutant("reap.py", "for attempt in range(1, DELETE_ATTEMPTS + 1):", "for attempt in range(1, 2):")
        self.assertEqual(self.run_reap(LateLogsAws(pr_env(1), late=1), mod=m)[0], 1)
        # without the name guard a bucket of another stack would be emptied
        m = mutant("reap.py", 'and (r.get("PhysicalResourceId") or "").startswith(prefix)', "")
        aws = LateLogsAws(pr_env(1), late=1, bucket="virtualassistantstack-accesslogsbucket-demo")
        self.run_reap(aws, mod=m)
        self.assertTrue([c for c in aws.calls if c[0] == "s3api"], "mutant should reach the demo bucket")
        # without the suffix letters, the sibling stack's bucket would qualify
        m = mutant("reap.py", 'prefix = f"pr-{m.group(1)}-{m.group(2).lower()[:5]}"', 'prefix = f"pr-{m.group(1)}-"')
        aws = LateLogsAws(pr_env(1), late=1, bucket="pr-1-hotelpmsstack-accesslogsbucket-sibling")
        self.run_reap(aws, mod=m)
        self.assertTrue([c for c in aws.calls if c[0] == "s3api"], "mutant should reach the sibling's bucket")
        # without waiting, emptying races the remaining deliveries
        m = mutant("reap.py", "            sleep(SETTLE_SECONDS)\n", "")
        self.assertEqual(self.run_reap(LateLogsAws(pr_env(1), late=1), mod=m)[1], [])


class SinglePrAndCapacityTests(ReapBase, unittest.TestCase):
    def test_pr_flag_reaps_only_that_closed_pr(self):
        rc, aws, _ = self.go([*DEMO, *pr_env(1), *pr_env(2)], open_prs=[], argv=["--armed", "--pr", "2"])
        self.assertEqual(rc, 0)
        self.assertEqual(deleted(aws), [f"pr-2-{VA}", f"pr-2-{PMS}"])

    def test_pr_flag_is_plan_only_unless_armed_and_keeps_open_pr(self):
        _, aws, _ = self.go(pr_env(2), open_prs=[], argv=["--pr", "2"])
        self.assertEqual(aws.mutating, [])
        _, aws, _ = self.go(pr_env(2), open_prs=[2], argv=["--armed", "--pr", "2"])
        self.assertEqual(aws.mutating, [])

    def test_pr_flag_keeps_tag_guard_and_unknown_pr(self):
        rc, aws, _ = self.go([stack(f"pr-3-{VA}", env="pr-3", pr="4"), pr_stack(3, PMS)], [], argv=["--armed", "--pr", "3"])
        self.assertEqual((rc, aws.mutating), (1, []))
        rc, aws, _ = self.go(DEMO, [], argv=["--armed", "--pr", "7"])
        self.assertEqual((rc, aws.mutating), (0, []))

    def test_pr_flag_finishes_a_half_deleted_env(self):
        rc, aws, _ = self.go([pr_stack(2, PMS)], [], argv=["--armed", "--pr", "2"])
        self.assertEqual((rc, deleted(aws)), (0, [f"pr-2-{PMS}"]))

    def test_pr_flag_mutation(self):
        m = mutant("reap.py",
                   'stacks = [s for name in env_stacks(args.pr) for s in describe_stack(name, aws) if s["StackName"] == name]',
                   "stacks = list_stacks(aws)")
        _, aws, _ = self.go([*pr_env(1), *pr_env(2)], [], argv=["--armed", "--pr", "2"], mod=m)
        self.assertEqual(len(deleted(aws)), 4)

    def test_pr_flag_for_a_pr_without_an_environment_is_a_green_no_op(self):
        # a close notice for a PR that never had an environment: listing every stack is not needed (or allowed)
        rc, aws, log = self.go([*DEMO, *pr_env(1)], [], argv=["--armed", "--pr", "172"])
        self.assertEqual((rc, aws.mutating), (0, []))
        self.assertIn("no stack for PR 172", log)
        self.assertEqual([c for c in aws.calls if c[:2] == ("cloudformation", "describe-stacks")], [
            ("cloudformation", "describe-stacks", "--stack-name", f"pr-172-{VA}"),
            ("cloudformation", "describe-stacks", "--stack-name", f"pr-172-{PMS}"),
        ])

    def test_pr_flag_other_describe_errors_still_fail(self):
        def denied(*args):
            raise subprocess.CalledProcessError(254, "aws", stderr="An error occurred (AccessDenied)")
        with self.assertRaises(subprocess.CalledProcessError):
            reap.main(["--repo", REPO, "--armed", "--pr", "3"], aws=denied, prs=lambda r: set(), now=NOW, log=print)

    def test_run_aws_prints_masked_stderr(self):
        fake = types.SimpleNamespace(
            returncode=254, stdout="",
            stderr="User: arn:aws:sts::123456789012:assumed-role/R/s is not authorized on account 123456789012",
        )
        err = io.StringIO()
        old_run, old_err = reap.subprocess.run, sys.stderr
        reap.subprocess.run, sys.stderr = (lambda *a, **k: fake), err
        try:
            with self.assertRaises(subprocess.CalledProcessError):
                reap.run_aws("cloudformation", "describe-stacks")
        finally:
            reap.subprocess.run, sys.stderr = old_run, old_err
        out = err.getvalue()
        self.assertIn("not authorized", out)  # positive control: the CLI's message is shown
        self.assertNotIn("123456789012", out)
        self.assertNotIn("arn:aws:sts", out)

    # Correctly tagged neighbours for the capacity count: the demo, and another repository's branch env.
    CAP_DEMO = [stack(PMS, env="demo"), stack(VA, env="demo")]
    OTHER_APP = stack("pr-3-other-app", env="pr-3", pr="3", repo="someone/other-app")

    def test_capacity_counts_environments_not_stacks(self):
        full = envs(20)  # 20 envs, 40 stacks
        self.assertEqual(capacity.check(full + self.CAP_DEMO, 99, repo=REPO)["allowed"], "false")
        self.assertEqual(capacity.check(full + self.CAP_DEMO, 5, repo=REPO)["allowed"], "true")  # update of an existing env
        self.assertEqual(capacity.check(envs(19) + self.CAP_DEMO + [stack("x")], 99, repo=REPO),
                         {"count": "19", "exists": "false", "allowed": "true", "max": "20"})
        self.assertEqual(capacity.check(envs(10), 99, repo=REPO)["count"], "10")
        self.assertEqual(capacity.main(["--pr", "99", "--repo", REPO], aws=FakeAws(full)), 1)
        self.assertEqual(capacity.main(["--pr", "99", "--repo", REPO], aws=FakeAws(envs(19))), 0)

    def test_capacity_half_deleted_env_still_counts_once(self):
        stacks = envs(19) + [pr_stack(20, PMS)]
        self.assertEqual(capacity.check(stacks, 99, repo=REPO)["count"], "20")
        self.assertEqual(capacity.check(stacks, 20, repo=REPO)["exists"], "true")

    def test_capacity_counts_other_repositories(self):
        # the cap protects account-wide quotas, so another repository's branch env takes a slot too,
        # and its pr-3 is not this repository's pr-3
        self.assertEqual(capacity.check(envs(19) + [self.OTHER_APP], 99, repo=REPO)["allowed"], "false")
        self.assertEqual(capacity.check([self.OTHER_APP], 3, repo=REPO)["exists"], "false")

    def test_capacity_requires_repo(self):
        old = os.environ.pop("GITHUB_REPOSITORY", None)
        try:
            self.assertEqual(capacity.main(["--pr", "1"], aws=FakeAws([])), 2)
        finally:
            if old is not None:
                os.environ["GITHUB_REPOSITORY"] = old

    def test_capacity_mutations(self):
        m = mutant("capacity.py", "allowed = exists or len(envs) < max_envs", "allowed = True")
        self.assertEqual(m.check(envs(20), 99, repo=REPO)["allowed"], "true")
        m = mutant("capacity.py", "allowed = exists or len(envs) < max_envs", "allowed = len(envs) < max_envs")
        self.assertEqual(m.check(envs(20), 5, repo=REPO)["allowed"], "false")
        # counting stacks instead of environments would refuse at 10 environments
        m = mutant("capacity.py", "envs = {env_key(t) for t in map(reap._tags, stacks) if t.get(reap.TAG_ENV, \"\").startswith(\"pr-\")}",
                   "envs = [env_key(t) for t in map(reap._tags, stacks) if t.get(reap.TAG_ENV, \"\").startswith(\"pr-\")]")
        self.assertEqual(m.check(envs(10), 99, repo=REPO)["count"], "20")
        # narrowing the count to this repository would let other repositories' envs exceed the quota
        m = mutant("capacity.py", 'if t.get(reap.TAG_ENV, "").startswith("pr-")}',
                   'if t.get(reap.TAG_REPO) == repo and t.get(reap.TAG_ENV, "").startswith("pr-")}')
        self.assertEqual(m.check(envs(19) + [self.OTHER_APP], 99, repo=REPO)["allowed"], "true")


if __name__ == "__main__":
    unittest.main()
