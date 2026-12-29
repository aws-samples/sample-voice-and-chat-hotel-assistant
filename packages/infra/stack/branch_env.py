# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""Branch environment naming, removal policies and tags.

A branch environment is a short-lived copy of both stacks for one pull request, deployed into the same
account and region as other copies. The environment variable ``BRANCH`` names it (``pr-<n>``). When
``BRANCH`` is unset or empty, the app is the demo or a user's own deployment, and every physical name,
removal policy and tag stays as it was before branch environments existed.
"""

import hashlib
import os
import re

import jsii
from aws_cdk import CfnResource, IAspect, RemovalPolicy, Stack, Tags, Token
from aws_cdk import aws_apigateway as apigateway
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_logs as logs
from constructs import IConstruct

ENV_NAME_PATTERN = re.compile(r"^pr-(\d{1,7})$")
DEFAULT_REPOSITORY = "aws-samples/sample-voice-and-chat-hotel-assistant"


def env_name() -> str:
    """Return the branch environment name from ``BRANCH`` (``pr-<n>``), or "" when it is unset or empty."""
    branch = os.environ.get("BRANCH", "")
    if branch and not ENV_NAME_PATTERN.match(branch):
        raise ValueError(f"BRANCH must look like pr-<n> (1 to 7 digits), got {branch!r}")
    return branch


def is_branch_env() -> bool:
    return env_name() != ""


def prefixed(name: str, separator: str = "-") -> str:
    """Prefix ``name`` with the environment name in a branch environment; return it unchanged otherwise."""
    env = env_name()
    if not env:
        return name
    return f"{env.replace('-', separator)}{separator}{name}"


def branch_removal_policy() -> RemovalPolicy | None:
    """DESTROY in a branch environment; None (keep the construct's default) otherwise."""
    return RemovalPolicy.DESTROY if is_branch_env() else None


def cognito_domain_suffix(scope: IConstruct) -> str:
    """Return the 8-character hash that makes a Cognito domain prefix globally unique.

    Hash input is ``<stack name>-<salt>``. The salt is the context value ``cognitoDomainSalt`` when set.
    Otherwise it is ``<account>-<region>`` when both are known at synth time, which is the input this sample
    has always used, so existing deployments keep their domain. In an environment-agnostic synth (no
    account), the salt is the literal "env-agnostic" rather than an unresolved token, so the prefix does
    not depend on CDK's internal token numbering. Deploy an environment-agnostic assembly with
    ``-c cognitoDomainSalt=<account>-<region>`` to get the same prefix as a synth with credentials.
    """
    stack = Stack.of(scope)
    salt = stack.node.try_get_context("cognitoDomainSalt")
    if not salt:
        if Token.is_unresolved(stack.account) or Token.is_unresolved(stack.region):
            salt = "env-agnostic"
        else:
            salt = f"{stack.account}-{stack.region}"
    return hashlib.sha256(f"{stack.stack_name}-{salt}".encode()).hexdigest()[:8]


@jsii.implements(IAspect)
class OwnedLogGroups:
    """Make the stack own the log groups that Lambda and API Gateway would otherwise create at run time.

    Without this, every function leaves ``/aws/lambda/<name>`` and every stage with execution logging leaves
    ``API-Gateway-Execution-Logs_<api id>/<stage>`` behind when the stack is deleted. Each function gets a
    stack-owned log group through ``LoggingConfig.LogGroup``; each stage gets its execution log group created
    under the name API Gateway uses, before the stage. Both are deleted with the stack.

    shortcut: applied in branch environments only, so the demo's log groups and functions do not change; the
    AgentCore Runtime log groups (``/aws/bedrock-agentcore/runtimes/<runtime name>-<id>-DEFAULT``) carry an ID
    known only after creation, so teardown deletes them by prefix.
    """

    def visit(self, node: IConstruct) -> None:
        if not isinstance(node, CfnResource) or node.node.try_find_child("OwnedLogGroup") is not None:
            return
        if node.cfn_resource_type == "AWS::Lambda::Function":
            config = node.logging_config if isinstance(node, lambda_.CfnFunction) else None
            if config is not None and getattr(config, "log_group", None):
                return  # already logs to a group the stack owns
            group = logs.CfnLogGroup(node, "OwnedLogGroup", retention_in_days=14)
            node.add_property_override("LoggingConfig.LogGroup", group.ref)
        elif node.cfn_resource_type == "AWS::ApiGateway::Stage" and isinstance(node, apigateway.CfnStage):
            group = logs.CfnLogGroup(
                node,
                "OwnedLogGroup",
                log_group_name=f"API-Gateway-Execution-Logs_{node.rest_api_id}/{node.stage_name}",
                retention_in_days=14,
            )
        else:
            return
        group.apply_removal_policy(RemovalPolicy.DESTROY)
        node.add_dependency(group)


def apply_env_tags(scope: IConstruct) -> None:
    """Tag every resource under ``scope``.

    ``owner`` and ``purpose`` come from context values of the same names when set. In a branch environment,
    ``cicd:repo``, ``cicd:env`` and ``cicd:pr`` are added; teardown and capacity scripts select by them.
    The demo gets no ``cicd:*`` tags, so its resources do not change.
    """
    tags = Tags.of(scope)
    for key in ("owner", "purpose"):
        value = scope.node.try_get_context(key)
        if value:
            tags.add(key, str(value))
    env = env_name()
    if env:
        tags.add("cicd:repo", os.environ.get("GITHUB_REPOSITORY") or DEFAULT_REPOSITORY)
        tags.add("cicd:env", env)
        tags.add("cicd:pr", ENV_NAME_PATTERN.match(env).group(1))
