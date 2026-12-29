# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""Branch environments (BRANCH=pr-<n>): names, removal policies, tags and outputs.

Each synth builds both stacks the way app.py does, without an account or region (as the CI synth does).
"""

import hashlib
import importlib.util
import json
import os
import re
from pathlib import Path

import aws_cdk as cdk
import pytest
from aws_cdk.assertions import Match, Template

from stack import branch_env

INFRA_DIR = Path(__file__).resolve().parent.parent

# Physical names that AWS does not require to be unique, so two environments may share them.
SHAREABLE_NAMES = {
    ("AWS::ApiGateway::RestApi", "Name"),  # "hotel-pms-api"
    ("AWS::ApiGateway::Authorizer", "Name"),
    ("AWS::Cognito::UserPool", "UserPoolName"),  # "hotel-pms-api-pool"
    ("AWS::Cognito::UserPoolClient", "ClientName"),
    ("AWS::Cognito::UserPoolResourceServer", "Name"),
    ("AWS::BedrockAgentCore::GatewayTarget", "Name"),  # unique per gateway only
    ("AWS::IAM::Policy", "PolicyName"),  # inline policy, unique per role only
    ("AWS::ApiGateway::Stage", "StageName"),  # unique per API only
    ("AWS::SNS::Topic", "DisplayName"),  # a label, not a name
}


def _load_app_module():
    spec = importlib.util.spec_from_file_location("hotel_app", INFRA_DIR / "app.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def synth(branch: str | None, context: dict | None = None, env: cdk.Environment | None = None) -> dict:
    """Synthesize both stacks with BRANCH set to ``branch`` (None = unset) and return their templates."""
    saved = os.environ.get("BRANCH")
    cwd = os.getcwd()
    try:
        if branch is None:
            os.environ.pop("BRANCH", None)
        else:
            os.environ["BRANCH"] = branch
        # Stack code resolves asset paths such as ../hotel-pms-simulation/dist relative to packages/infra.
        os.chdir(INFRA_DIR)
        base_context = json.loads((INFRA_DIR / "cdk.json").read_text())["context"]
        app = cdk.App(context={**base_context, **(context or {})})
        pms, va = _load_app_module().create_stacks(app, env)
        return {
            "pms": (pms, Template.from_stack(pms)),
            "va": (va, Template.from_stack(va)),
        }
    finally:
        os.chdir(cwd)
        if saved is None:
            os.environ.pop("BRANCH", None)
        else:
            os.environ["BRANCH"] = saved


@pytest.fixture(scope="module")
def demo():
    return synth(None, {"owner": "fake-owner", "purpose": "fake-purpose"})


@pytest.fixture(scope="module")
def pr9001():
    return synth("pr-9001", {"owner": "fake-owner", "purpose": "fake-purpose"})


@pytest.fixture(scope="module")
def pr9002():
    return synth("pr-9002")


def _resources(templates: dict) -> list[tuple[str, str, dict]]:
    out = []
    for _, template in templates.values():
        for logical_id, resource in template.to_json()["Resources"].items():
            out.append((logical_id, resource["Type"], resource))
    return out


def _physical_names(templates: dict) -> set[tuple[str, str, str]]:
    """Every top-level ``*Name`` or ``Domain`` property set to a literal, ``Fn::Join`` or ``Fn::Sub``.

    Values that only reference another resource (``Ref``, ``Fn::GetAtt``) name nothing new and are skipped.
    """
    names = set()
    for _, rtype, resource in _resources(templates):
        for key, value in resource.get("Properties", {}).items():
            if not (key.endswith("Name") or key == "Domain") or (rtype, key) in SHAREABLE_NAMES:
                continue
            rendered = json.dumps(value, sort_keys=True)
            if isinstance(value, dict) and re.search(r'"Ref": "(?!AWS::)', rendered):
                continue  # contains another resource's ID, so unique per environment
            if isinstance(value, str) or (isinstance(value, dict) and set(value) & {"Fn::Join", "Fn::Sub"}):
                names.add((rtype, key, json.dumps(value, sort_keys=True)))
    return names


def test_branch_must_look_like_pr_number(monkeypatch):
    monkeypatch.setenv("BRANCH", "main")
    with pytest.raises(ValueError):
        branch_env.env_name()
    monkeypatch.setenv("BRANCH", "")
    assert branch_env.env_name() == ""


def test_stack_names(demo, pr9001):
    assert [demo[k][0].stack_name for k in ("pms", "va")] == ["HotelPmsStack", "VirtualAssistantStack"]
    assert [pr9001[k][0].stack_name for k in ("pms", "va")] == [
        "pr-9001-HotelPmsStack",
        "pr-9001-VirtualAssistantStack",
    ]


def test_two_branch_envs_share_no_physical_name(pr9001, pr9002):
    first, second = _physical_names(pr9001), _physical_names(pr9002)
    assert len(first) > 20  # positive control: names were found
    assert first & second == set()


def test_branch_env_names_differ_from_demo(demo, pr9001):
    assert _physical_names(demo) & _physical_names(pr9001) == set()


def test_demo_keeps_fixed_names(demo):
    _, pms = demo["pms"]
    _, va = demo["va"]
    pms.has_resource_properties("AWS::SSM::Parameter", {"Name": "/hotel-assistant/mcp-config"})
    va.has_resource_properties("AWS::BedrockAgentCore::Runtime", {"AgentRuntimeName": "VirtualAssistantRuntime"})
    for template, name in (
        (pms, "HotelPMSGateway"),
        (va, "VirtualAssistantRuntime"),
        (va, "VirtualAssistantMemory"),
    ):
        template.has_resource_properties(
            "AWS::Logs::LogGroup", {"LogGroupName": f"/aws/vendedlogs/bedrock-agentcore/{name}"}
        )
        template.has_resource_properties("AWS::Logs::DeliverySource", {"Name": f"{name}-logs-source"})


def test_delivery_names_fit_with_longest_env_name():
    # CloudWatch Logs delivery source and destination names allow 60 characters.
    templates = synth("pr-9999999")
    names = [
        resource["Properties"]["Name"]
        for _, rtype, resource in _resources(templates)
        if rtype in ("AWS::Logs::DeliverySource", "AWS::Logs::DeliveryDestination")
    ]
    assert len(names) == 16  # positive control: 4 resources x logs/traces x source/destination
    assert max(len(name) for name in names) <= 60, names


def test_branch_env_names(pr9001):
    _, pms = pr9001["pms"]
    _, va = pr9001["va"]
    pms.has_resource_properties("AWS::SSM::Parameter", {"Name": "/hotel-assistant/pr-9001/mcp-config"})
    va.has_resource_properties(
        "AWS::BedrockAgentCore::Runtime", {"AgentRuntimeName": "pr_9001_VirtualAssistantRuntime"}
    )
    pms.has_resource_properties(
        "AWS::Logs::LogGroup", {"LogGroupName": "/aws/vendedlogs/bedrock-agentcore/pr-9001-HotelPMSGateway"}
    )
    va.has_resource_properties("AWS::Logs::DeliverySource", {"Name": "pr-9001-VirtualAssistantMemory-logs-source"})


@pytest.mark.parametrize("env", ["demo", "pr9001"])
def test_secrets_named_by_stack(env, request):
    templates = request.getfixturevalue(env)
    for key, purpose in (("pms", "mcp-credentials"), ("va", "messaging-machine-client")):
        stack, template = templates[key]
        template.has_resource_properties("AWS::SecretsManager::Secret", {"Name": f"{stack.stack_name}/{purpose}"})


def test_branch_env_has_only_named_secrets(pr9001):
    for stack, template in pr9001.values():
        secrets = template.find_resources("AWS::SecretsManager::Secret")
        assert secrets
        for secret in secrets.values():
            assert secret["Properties"]["Name"].startswith(f"{stack.stack_name}/")


LEGACY_EXPORT = "ExportsOutputRefMCPCredentialsSecret650FEE4B9D8B5E63"


def test_demo_keeps_legacy_mcp_secret_and_export(demo):
    # A VirtualAssistantStack deployed before the named secret imports this export; see hotel_pms_stack.py.
    _, pms = demo["pms"]
    legacy = pms.find_resources("AWS::SecretsManager::Secret", {"Properties": {"Name": Match.absent()}})
    assert list(legacy) == ["MCPCredentialsSecret650FEE4B"]
    pms.has_output(LEGACY_EXPORT, {"Value": {"Ref": "MCPCredentialsSecret650FEE4B"}})
    _, va = demo["va"]
    assert "MCPCredentialsSecret650FEE4B" not in json.dumps(va.to_json())


def test_branch_env_has_no_legacy_mcp_secret(pr9001):
    _, pms = pr9001["pms"]
    assert LEGACY_EXPORT not in pms.to_json().get("Outputs", {})


def test_observability_log_groups_are_destroyed(demo):
    for _, template in demo.values():
        groups = template.find_resources(
            "AWS::Logs::LogGroup",
            {"Properties": {"LogGroupName": Match.string_like_regexp("^/aws/vendedlogs/bedrock-agentcore/")}},
        )
        assert groups
        for group in groups.values():
            assert group["DeletionPolicy"] == "Delete"


def _access_logs_buckets(template: Template) -> dict:
    return {k: v for k, v in template.find_resources("AWS::S3::Bucket").items() if k.startswith("AccessLogsBucket")}


def _user_pools(template: Template) -> dict:
    return template.find_resources("AWS::Cognito::UserPool")


def test_demo_retains_access_logs_and_user_pools(demo):
    for _, template in demo.values():
        buckets, pools = _access_logs_buckets(template), _user_pools(template)
        assert len(buckets) == 1 and len(pools) == 1
        for resource in (*buckets.values(), *pools.values()):
            assert resource["DeletionPolicy"] == "Retain"


def test_branch_env_destroys_access_logs_and_user_pools(pr9001):
    for _, template in pr9001.values():
        buckets, pools = _access_logs_buckets(template), _user_pools(template)
        assert len(buckets) == 1 and len(pools) == 1
        for resource in (*buckets.values(), *pools.values()):
            assert resource["DeletionPolicy"] == "Delete"
        bucket_id = next(iter(buckets))
        template.has_resource_properties("Custom::S3AutoDeleteObjects", {"BucketName": {"Ref": bucket_id}})


def _tags(template: Template, resource_type: str) -> dict:
    resource = next(iter(template.find_resources(resource_type).values()))
    return {tag["Key"]: tag["Value"] for tag in resource["Properties"]["Tags"]}


def test_branch_env_tags(pr9001):
    for _, template in pr9001.values():
        tags = _tags(template, "AWS::DynamoDB::Table")
        assert tags["cicd:repo"] == "aws-samples/sample-voice-and-chat-hotel-assistant"
        assert tags["cicd:env"] == "pr-9001"
        assert tags["cicd:pr"] == "9001"
        assert tags["owner"] == "fake-owner"
        assert tags["purpose"] == "fake-purpose"
        assert not any(key.startswith("pace:") for key in tags)


def test_demo_has_no_cicd_tags(demo):
    for _, template in demo.values():
        tags = _tags(template, "AWS::DynamoDB::Table")
        assert tags["owner"] == "fake-owner"  # positive control: tags were read
        assert not any(key.startswith(("cicd:", "pace:")) for key in tags)


@pytest.mark.parametrize("env", ["demo", "pr9001"])
def test_outputs_for_tests(env, request):
    templates = request.getfixturevalue(env)
    templates["pms"][1].has_output("GatewayUrl", {})
    for name in ("MessagingApiUrl", "MessagingUserPoolId", "MessagingUserPoolClientId"):
        templates["va"][1].has_output(name, {})


def test_no_named_ecr_repository(demo):
    for _, template in demo.values():
        template.resource_count_is("AWS::ECR::Repository", 0)


def _domain_prefixes(templates: dict) -> list[str]:
    prefixes = []
    for _, template in templates.values():
        for domain in template.find_resources("AWS::Cognito::UserPoolDomain").values():
            prefixes.append(domain["Properties"]["Domain"])
    return sorted(prefixes)


def _expected_suffix(stack_name: str, salt: str) -> str:
    return hashlib.sha256(f"{stack_name}-{salt}".encode()).hexdigest()[:8]


def test_cognito_domain_prefix_pinned_without_account(demo):
    # Env-agnostic synth: no token text in the hash input, so the prefix is stable across CDK upgrades.
    assert _domain_prefixes(demo) == [
        f"agent-gateway-{_expected_suffix('HotelPmsStack', 'env-agnostic')}",
        f"chatbot-messaging-{_expected_suffix('VirtualAssistantStack', 'env-agnostic')}",
    ]


def test_cognito_domain_prefix_unchanged_with_account():
    # With an account and region, the hash input is the one this sample has always used.
    templates = synth(None, env=cdk.Environment(account="123456789012", region="us-east-1"))
    assert _domain_prefixes(templates) == [
        f"agent-gateway-{_expected_suffix('HotelPmsStack', '123456789012-us-east-1')}",
        f"chatbot-messaging-{_expected_suffix('VirtualAssistantStack', '123456789012-us-east-1')}",
    ]


def test_cognito_domain_salt_from_context():
    templates = synth("pr-9001", {"cognitoDomainSalt": "123456789012-us-east-1"})
    assert _domain_prefixes(templates) == [
        f"agent-gateway-{_expected_suffix('pr-9001-HotelPmsStack', '123456789012-us-east-1')}",
        f"chatbot-messaging-{_expected_suffix('pr-9001-VirtualAssistantStack', '123456789012-us-east-1')}",
    ]


def test_knowledge_base_documents_deploy_with_the_stack(demo):
    _, pms = demo["pms"]
    deployments = pms.find_resources(
        "Custom::CDKBucketDeployment", {"Properties": {"DestinationBucketKeyPrefix": "knowledge-base/"}}
    )
    assert len(deployments) == 1
    ingestion = pms.find_resources("Custom::AWS")
    calls = [json.dumps(r["Properties"].get("Create", "")) for r in ingestion.values()]
    assert any("StartIngestionJob" in call for call in calls)


def test_mcp_image_is_arm64(demo):
    stack, _ = demo["pms"]
    assembly = stack.node.root.synth()
    manifest = json.loads(Path(assembly.directory, f"{stack.artifact_id}.assets.json").read_text())
    platforms = {image["source"].get("platform") for image in manifest["dockerImages"].values()}
    assert platforms == {"linux/arm64"}


def test_few_lambda_permissions_per_api(demo):
    # Many permissions on one function fail to delete in parallel (Lambda 409), which blocks teardown.
    for _, template in demo.values():
        permissions = template.find_resources(
            "AWS::Lambda::Permission", {"Properties": {"Principal": "apigateway.amazonaws.com"}}
        )
        assert 0 < len(permissions) <= 2, sorted(permissions)


def test_branch_env_owns_lambda_and_api_log_groups(pr9001):
    for _, template in pr9001.values():
        functions = template.find_resources("AWS::Lambda::Function")
        assert len(functions) > 3  # positive control
        groups = template.find_resources("AWS::Logs::LogGroup")
        for logical_id, function in functions.items():
            ref = function["Properties"]["LoggingConfig"]["LogGroup"]["Ref"]
            assert groups[ref]["DeletionPolicy"] == "Delete", logical_id
        stages = template.find_resources("AWS::ApiGateway::Stage")
        assert len(stages) == 1
        for stage in stages.values():
            name = json.dumps(
                [g["Properties"].get("LogGroupName") for g in groups.values() if g["Properties"].get("LogGroupName")]
            )
            assert "API-Gateway-Execution-Logs_" in name
            assert any(dep in groups and groups[dep]["DeletionPolicy"] == "Delete" for dep in stage["DependsOn"])


def test_demo_adds_no_owned_log_groups(demo):
    for _, template in demo.values():
        assert template.find_resources("AWS::Lambda::Function")  # positive control
        assert not [k for k in template.find_resources("AWS::Logs::LogGroup") if "OwnedLogGroup" in k]
