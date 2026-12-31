# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Fixtures for the end-to-end tests: the two deployed stacks, an MCP client token and a throwaway chat user.

Which deployment: the CloudFormation outputs of HOTEL_PMS_STACK (default `HotelPmsStack`) and
VIRTUAL_ASSISTANT_STACK (default `VirtualAssistantStack`) in AWS_REGION.

Credentials the session needs: cloudformation:DescribeStacks on both stacks; secretsmanager:GetSecretValue on
`<pms stack>/mcp-credentials` and `<va stack>/messaging-machine-client`; and, for the chat user, cognito-idp
AdminCreateUser, AdminSetUserPassword, AdminInitiateAuth and AdminDeleteUser on the messaging user pool. The user
is created for each test that uses it and deleted after it.
"""

import json
import uuid

import boto3
import pytest
import requests

from hotel_e2e import outputs_of, password, stack_names

PMS_OUTPUTS = ("ApiEndpointUrl", "GatewayUrl", "CognitoDiscoveryUrl")
VA_OUTPUTS = ("MessagingApiUrl", "MessagingUserPoolId", "MessagingUserPoolClientId")


def _outputs(stack: str, required: tuple[str, ...]) -> dict:
    return outputs_of(boto3.client("cloudformation").describe_stacks(StackName=stack), stack, required)


def _secret(name: str) -> dict:
    return json.loads(boto3.client("secretsmanager").get_secret_value(SecretId=name)["SecretString"])


@pytest.fixture(scope="session")
def pms_stack() -> str:
    return stack_names()[0]


@pytest.fixture(scope="session")
def va_stack() -> str:
    return stack_names()[1]


@pytest.fixture(scope="session")
def pms_outputs(pms_stack: str) -> dict:
    return _outputs(pms_stack, PMS_OUTPUTS)


@pytest.fixture(scope="session")
def va_outputs(va_stack: str) -> dict:
    return _outputs(va_stack, VA_OUTPUTS)


@pytest.fixture(scope="session")
def mcp_token(pms_stack: str, pms_outputs: dict) -> str:
    """An access token from the PMS user pool's machine client (client credentials), as the agents get one."""
    creds = _secret(f"{pms_stack}/mcp-credentials")
    discovery = requests.get(pms_outputs["CognitoDiscoveryUrl"], timeout=30)
    discovery.raise_for_status()
    resp = requests.post(
        discovery.json()["token_endpoint"],
        data={"grant_type": "client_credentials"},
        auth=(creds["clientId"], creds["clientSecret"]),
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


@pytest.fixture(scope="session")
def assistant_id(va_stack: str) -> str:
    """The chat agent's recipient ID: the messaging machine client's ID, as the demo website uses it."""
    return _secret(f"{va_stack}/messaging-machine-client")["client_id"]


@pytest.fixture
def chat_user(va_outputs: dict):
    """(username, access token) of a user created in the messaging pool for this test and deleted after it.

    One per test: messages are buffered per user, so after a failed turn that user gets no more replies.
    """
    idp = boto3.client("cognito-idp")
    pool, client = va_outputs["MessagingUserPoolId"], va_outputs["MessagingUserPoolClientId"]
    username, secret = f"e2e-{uuid.uuid4().hex[:12]}", password()
    idp.admin_create_user(UserPoolId=pool, Username=username, MessageAction="SUPPRESS")
    try:
        idp.admin_set_user_password(UserPoolId=pool, Username=username, Password=secret, Permanent=True)
        resp = idp.admin_initiate_auth(
            UserPoolId=pool,
            ClientId=client,
            AuthFlow="ADMIN_USER_PASSWORD_AUTH",
            AuthParameters={"USERNAME": username, "PASSWORD": secret},
        )
        if "AuthenticationResult" not in resp:
            pytest.fail(f"sign-in asked for the challenge {resp.get('ChallengeName')}")
        yield username, resp["AuthenticationResult"]["AccessToken"]
    finally:
        idp.admin_delete_user(UserPoolId=pool, Username=username)
