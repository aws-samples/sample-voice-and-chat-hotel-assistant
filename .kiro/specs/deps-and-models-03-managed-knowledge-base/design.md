# Design: managed knowledge base

Requirements: [requirements.md](requirements.md). Unit:
[03-managed-knowledge-base.md](../../../aidlc/sprints/deps-and-models/units/03-managed-knowledge-base.md).

## Overview

One construct changes shape, one Lambda pair is added, and one MCP tool call changes. The outer construct
`KnowledgeBase` in `HotelPmsStack` keeps its ID, so the documents bucket (`KnowledgeBase/DocumentBucket`, retained
outside branch envs) and its upload keep their logical IDs. Inside it, the S3 Vectors bucket, index, Titan-based
knowledge base and S3 data source go away. A managed knowledge base and a managed S3 connector data source take
their place under new child IDs, and a provider-backed custom resource replaces the `AwsCustomResource` that started
ingestion without waiting.

```mermaid
flowchart LR
  subgraph HotelPmsStack
    subgraph KB["KnowledgeBase (construct ID kept)"]
      B[DocumentBucket<br/>kept] --> U[DocumentsDeployment<br/>BucketDeployment, kept]
      R[ManagedRole] --> K[ManagedKnowledgeBase<br/>Type MANAGED]
      K --> D[ManagedDataSource<br/>MANAGED_KNOWLEDGE_BASE_CONNECTOR, S3]
      U --> I[DocumentsIngestionJob<br/>Provider + is-complete]
      D --> I
    end
    K -- KNOWLEDGE_BASE_ID, Retrieve grant --> M[HotelAssistantMCP runtime]
  end
  M -- "retrieve(managedSearchConfiguration)" --> K
```

## Components

### `packages/infra/stack/stack_constructs/knowledge_base_construct.py` (new; replaces `knowledge_base_s3_vectors_construct.py`)

The old file is deleted with its `VectorBucket`, `VectorIndex`, `BedrockKnowledgeBase` and `DataSource` classes.
Nothing else imports them (only `hotel_pms_stack.py` imports `KnowledgeBase`).

`KnowledgeBase(scope, construct_id, *, documents_path, s3_prefix="knowledge-base/", description)` creates, in order:

