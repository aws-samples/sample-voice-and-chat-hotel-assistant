# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""Custom resource handlers that ingest the knowledge base documents and wait for the job to finish."""

import json

import boto3

# CloudFormation rejects responses over 4096 bytes, and each failure reason can be 2048 characters.
MAX_ERROR_CHARS = 1500


def on_event(event, context):
    """Start an ingestion job on create and update; do nothing on delete."""
    if event["RequestType"] == "Delete":
        return {"PhysicalResourceId": event["PhysicalResourceId"]}

    properties = event["ResourceProperties"]
    fingerprint = properties["Fingerprint"]
    response = boto3.client("bedrock-agent").start_ingestion_job(
        knowledgeBaseId=properties["KnowledgeBaseId"],
        dataSourceId=properties["DataSourceId"],
        description=f"Deployed documents {fingerprint[:12]}",
    )
    return {
        "PhysicalResourceId": f"ingestion-{fingerprint}",
        "Data": {"IngestionJobId": response["ingestionJob"]["ingestionJobId"]},
    }


def is_complete(event, context):
    """Report whether the job finished; raise if it failed or left any document out."""
    if event["RequestType"] == "Delete":
        return {"IsComplete": True}

    properties = event["ResourceProperties"]
    job_id = event["Data"]["IngestionJobId"]
    job = boto3.client("bedrock-agent").get_ingestion_job(
        knowledgeBaseId=properties["KnowledgeBaseId"],
        dataSourceId=properties["DataSourceId"],
        ingestionJobId=job_id,
    )["ingestionJob"]
    status, statistics = job["status"], job.get("statistics", {})

    if status in ("STARTING", "IN_PROGRESS", "STOPPING"):
        return {"IsComplete": False}
    if status == "COMPLETE" and statistics.get("numberOfDocumentsFailed", 0) == 0:
        return {"IsComplete": True, "Data": {"IngestionJobId": job_id}}

    message = (
        f"Ingestion job {job_id} ended {status}; statistics: {json.dumps(statistics)}; "
        f"failure reasons: {job.get('failureReasons', [])}"
    )
    print(message)
    raise RuntimeError(message[:MAX_ERROR_CHARS])
