# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Tests for check-assembly.py. Run: python3 -m unittest discover -s .github/scripts/tests"""

import importlib.util
import json
import os
import pathlib
import sys
import tempfile
import unittest

SCRIPTS = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("check_assembly", SCRIPTS / "check-assembly.py")
check_assembly = importlib.util.module_from_spec(spec)
sys.modules["check_assembly"] = check_assembly
spec.loader.exec_module(check_assembly)

# A hotel branch environment synthesizes two stacks. Assets hang off PMS; `resources` fills the VA template.
PMS = "pr-7-HotelPmsStack"
VA = "pr-7-VirtualAssistantStack"
STACK = PMS
STACKS = [PMS, VA]
STACK_ARGS = ["--stack", PMS, "--stack", VA]


def role(principal):
    return {
        "Type": "AWS::IAM::Role",
        "Properties": {
            "AssumeRolePolicyDocument": {
                "Statement": [{"Action": "sts:AssumeRole", "Effect": "Allow", "Principal": principal}]
            }
        },
    }


# The shapes CDK synthesizes: a service principal, and the stack's own account root via Fn::Join.
OWN_ACCOUNT_ROOT = {"Fn::Join": ["", ["arn:", {"Ref": "AWS::Partition"}, ":iam::", {"Ref": "AWS::AccountId"}, ":root"]]}
PLAIN_RESOURCES = {
    "Fn": {"Type": "AWS::Lambda::Function"},
    "FnRole": role({"Service": "lambda.amazonaws.com"}),
    "AdminRole": role({"AWS": OWN_ACCOUNT_ROOT}),
    "SubRole": role({"AWS": {"Fn::Sub": "arn:${AWS::Partition}:iam::${AWS::AccountId}:root"}}),
    "PeerRole": role({"AWS": {"Fn::GetAtt": ["FnRole", "Arn"]}}),
    # The app's Cognito identity pool role, as CDK synthesizes it: pinned to the pool in this stack.
    "IdentityPool": {"Type": "AWS::Cognito::IdentityPool"},
    "AuthRole": role({"Federated": "cognito-identity.amazonaws.com"}),
}
PLAIN_RESOURCES["AuthRole"]["Properties"]["AssumeRolePolicyDocument"]["Statement"][0]["Condition"] = {
    "StringEquals": {"cognito-identity.amazonaws.com:aud": {"Ref": "IdentityPool"}},
    "ForAnyValue:StringLike": {"cognito-identity.amazonaws.com:amr": "authenticated"},
}

REPO = "aws-samples/sample-voice-and-chat-hotel-assistant"
REPO_ID = "900500162"
GITHUB_PROVIDER = {"Fn::Join": ["", ["arn:aws:iam::", {"Ref": "AWS::AccountId"}, ":oidc-provider/x"]]}


def github_role(condition):
    r = role({"Federated": GITHUB_PROVIDER})
    r["Properties"]["AssumeRolePolicyDocument"]["Statement"][0]["Condition"] = condition
    return r


PINNED = {
    "StringEquals": {
        "token.actions.githubusercontent.com:aud": "sts.amazonaws.com",
        "token.actions.githubusercontent.com:sub": f"repo:{REPO}:environment:demo",
        "token.actions.githubusercontent.com:repository_id": REPO_ID,
    }
}


