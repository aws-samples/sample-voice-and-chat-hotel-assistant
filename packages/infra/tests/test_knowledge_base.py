# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""The hotel knowledge base is a Bedrock managed one, with least-privilege roles and an ingestion that waits."""

import json

import pytest

# Logical IDs in the stacks deployed before the managed knowledge base.
OLD_KNOWLEDGE_BASE = "KnowledgeBase8D116893"
OLD_DATA_SOURCE = "KnowledgeBaseDataSource439A1EBD"
DOCUMENT_BUCKET = "KnowledgeBaseDocumentBucket5FFC3F84"


@pytest.fixture(params=["demo", "pr9001"])
def resources(request) -> dict:
    return request.getfixturevalue(request.param)["pms"][1].to_json()["Resources"]


def _of_type(resources: dict, resource_type: str) -> dict:
    return {k: v["Properties"] for k, v in resources.items() if v["Type"] == resource_type}


def _only(resources: dict, resource_type: str) -> tuple[str, dict]:
    (item,) = _of_type(resources, resource_type).items()
    return item


def _statements(resources: dict, role_id: str) -> list[dict]:
    """Every inline policy statement attached to a role."""
    return [
        statement
        for policy in _of_type(resources, "AWS::IAM::Policy").values()
        if {"Ref": role_id} in policy["Roles"]
        for statement in policy["PolicyDocument"]["Statement"]
    ]


def _ingestion(resources: dict) -> tuple[str, dict]:
    (item,) = [
        (k, r)
        for k, r in resources.items()
        if r["Type"] == "AWS::CloudFormation::CustomResource" and "Fingerprint" in r["Properties"]
    ]
    return item


def _kb_arn(resources: dict) -> dict:
    return {"Fn::GetAtt": [_only(resources, "AWS::Bedrock::KnowledgeBase")[0], "KnowledgeBaseArn"]}


def test_knowledge_base_is_managed(resources):
    logical_id, kb = _only(resources, "AWS::Bedrock::KnowledgeBase")
    assert kb["KnowledgeBaseConfiguration"] == {
        "Type": "MANAGED",
        "ManagedKnowledgeBaseConfiguration": {"EmbeddingModelType": "MANAGED"},
    }
    assert "StorageConfiguration" not in kb
    assert logical_id != OLD_KNOWLEDGE_BASE


def test_data_source_is_the_managed_s3_connector(resources):
    logical_id, source = _only(resources, "AWS::Bedrock::DataSource")
    assert source["DataSourceConfiguration"] == {
        "Type": "MANAGED_KNOWLEDGE_BASE_CONNECTOR",
        "ManagedKnowledgeBaseConnectorConfiguration": {
            "ConnectorParameters": {
                "type": "S3",
                "version": "1",
                "connectionConfiguration": {
                    "bucketName": {"Ref": DOCUMENT_BUCKET},
                    "bucketOwnerAccountId": {"Ref": "AWS::AccountId"},
                },
                "filterConfiguration": {"inclusionPrefixes": ["knowledge-base/"]},
            }
        },
    }
    assert source["DataDeletionPolicy"] == "DELETE"
    assert "VectorIngestionConfiguration" not in source
    assert logical_id != OLD_DATA_SOURCE


def test_document_bucket_keeps_its_logical_id(resources):
    assert resources[DOCUMENT_BUCKET]["Type"] == "AWS::S3::Bucket"


def test_no_s3_vectors_or_titan(resources):
    assert not [k for k, v in resources.items() if v["Type"].startswith("AWS::S3Vectors::")]
    rendered = json.dumps(resources)
    assert "bedrock:Retrieve" in rendered  # positive control
    assert "titan-embed" not in rendered
    assert "s3vectors:" not in rendered


def test_knowledge_base_role_reads_only_its_documents(resources):
    _, kb = _only(resources, "AWS::Bedrock::KnowledgeBase")
    role_id = kb["RoleArn"]["Fn::GetAtt"][0]
    role = resources[role_id]["Properties"]
    assert role["AssumeRolePolicyDocument"]["Statement"] == [
        {
            "Action": "sts:AssumeRole",
            "Effect": "Allow",
            "Principal": {"Service": "bedrock.amazonaws.com"},
            "Condition": {"StringEquals": {"aws:SourceAccount": {"Ref": "AWS::AccountId"}}},
        }
    ]
    assert "ManagedPolicyArns" not in role
    bucket_arn = {"Fn::GetAtt": [DOCUMENT_BUCKET, "Arn"]}
    assert _statements(resources, role_id) == [
        {"Action": "s3:ListBucket", "Effect": "Allow", "Resource": bucket_arn},
        {
            "Action": "s3:GetObject",
            "Effect": "Allow",
            "Resource": {"Fn::Join": ["", [bucket_arn, "/knowledge-base/*"]]},
        },
    ]