| Child ID | Resource | Notes |
| --- | --- | --- |
| `DocumentBucket` | `PACEBucket` | Unchanged ID and props (requirement 1.6). |
| `ManagedRole` | `iam.Role` | Trust `bedrock.amazonaws.com` with `aws:SourceAccount = Stack.account`. Grants: `s3:ListBucket` on the bucket ARN and `s3:GetObject` on `<bucket ARN>/knowledge-base/*` (the `s3_prefix`; documents and sidecars live there), written as two explicit statements rather than `grant_read` (which adds `s3:GetBucket*`, `s3:List*` and the bucket's KMS actions). Requirement 6.1. |
| `ManagedKnowledgeBase` | `bedrock.CfnKnowledgeBase` | `knowledge_base_configuration=KnowledgeBaseConfigurationProperty(type="MANAGED", managed_knowledge_base_configuration=ManagedKnowledgeBaseConfigurationProperty(embedding_model_type="MANAGED"))`; no `storage_configuration`; `name` from `Names.unique_resource_name(<scope>, max_length=64, separator="-", allowed_special_characters="")` with a scope under the new child ID, so it differs from today's name; depends on the role's default policy. Requirements 1.1, 1.4. |
| `ManagedDataSource` | `bedrock.CfnDataSource` | `data_source_configuration=DataSourceConfigurationProperty(type="MANAGED_KNOWLEDGE_BASE_CONNECTOR", managed_knowledge_base_connector_configuration=ManagedKnowledgeBaseConnectorConfigurationProperty(connector_parameters={...}))` with `connector_parameters = {"type": "S3", "version": "1", "connectionConfiguration": {"bucketName": bucket.bucket_name, "bucketOwnerAccountId": Stack.account}, "filterConfiguration": {"inclusionPrefixes": [s3_prefix]}}`; `data_deletion_policy="DELETE"`; no `vector_ingestion_configuration` (service default chunking; `DEFAULT` and `SEMANTIC` are rejected); name from `Names.unique_resource_name` in its own scope. Requirements 1.2, 1.3. |
| `DocumentsDeployment` | `s3deploy.BucketDeployment` | Unchanged. |
| `DocumentsIngestionJob` | `CustomResource` on a `cr.Provider` | See below. New ID, because the resource type changes from `Custom::AWS`. |

Properties kept for callers: `bucket_name`, `bucket_arn`, `knowledge_base_id`, `knowledge_base_arn`,
`data_source_id`. `vector_bucket_arn` and `index_arn` are dropped (no caller uses them).

The `non_filterable_metadata_keys` parameter and the comment block about S3 Vectors' 2048-byte limit in
`hotel_pms_stack.py:221-240` go too: a managed knowledge base has no index configuration.

**Why keep the outer construct ID.** The documents bucket is `RemovalPolicy.RETAIN` outside branch envs. A new outer
ID would give it a new logical ID, so an upgrade would orphan the old bucket and create a second one. Only the
children whose type changes get new IDs.

**Why a new ID for the knowledge base.** Changing `KnowledgeBaseConfiguration.Type` forces replacement. With a new
logical ID, CloudFormation creates the new knowledge base and data source in the create phase, points the MCP
runtime at them, and deletes the old knowledge base, data source, index and vector bucket in the cleanup phase. With
the same logical ID it would still create before delete, but under the same generated name, which collides. The new
child ID changes the construct path, so `Names.unique_resource_name` gives a new name too.

### Ingestion custom resource: `packages/infra/stack/lambdas/kb_ingestion.py` (new)

Two handlers in one file, used by one `cr.Provider`:

- `on_event(event, context)`
  - `Create` or `Update`: call `bedrock-agent` `start_ingestion_job(knowledgeBaseId, dataSourceId, description)`
    and return `{"PhysicalResourceId": f"ingestion-{fingerprint}", "Data": {"IngestionJobId": job_id}}`.
  - `Delete`: return `{"PhysicalResourceId": event["PhysicalResourceId"]}` without calling Bedrock. This covers
    stack deletion and the Delete CloudFormation sends for the old physical ID after a fingerprint change
    (requirement 2.4).
- `is_complete(event, context)`
  - `Delete`: `{"IsComplete": True}`.
  - Otherwise read `IngestionJobId` from `event["Data"]` (the provider passes `on_event`'s result into the
    `is_complete` event) and call `get_ingestion_job`.
  - `STARTING` or `IN_PROGRESS`: `{"IsComplete": False}`.
  - `COMPLETE` with `statistics.numberOfDocumentsFailed == 0`: `{"IsComplete": True, "Data": {"IngestionJobId": ...}}`.
  - `COMPLETE` with failed documents, `FAILED` or `STOPPED`: raise `RuntimeError` with the status,
    `failureReasons` and `statistics`, so the provider fails the resource and CloudFormation shows the message
    (requirement 2.2).

Resource properties: `KnowledgeBaseId`, `DataSourceId`, `Fingerprint` (`FileSystem.fingerprint(documents_path)`,
as today). The fingerprint in the properties makes a document change an `Update`, which starts a new job.

The Lambdas: two `_lambda.Function`s with `Runtime.PYTHON_3_14`, `handler="kb_ingestion.on_event"` and
`"kb_ingestion.is_complete"`, `code=_lambda.Code.from_asset("stack/lambdas")` (as `agentcore_runtime_url.py` does),
`timeout=Duration.seconds(60)`. They use the Lambda runtime's bundled boto3: `StartIngestionJob` and
`GetIngestionJob` are long-standing operations, so no package needs bundling.

The provider: `cr.Provider(self, "IngestionProvider", on_event_handler=..., is_complete_handler=...,
query_interval=Duration.seconds(30), total_timeout=Duration.minutes(30))` (requirement 2.3). The custom resource
depends on `DocumentsDeployment` and `ManagedDataSource`.

IAM (requirement 6.3): each function gets one statement on the knowledge base ARN for the one call it makes:
`bedrock:StartIngestionJob` for `on_event`, `bedrock:GetIngestionJob` for `is_complete`. The Lambda basic execution managed policy and the provider framework's roles follow the
suppressions `agentcore_runtime_url.py` already writes: `AwsSolutions-IAM4` (managed logging policy),
`AwsSolutions-IAM5` (framework invokes its handlers with `:*`), `AwsSolutions-L1` (framework runtime chosen by CDK).
The is-complete provider adds a Step Functions waiter state machine; it gets `AwsSolutions-SF1` and
`AwsSolutions-SF2` suppressions with the reason that it is the CDK provider framework's internal waiter. Each
suppression carries its reason (requirement 6.4). Branch envs give every function an owned log group through the
existing aspect in `branch_env.py`, so no extra work is needed there.

### `packages/infra/stack/hotel_pms_stack.py`

- Construct the new `KnowledgeBase` with the same ID, `documents_path`, `s3_prefix` and a description without
  "S3 Vectors".
- Pass `knowledge_base_id` and `knowledge_base_arn` to `HotelAssistantMCPConstruct` as today (requirement 1.8).
- Keep the four outputs and their export names (requirement 1.7). No stack imports them, so a changed value is not
  blocked.

### `packages/infra/stack/stack_constructs/hotel_assistant_mcp_construct.py`

The `KnowledgeBaseAccess` statement keeps `bedrock:Retrieve` and drops `bedrock:RetrieveAndGenerate`
(requirement 6.2).

### `packages/hotel-pms-simulation/hotel_pms_simulation/mcp/server.py`

```python
search: dict[str, Any] = {"numberOfResults": max_results}
if hotel_ids:
    search["filter"] = {"in": {"key": "hotel_id", "value": hotel_ids}}
response = bedrock_agent.retrieve(
    knowledgeBaseId=knowledge_base_id,
    retrievalQuery={"text": query},
    retrievalConfiguration={"managedSearchConfiguration": search},
)
```

Formatting and error handling stay (requirement 3.3). Reranking is left at the service default (`MANAGED`), so no
`rerankingModelType` is sent. Unit 01 ports this file to fastmcp; whichever unit merges second rebases this hunk.

### `e2e/test_knowledge.py` (new)

Marked `model`, built like `test_chat.py`: send a message through `MessagingApiUrl` in a new conversation, poll the
conversation's messages every 5 s up to `REPLY_TIMEOUT_S = 120`, and pass when a reply from the assistant contains
the expected fact after `fold()`.

Question and fact: the chef of the Desierto restaurant at Paraíso Los Cabos, Enrique Olvera
(`hotel_data/hotel-knowledge-base/paraiso-los-cabos/gastronomia.md`). The question names the hotel, is asked in
Spanish like the documents, and the test passes on `olvera`. The name appears in no PMS file and is unlikely to be
guessed, so a pass means the answer came from the knowledge base. The build agent may pick another fact with the
same two properties, and records the choice in Findings.

`e2e/README.md` gets a row for the file. A new helper in `hotel_e2e.py`, if any, gets a test in `test_offline.py`.

## Upgrade path

The template diff from main for `HotelPmsStack` should show:

| Change | Resources |
| --- | --- |
| Added | `ManagedRole` (+ policy), `ManagedKnowledgeBase`, `ManagedDataSource`, `DocumentsIngestionJob`, the provider and its two handler functions, roles and waiter state machine |
| Removed | `VectorBucket`, `VectorIndex`, the old knowledge base role, `KnowledgeBase/KnowledgeBase/KnowledgeBase`, `KnowledgeBase/DataSource/DataSource`, `DocumentsIngestion` (`Custom::AWS`) and, if no other `AwsCustomResource` remains, its singleton Lambda |
| Modified | MCP runtime (`KNOWLEDGE_BASE_ID` value) and its policy; the four outputs' values |
| Unchanged | `DocumentBucket`, `DocumentsDeployment` |

The build attaches this `cdk diff` summary (or the equivalent from `cdk synth` compared with main's template) to the
PR. It proves the documents bucket is not replaced. Running it needs no AWS access when compared from two synths.

## Error handling

| Failure | Behaviour |
| --- | --- |
| Ingestion `FAILED`, `STOPPED`, or any failed document | Custom resource fails with status, reasons and statistics; deploy rolls back. |
| Ingestion not finished in 30 minutes | Provider fails the resource on `total_timeout`. |
| `StartIngestionJob` refused (data source not ready, conflict) | `on_event` raises; deploy fails with the API's message. If the branch env shows the data source is not ready when CloudFormation reports it created, the build adds a bounded retry in `on_event` and records it in Findings. |
| Connector denied an object read | The probe granted `GetObject` on the whole bucket; the prefix scope is first exercised by the branch env deploy, where a denied read shows as failed documents and fails the ingestion resource. If it does, the build records it in Findings rather than widening the grant silently. |
| MCP `retrieve` error | Logged and re-raised as today. |
| Fewer results than `max_results` | Normal; the tool formats what it got. |

## Testing strategy

| Requirement | Test | Where it runs |
| --- | --- | --- |
| 1.1-1.5, 1.7, 2.5, 6.1-6.3 | Template assertions in a new `packages/infra/tests/test_knowledge_base.py`, using the `demo` and `pr9001` synth fixtures from `test_branch_env.py` (move them to `tests/conftest.py` if needed): one `MANAGED` knowledge base without an embedding ARN; one data source of the managed connector type with the S3 parameters, `DELETE` policy and no chunking; no `AWS::S3Vectors::*`; no `titan-embed` or `s3vectors:` in any policy; KB role trust condition and its two S3 statements, `GetObject` on `knowledge-base/*` only; each ingestion handler role has only its own Bedrock action; MCP policy has `bedrock:Retrieve` only on the KB ARN; ingestion custom resource has the `Fingerprint` property and a Python 3.14 handler. | Local and `build` |
| 1.4 | Logical IDs: the knowledge base and data source logical IDs differ from main's (`KnowledgeBaseKnowledgeBase...`), `DocumentBucket`'s does not. | Local and `build` |
| 1.6 | `test_knowledge_base_documents_deploy_with_the_stack` updated: the `BucketDeployment` stays, and the ingestion resource is the new custom resource type instead of `Custom::AWS` with `StartIngestionJob`. | Local and `build` |
| 2.1-2.4 | Unit tests for `kb_ingestion.py` with a stubbed `bedrock-agent` client (`unittest.mock`): Create starts a job and returns its ID; Delete calls nothing; `is_complete` returns False while `IN_PROGRESS`, True on clean `COMPLETE`, and raises on `FAILED`, `STOPPED` and `COMPLETE` with failed documents. | Local and `build` |
| 3.1-3.4 | `test_mcp_server.py`: request has `managedSearchConfiguration.numberOfResults`, no `vectorSearchConfiguration`, the `in` filter only when `hotel_ids` is given. | Local and `build` |
| 2 (live) | Branch env deploy: a failed ingestion fails it. | `Branch env: deploy + e2e` |
| 5 | `e2e/test_knowledge.py`; `-m offline` still passes. | Offline part local and `build`; live part in the Demo deploy after merge |
| 4 | Demo deploy after merge upgrades the existing stacks. | `demo-deploy.yml` after merge, confirmed by a person |
| 6.4 | `pnpm exec nx run infra:synth` with cdk-nag. | Local and `build` |

## Done-check

The unit is done when all of these hold on the PR's last commit:

1. `build` passes (secret scan, lint, unit tests including the new infra and MCP tests, synth with cdk-nag).
2. `Branch env: deploy + e2e` passes and the branch env destroys cleanly. The deploy creates the managed knowledge
   base and waits for ingestion, so a green deploy proves ingestion. Main's e2e suite runs, so retrieval in chat is
   not proven here.
3. Both `AI review:` lanes have reported, and each real finding is fixed or answered.
4. The PR body states the upgrade-proof and e2e-after-merge plan from requirement 4.2 and carries the template diff
   summary.

After merge, a person records on the PR that the Demo deploy upgraded the stacks and that `test_knowledge.py`
passed in it. The software factory checks items 1 and 3 locally where it can (lint, tests, synth) and reads items
2 and 3 from the PR's checks. It does not deploy.