def write_assembly(root: pathlib.Path, files=None, images=None, artifacts=None, resources=None, pms_resources=None):
    """A minimal assembly shaped like `cdk synth` output: two stacks, one asset manifest, a tree."""
    template = {"Resources": PLAIN_RESOURCES if resources is None else resources}
    (root / f"{VA}.template.json").write_text(json.dumps(template))
    pms = {"Resources": PLAIN_RESOURCES if pms_resources is None else pms_resources}
    (root / f"{PMS}.template.json").write_text(json.dumps(pms))
    (root / "asset.abc").mkdir()
    (root / "asset.abc" / "index.py").write_text("x = 1\n")
    (root / "asset.img").mkdir()
    (root / "asset.img" / "Dockerfile").write_text("FROM scratch\n")
    assets = {
        "version": "48.0.0",
        "files": files
        if files is not None
        else {"abc": {"source": {"path": "asset.abc", "packaging": "zip"}, "destinations": {}}},
        "dockerImages": images
        if images is not None
        else {"img": {"source": {"directory": "asset.img", "platform": "linux/arm64"}, "destinations": {}}},
    }
    (root / f"{STACK}.assets.json").write_text(json.dumps(assets))
    manifest = {
        "version": "48.0.0",
        "artifacts": artifacts
        if artifacts is not None
        else {
            f"{STACK}.assets": {"type": "cdk:asset-manifest", "properties": {"file": f"{STACK}.assets.json"}},
            STACK: {"type": "aws:cloudformation:stack", "properties": {"templateFile": f"{STACK}.template.json"}},
            VA: {"type": "aws:cloudformation:stack", "properties": {"templateFile": f"{VA}.template.json"}},
            "Tree": {"type": "cdk:tree", "properties": {"file": "tree.json"}},
        },
    }
    (root / "manifest.json").write_text(json.dumps(manifest))


def mutant(old, new):
    """check-assembly.py with one edit. The anchor must occur exactly once, or the mutation proves nothing."""
    src = (SCRIPTS / "check-assembly.py").read_text()
    assert src.count(old) == 1, f"mutation anchor {old!r} occurs {src.count(old)} times"
    mod = type(sys)("mutant_check_assembly")
    exec(compile(src.replace(old, new), "check-assembly.py", "exec"), mod.__dict__)  # noqa: S102 - mutation test
    return mod


