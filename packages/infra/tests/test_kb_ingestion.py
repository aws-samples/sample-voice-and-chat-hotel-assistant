# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""The knowledge base ingestion custom resource fails the deploy when documents do not ingest."""

from unittest.mock import patch

import pytest

from stack.lambdas import kb_ingestion

FINGERPRINT = "0123456789abcdef"


def _event(request_type: str, **extra) -> dict:
    properties = {"KnowledgeBaseId": "KB1", "DataSourceId": "DS1", "Fingerprint": FINGERPRINT}
    return {"RequestType": request_type, "ResourceProperties": properties, **extra}


@pytest.fixture
def client():
    with patch.object(kb_ingestion.boto3, "client") as factory:
        yield factory.return_value


@pytest.mark.parametrize("request_type", ["Create", "Update"])
def test_create_and_update_start_a_job(client, request_type):
    client.start_ingestion_job.return_value = {"ingestionJob": {"ingestionJobId": "JOB1"}}

    result = kb_ingestion.on_event(_event(request_type), None)

    assert result == {"PhysicalResourceId": f"ingestion-{FINGERPRINT}", "Data": {"IngestionJobId": "JOB1"}}
    client.start_ingestion_job.assert_called_once_with(
        knowledgeBaseId="KB1", dataSourceId="DS1", description="Deployed documents 0123456789ab"
    )


def test_delete_calls_nothing(client):
    event = _event("Delete", PhysicalResourceId="ingestion-old")

    assert kb_ingestion.on_event(event, None) == {"PhysicalResourceId": "ingestion-old"}
    assert kb_ingestion.is_complete(event, None) == {"IsComplete": True}
    assert client.mock_calls == []


def _is_complete(client, **job):
    client.get_ingestion_job.return_value = {"ingestionJob": job}
    return kb_ingestion.is_complete(_event("Create", Data={"IngestionJobId": "JOB1"}), None)


@pytest.mark.parametrize("status", ["STARTING", "IN_PROGRESS", "STOPPING"])
def test_waits_while_the_job_runs(client, status):
    assert _is_complete(client, status=status) == {"IsComplete": False}
    client.get_ingestion_job.assert_called_once_with(knowledgeBaseId="KB1", dataSourceId="DS1", ingestionJobId="JOB1")


def test_complete_without_failed_documents_succeeds(client):
    result = _is_complete(client, status="COMPLETE", statistics={"numberOfDocumentsFailed": 0})
    assert result == {"IsComplete": True, "Data": {"IngestionJobId": "JOB1"}}


@pytest.mark.parametrize(("status", "failed"), [("FAILED", 0), ("STOPPED", 0), ("COMPLETE", 2)])
def test_a_job_that_missed_documents_raises(client, status, failed):
    with pytest.raises(RuntimeError) as error:
        _is_complete(
            client, status=status, statistics={"numberOfDocumentsFailed": failed}, failureReasons=["access denied"]
        )
    for detail in (status, f'"numberOfDocumentsFailed": {failed}', "access denied"):
        assert detail in str(error.value)


def test_long_failure_reasons_fit_in_the_cloudformation_response(client):
    with pytest.raises(RuntimeError) as error:
        _is_complete(client, status="FAILED", failureReasons=["x" * 2048] * 5)
    assert "FAILED" in str(error.value)
    assert len(str(error.value)) <= kb_ingestion.MAX_ERROR_CHARS