@pytest.mark.parametrize(
    ("handler", "action"),
    [("on_event", "bedrock:StartIngestionJob"), ("is_complete", "bedrock:GetIngestionJob")],
)
def test_ingestion_handlers_have_one_bedrock_action_each(resources, handler, action):
    functions = _of_type(resources, "AWS::Lambda::Function").values()
    (function,) = [f for f in functions if f.get("Handler") == f"kb_ingestion.{handler}"]
    assert function["Runtime"] == "python3.14"
    assert _statements(resources, function["Role"]["Fn::GetAtt"][0]) == [
        {"Action": action, "Effect": "Allow", "Resource": _kb_arn(resources)}
    ]


def test_ingestion_runs_after_the_upload_and_the_data_source(resources):
    _, ingestion = _ingestion(resources)
    (upload,) = [
        k
        for k, p in _of_type(resources, "Custom::CDKBucketDeployment").items()
        if p.get("DestinationBucketKeyPrefix") == "knowledge-base/"
    ]
    data_source, _ = _only(resources, "AWS::Bedrock::DataSource")
    assert {upload, data_source} <= set(ingestion["DependsOn"])
    assert ingestion["Properties"]["DataSourceId"] == {"Fn::GetAtt": [data_source, "DataSourceId"]}


def test_mcp_server_switches_after_ingestion(resources):
    (runtime,) = [
        r
        for r in resources.values()
        if r["Type"] == "AWS::BedrockAgentCore::Runtime"
        and "KNOWLEDGE_BASE_ID" in r["Properties"]["EnvironmentVariables"]
    ]
    assert _ingestion(resources)[0] in runtime["DependsOn"]


def test_role_policy_outlives_the_knowledge_base(resources):
    kb_id, kb = _only(resources, "AWS::Bedrock::KnowledgeBase")
    role = {"Ref": kb["RoleArn"]["Fn::GetAtt"][0]}
    (policy_id,) = [k for k, p in _of_type(resources, "AWS::IAM::Policy").items() if role in p["Roles"]]
    assert policy_id in resources[kb_id]["DependsOn"]


def test_ingestion_waits_up_to_30_minutes(resources):
    waiters = [
        json.dumps(p["DefinitionString"])
        for k, p in _of_type(resources, "AWS::StepFunctions::StateMachine").items()
        if k.startswith("KnowledgeBase")
    ]
    assert len(waiters) == 1
    assert '\\"IntervalSeconds\\":30,\\"MaxAttempts\\":60' in waiters[0]


def test_mcp_server_retrieves_from_this_knowledge_base_only(resources):
    kb_id, _ = _only(resources, "AWS::Bedrock::KnowledgeBase")
    (runtime,) = [
        r
        for r in _of_type(resources, "AWS::BedrockAgentCore::Runtime").values()
        if "KNOWLEDGE_BASE_ID" in r["EnvironmentVariables"]
    ]
    assert runtime["EnvironmentVariables"]["KNOWLEDGE_BASE_ID"] == {"Fn::GetAtt": [kb_id, "KnowledgeBaseId"]}
    retrieval = [
        s
        for s in _statements(resources, runtime["RoleArn"]["Fn::GetAtt"][0])
        if "bedrock:Retrieve" in json.dumps(s["Action"])
    ]
    assert [(s["Action"], s["Resource"]) for s in retrieval] == [("bedrock:Retrieve", _kb_arn(resources))]


def test_outputs_keep_their_names(demo):
    template = demo["pms"][1].to_json()
    kb_id, _ = _only(template["Resources"], "AWS::Bedrock::KnowledgeBase")
    source_id, _ = _only(template["Resources"], "AWS::Bedrock::DataSource")
    names = ("DocumentsBucketName", "KnowledgeBaseId", "DataSourceId", "KnowledgeBaseArn")
    assert {name: template["Outputs"][name]["Value"] for name in names} == {
        "DocumentsBucketName": {"Ref": DOCUMENT_BUCKET},
        "KnowledgeBaseId": {"Fn::GetAtt": [kb_id, "KnowledgeBaseId"]},
        "DataSourceId": {"Fn::GetAtt": [source_id, "DataSourceId"]},
        "KnowledgeBaseArn": {"Fn::GetAtt": [kb_id, "KnowledgeBaseArn"]},
    }