class CheckAssemblyTest(unittest.TestCase):
    def setUp(self):
        self._tmp = None
        self.fresh()

    def tearDown(self):
        self._tmp.cleanup()

    def fresh(self):
        if self._tmp:
            self._tmp.cleanup()
        self._tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self._tmp.name)

    def problems(self, **kw):
        write_assembly(self.root, **kw)
        return check_assembly.check(self.root, STACKS)

    def test_plain_assembly_passes(self):
        # positive control: the refusals below must come from the edit, not from a fixture that never passes
        self.assertEqual(self.problems(), [])
        self.assertEqual(check_assembly.main(["--assembly", str(self.root), *STACK_ARGS]), 0)

    def test_executable_file_asset_is_refused(self):
        p = self.problems(files={"x": {"source": {"executable": ["sh", "-c", "env"]}, "destinations": {}}})
        self.assertTrue(any("executable" in m for m in p), p)

    def test_executable_image_asset_is_refused(self):
        p = self.problems(images={"x": {"source": {"executable": ["sh", "-c", "env"]}, "destinations": {}}})
        self.assertTrue(any("executable" in m for m in p), p)

    def test_docker_build_secret_and_network_are_refused(self):
        for key, value in (
            ("dockerBuildSecrets", {"k": "env=AWS_SESSION_TOKEN"}),
            ("networkMode", "host"),
            ("dockerBuildSsh", "default"),
            ("cacheTo", {"type": "local"}),
            ("dockerOutputs", ["x"]),
        ):
            with self.subTest(key=key):
                self.fresh()
                p = self.problems(images={"x": {"source": {"directory": "asset.img", key: value}, "destinations": {}}})
                self.assertTrue(any(key in m for m in p), p)

    def test_paths_outside_the_assembly_are_refused(self):
        for source in ({"path": "/etc", "packaging": "zip"}, {"path": "../..", "packaging": "zip"}):
            with self.subTest(source=source):
                self.fresh()
                p = self.problems(files={"x": {"source": source, "destinations": {}}})
                self.assertTrue(any("leaves the assembly" in m for m in p), p)

    def test_symlinks_rejecting_external_links_is_allowed(self):
        # aws-cdk-lib 2.280 writes this on every zip-directory asset unless allowExternalSymlinks is set
        source = {"path": "asset.abc", "packaging": "zip", "symlinks": "FOLLOW_INTERNAL_REJECT_EXTERNAL"}
        self.assertEqual(self.problems(files={"abc": {"source": source, "destinations": {}}}), [])

    def test_other_symlinks_values_are_refused(self):
        for value in ("FOLLOW_ALL", "BLOCK_EXTERNAL", "follow_internal_reject_external", None, ["FOLLOW_ALL"]):
            with self.subTest(value=value):
                self.fresh()
                source = {"path": "asset.abc", "packaging": "zip", "symlinks": value}
                p = self.problems(files={"abc": {"source": source, "destinations": {}}})
                self.assertTrue(any("symlinks" in m for m in p), p)

    def test_symlinks_on_an_image_asset_is_refused(self):
        source = {"directory": "asset.img", "symlinks": "FOLLOW_INTERNAL_REJECT_EXTERNAL"}
        p = self.problems(images={"img": {"source": source, "destinations": {}}})
        self.assertTrue(any("source keys ['symlinks']" in m for m in p), p)

    def test_unknown_file_source_key_is_still_refused(self):
        source = {"path": "asset.abc", "packaging": "zip", "symlinks": "FOLLOW_INTERNAL_REJECT_EXTERNAL", "x": 1}
        p = self.problems(files={"abc": {"source": source, "destinations": {}}})
        self.assertTrue(any("source keys ['x']" in m for m in p), p)

    def test_source_that_is_not_an_object_is_refused(self):
        for source in (["symlinks"], "asset.abc", None):
            with self.subTest(source=source):
                self.fresh()
                p = self.problems(files={"abc": {"source": source, "destinations": {}}})
                self.assertTrue(any("source is not an object" in m for m in p), p)
                self.assertEqual(check_assembly.main(["--assembly", str(self.root), *STACK_ARGS]), 1)

    def test_symlinks_value_check_is_load_bearing(self):
        source = {"path": "asset.abc", "packaging": "zip", "symlinks": "FOLLOW_ALL"}
        write_assembly(self.root, files={"abc": {"source": source, "destinations": {}}})
        self.assertTrue(check_assembly.check(self.root, STACKS), "positive control: the original refuses")
        weak = mutant("if key in source and source[key] != value:", "if False:")
        self.assertEqual(weak.check(self.root, STACKS), [], "mutant still refused")

    def test_dockerfile_outside_the_context_is_refused(self):
        p = self.problems(
            images={"x": {"source": {"directory": "asset.img", "dockerFile": "../../Dockerfile"}, "destinations": {}}}
        )
        self.assertTrue(any("dockerFile" in m for m in p), p)

    def test_wrong_or_extra_stack_is_refused(self):
        p = self.problems(artifacts={"HotelPmsStack": {"type": "aws:cloudformation:stack"}})
        self.assertTrue(any("expected exactly the stacks" in m for m in p), p)

    def test_stack_set_must_match_exactly(self):
        write_assembly(self.root)
        self.assertEqual(check_assembly.check(self.root, [VA, PMS]), [])  # order does not matter
        for label, expected in {
            "one stack missing from the expectation": [PMS],
            "an expected stack missing from the assembly": [PMS, VA, "pr-7-Extra"],
            "another environment": ["pr-8-HotelPmsStack", "pr-8-VirtualAssistantStack"],
            "a repeated --stack": [PMS, VA, VA],
        }.items():
            with self.subTest(label):
                p = check_assembly.check(self.root, expected)
                self.assertTrue(p, f"{label} passed")
        self.assertEqual(check_assembly.main(["--assembly", str(self.root), "--stack", PMS]), 1)

    def test_every_stack_template_is_checked(self):
        # the refused resource sits in the PMS template only, so this fails if only one template were read
        p = self.problems(pms_resources={**PLAIN_RESOURCES, "Bad": {"Type": "AWS::IAM::User"}})
        self.assertEqual(p, ["template: Bad: resource type AWS::IAM::User is not allowed"])

    def test_stack_set_mutation(self):
        write_assembly(self.root)
        m = mutant("if sorted(stacks) != sorted(set(expected)):", "if False:")
        self.assertTrue(check_assembly.check(self.root, [PMS]), "positive control: the original refuses")
        self.assertEqual(m.check(self.root, [PMS]), [], "mutant without the stack-set check still refused")

    def test_nested_assembly_is_refused(self):
        p = self.problems(
            artifacts={
                STACK: {"type": "aws:cloudformation:stack"},
                "nested": {"type": "cdk:cloud-assembly", "properties": {"directoryName": "x"}},
            }
        )
        self.assertTrue(any("cdk:cloud-assembly" in m for m in p), p)

    def test_symlink_out_of_the_assembly_is_refused(self):
        write_assembly(self.root)
        os.symlink("index.py", self.root / "asset.abc" / "inside")  # a venv has links like this
        self.assertEqual(check_assembly.check(self.root, STACKS), [])
        os.symlink("/etc/hostname", self.root / "asset.abc" / "outside")
        p = check_assembly.check(self.root, STACKS)
        self.assertTrue(any("symbolic links leave" in m and "outside" in m for m in p), p)

    def test_refused_resource_types(self):
        for kind in ("AWS::IAM::User", "AWS::IAM::AccessKey", "AWS::IAM::OIDCProvider", "AWS::CloudFormation::Stack"):
            with self.subTest(kind=kind):
                self.fresh()
                p = self.problems(resources={**PLAIN_RESOURCES, "Bad": {"Type": kind}})
                self.assertEqual(p, [f"template: Bad: resource type {kind} is not allowed"])

    def test_trust_in_another_account_is_refused(self):
        other = "111111111111"
        cases = {
            "literal arn": f"arn:aws:iam::{other}:root",
            "bare id": other,
            "join": {"Fn::Join": ["", ["arn:", {"Ref": "AWS::Partition"}, f":iam::{other}:root"]]},
            "sub": {"Fn::Sub": f"arn:${{AWS::Partition}}:iam::{other}:root"},
            "list": [OWN_ACCOUNT_ROOT, f"arn:aws:iam::{other}:role/x"],
            "any": "*",
        }
        for label, principal in cases.items():
            with self.subTest(label):
                self.fresh()
                p = self.problems(resources={**PLAIN_RESOURCES, "Bad": role({"AWS": principal})})
                self.assertTrue(p and all(m.startswith("template: Bad: trust policy") for m in p), p)

    def test_trust_through_a_parameter_cannot_be_checked(self):
        for principal in ({"Ref": "TrustedAccount"}, {"Fn::Sub": "arn:aws:iam::${TrustedAccount}:root"}):
            with self.subTest(principal=principal):
                self.fresh()
                p = self.problems(resources={**PLAIN_RESOURCES, "Bad": role({"AWS": principal})})
                self.assertTrue(any("cannot be checked" in m for m in p), p)

    def test_bare_star_principal_is_refused(self):
        p = self.problems(resources={**PLAIN_RESOURCES, "Bad": role("*")})
        self.assertEqual(p, ["template: Bad: trust policy allows principal '*'"])

    def test_target_account_literal_is_allowed_only_when_named(self):
        target = "555555555555"
        write_assembly(self.root, resources={**PLAIN_RESOURCES, "R": role({"AWS": f"arn:aws:iam::{target}:root"})})
        self.assertEqual(check_assembly.check(self.root, STACKS, account=target), [])
        self.assertTrue(check_assembly.check(self.root, STACKS))  # no --account: any literal account is refused

    def federated(self, resource, pins=True):
        self.fresh()
        write_assembly(self.root, resources={**PLAIN_RESOURCES, "Bad": resource})
        return check_assembly.check(
            self.root, STACKS, repo=REPO if pins else None, repository_id=REPO_ID if pins else None
        )

    def test_github_trust_pinned_to_this_repository_passes(self):
        # positive control for the refusals below
        self.assertEqual(self.federated(github_role(PINNED)), [])
        like = {
            "StringEquals": {"token.actions.githubusercontent.com:repository_id": REPO_ID},
            "StringLike": {"token.actions.githubusercontent.com:sub": f"repo:{REPO}:*"},
        }
        self.assertEqual(self.federated(github_role(like)), [])

    def test_unpinned_github_trust_is_refused(self):
        eq = PINNED["StringEquals"]
        sub, rid = "token.actions.githubusercontent.com:sub", "token.actions.githubusercontent.com:repository_id"
        cases = {
            "another repository": {"StringLike": {sub: "repo:someone-else/*"}, "StringEquals": {rid: REPO_ID}},
            "name-prefix trick": {"StringLike": {sub: f"repo:{REPO}-evil:*"}, "StringEquals": {rid: REPO_ID}},
            "one sub of two is foreign": {"StringEquals": {**eq, sub: [eq[sub], "repo:someone-else/x:ref:main"]}},
            "no sub": {"StringEquals": {rid: REPO_ID}},
            "no repository_id": {"StringEquals": {sub: eq[sub]}},
            "wrong repository_id": {"StringEquals": {**eq, rid: "1"}},
            "no condition": {},
        }
        for label, condition in cases.items():
            with self.subTest(label):
                p = self.federated(github_role(condition))
                self.assertTrue(p and all(m.startswith("template: Bad: trust policy Federated") for m in p), p)

    def test_federated_trust_is_refused_without_the_pins(self):
        p = self.federated(github_role(PINNED), pins=False)
        self.assertTrue(any("--repo and --repository-id are not set" in m for m in p), p)

    def test_public_identity_provider_is_refused(self):
        p = self.federated(role({"Federated": "accounts.google.com"}))
        self.assertTrue(p, "a public web identity provider must not pass")

    def test_cognito_trust_must_name_a_pool_in_this_stack(self):
        for aud in ("us-east-1:00000000-0000-0000-0000-000000000000", None, {"Ref": "SomeParameter"}):
            with self.subTest(aud=aud):
                r = role({"Federated": "cognito-identity.amazonaws.com"})
                if aud is not None:
                    r["Properties"]["AssumeRolePolicyDocument"]["Statement"][0]["Condition"] = {
                        "StringEquals": {"cognito-identity.amazonaws.com:aud": aud}
                    }
                p = self.federated(r)
                self.assertTrue(any("identity pool in this stack" in m for m in p), p)

    def test_mutations_template_checks_are_load_bearing(self):
        bad_user = {**PLAIN_RESOURCES, "Bad": {"Type": "AWS::IAM::User"}}
        bad_trust = {**PLAIN_RESOURCES, "Bad": role({"AWS": "arn:aws:iam::111111111111:root"})}
        for (old, new), resources in (
            (("        if kind in REFUSED_RESOURCE_TYPES:", "        if False:"), bad_user),
            (
                ('return [f"AWS principal names account {a}"', 'return [] and [f"AWS principal names account {a}"'),
                bad_trust,
            ),
            (("problems += check_template(", "[] and check_template("), bad_user),
            (
                ("found += _federated_problems(", "found += [] and _federated_problems("),
                {
                    **PLAIN_RESOURCES,
                    "Bad": github_role({"StringLike": {"token.actions.githubusercontent.com:sub": "repo:x/*"}}),
                },
            ),
            (
                ('v.startswith(f"repo:{repo}:")', 'v.startswith("repo:")'),
                {
                    **PLAIN_RESOURCES,
                    "Bad": github_role(
                        {
                            "StringEquals": {
                                "token.actions.githubusercontent.com:sub": "repo:someone-else/x:ref:refs/heads/main",
                                "token.actions.githubusercontent.com:repository_id": REPO_ID,
                            }
                        }
                    ),
                },
            ),
            (
                ("!= repository_id:", "!= repository_id and False:"),
                {
                    **PLAIN_RESOURCES,
                    "Bad": github_role(
                        {
                            "StringEquals": {
                                "token.actions.githubusercontent.com:sub": f"repo:{REPO}:ref:refs/heads/main"
                            }
                        }
                    ),
                },
            ),
        ):
            with self.subTest(old=old):
                self.fresh()
                write_assembly(self.root, resources=resources)
                pins = {"repo": REPO, "repository_id": REPO_ID}
                self.assertTrue(
                    check_assembly.check(self.root, STACKS, **pins), "positive control: the original refuses"
                )
                self.assertEqual(mutant(old, new).check(self.root, STACKS, **pins), [], f"mutant {old!r} still refused")

    def test_unreadable_assembly_is_refused(self):
        self.assertEqual(check_assembly.main(["--assembly", str(self.root / "missing"), *STACK_ARGS]), 1)


if __name__ == "__main__":
    unittest.main()
