# Requirements: managed knowledge base

Unit: [aidlc/sprints/deps-and-models/units/03-managed-knowledge-base.md](../../../aidlc/sprints/deps-and-models/units/03-managed-knowledge-base.md).
The sprint has no `contracts.md`.

## Goal

Replace the customer-managed hotel knowledge base (S3 Vectors bucket and index, Titan Text Embeddings v2) in
`HotelPmsStack` with an Amazon Bedrock managed knowledge base that uses the service-managed embedding model and
reranker. The source documents, their in-stack upload and ingestion, and the `KNOWLEDGE_BASE_ID` hand-off to the
hotel MCP server stay. The MCP server's `retrieve` call moves to `managedSearchConfiguration`, and a new e2e test
proves retrieval in chat from then on.

## Measurements

A throwaway probe on 2026-12-31 in the hotel sandbox account (us-east-1, boto3/botocore 1.45.7, the version both
`packages/infra` and `packages/hotel-pms-simulation` lock) created a managed knowledge base and an S3
`MANAGED_KNOWLEDGE_BASE_CONNECTOR` data source, ingested two documents, queried them and deleted everything.

| What | Found |
| --- | --- |
| `CreateKnowledgeBase` with `type: MANAGED`, `embeddingModelType: MANAGED` | ACTIVE in 13 s |
| `CreateDataSource` with `chunkingStrategy: DEFAULT` | Rejected: `ValidationException`, the enum is `[FIXED_SIZE, NONE]`. Leaving `vectorIngestionConfiguration` out gives the documented default (fixed size, 300 tokens, 20% overlap). |
| `CreateDataSource` with no chunking configuration, `inclusionPrefixes: ["knowledge-base/"]` | AVAILABLE in 10 s |
| Ingestion of 2 documents and 2 sidecars | COMPLETE in 132 s; 2 documents and 2 metadata documents scanned, 2 indexed, 0 failed |
| Short-form sidecar, as the repo has today: `{"metadataAttributes": {"hotel_id": "H-A", ...}}` | Honored: `in` filter on `hotel_id` returned only that document, with `hotel_id` and `hotel_name` in `metadata` |
| Typed sidecar, as the managed connector docs show: `{"hotel_id": {"value": {"type": "STRING", "stringValue": "H-B"}}}` | Honored the same way |
| `retrieve` with `managedSearchConfiguration: {numberOfResults: 5, filter: {in: ...}}` | Accepted |
| `retrieve` with `vectorSearchConfiguration` on the managed knowledge base | `ValidationException: vectorSearchConfiguration is not supported for managed knowledge bases` |
| `retrieve` with no filter and `numberOfResults: 5` over 2 near-identical documents | Returned 1 result: the managed reranker can return fewer results than asked for |

So the 28 sidecars under `hotel_data/hotel-knowledge-base/` stay as they are, and the user story's "managed way to
attach metadata" fallback is not needed.

Other facts read from the code and the docs:

- The managed knowledge base needs no model grant: embedding and reranking are service-managed
  ([prerequisites](https://docs.aws.amazon.com/bedrock/latest/userguide/kb-managed-prereqs.html)). Its role needs
  `s3:ListBucket` on the documents bucket and `s3:GetObject` on its objects
  ([service role](https://docs.aws.amazon.com/bedrock/latest/userguide/kb-managed-permissions.html)).
- The embedding model type and the chunking strategy cannot change after creation, so both are set once here.
- The locked aws-cdk-lib 2.279.0 has `CfnKnowledgeBase.ManagedKnowledgeBaseConfigurationProperty` and
  `CfnDataSource.ManagedKnowledgeBaseConnectorConfigurationProperty`; `connectorParameters` is free-form JSON.
- No stack imports the knowledge base outputs (`KnowledgeBaseId`, `KnowledgeBaseArn`, `DataSourceId`,
  `DocumentsBucketName`); `hotel_data/scripts/upload_and_ingest_documents.py` and the post-deploy tests read them
  by output name.
- [Quotas](https://docs.aws.amazon.com/bedrock/latest/userguide/kb-managed-quotas.html): 600 `Retrieve` requests
  per minute per knowledge base and 50 concurrent ingestion jobs; neither limits this corpus (28 documents).
- The repo's current Lambda runtime is Python 3.14 (`_lambda.Runtime.PYTHON_3_14` throughout `packages/infra`).

## Requirements

### 1. Managed knowledge base in `HotelPmsStack`

**User story:** As the operator of the demo, I want the hotel knowledge base to be a Bedrock managed knowledge
base, so that I do not run a vector store or pay for an embedding model.

1. WHEN `HotelPmsStack` synthesizes THE SYSTEM SHALL contain one `AWS::Bedrock::KnowledgeBase` with
   `KnowledgeBaseConfiguration.Type: MANAGED` and no `EmbeddingModelArn` or `EmbeddingModelConfiguration`
   (managed embedding).
2. THE SYSTEM SHALL contain one `AWS::Bedrock::DataSource` of type `MANAGED_KNOWLEDGE_BASE_CONNECTOR` whose
   connector parameters are `type: S3`, `version: "1"`, the documents bucket and account, and inclusion prefix
   `knowledge-base/`, with `DataDeletionPolicy: DELETE`.
3. THE data source SHALL set no chunking configuration, so the service default applies (fixed size, 300 tokens,
   20% overlap). It SHALL NOT use `SEMANTIC` or `DEFAULT` (both rejected for managed knowledge bases).
4. THE knowledge base and data source SHALL sit under construct IDs that differ from today's, so their logical IDs
   and generated names change and CloudFormation creates the new knowledge base before it deletes the old one.
5. THE SYSTEM SHALL NOT create an `AWS::S3Vectors::VectorBucket`, an `AWS::S3Vectors::Index`, or any IAM statement
   naming `amazon.titan-embed-text-v2:0` or an `s3vectors:` action.
6. THE documents bucket, its `knowledge-base/` prefix, and the upload of `hotel_data/hotel-knowledge-base/` with the
   stack (`BucketDeployment`) SHALL stay. The sidecars keep their current short form (see Measurements).
7. THE stack outputs `DocumentsBucketName`, `KnowledgeBaseId`, `DataSourceId` and `KnowledgeBaseArn` SHALL keep
   their names and take their values from the new resources.
8. THE MCP server's `KNOWLEDGE_BASE_ID` environment variable and its `bedrock:Retrieve` grant SHALL reference the
   new knowledge base's attributes, never a literal or an import.

### 2. Ingestion fails the deploy when it fails

**User story:** As the operator, I want a deploy to fail when the documents do not ingest, so that a green deploy
never hides an empty knowledge base.

1. WHEN the documents' fingerprint changes, or on the first create, THE SYSTEM SHALL start an ingestion job after
   the documents upload and the data source exist, and SHALL wait for it to finish before the custom resource
   reports success.
2. IF the ingestion job ends `FAILED` or `STOPPED`, or reports `numberOfDocumentsFailed > 0`, THEN the custom
   resource SHALL fail with the job's status, failure reasons and statistics, and the deploy SHALL fail.
3. IF the job has not finished within 30 minutes THEN the custom resource SHALL fail.
4. WHEN the stack is deleted, or the custom resource is replaced, THE SYSTEM SHALL succeed without calling Bedrock.
5. THE wait SHALL use a CDK `custom_resources.Provider` with an is-complete handler (not `AwsCustomResource`, which
   starts the job and returns). Any new repo-owned Lambda SHALL use `Runtime.PYTHON_3_14`.

### 3. The MCP server queries with `managedSearchConfiguration`

**User story:** As a guest in chat, I want hotel questions answered from my hotel's documents, so that the answer
is about the right hotel.

1. WHEN `query_hotel_knowledge` runs THE SYSTEM SHALL call `retrieve` with
   `retrievalConfiguration.managedSearchConfiguration.numberOfResults = max_results` and no
   `vectorSearchConfiguration`.
2. WHEN `hotel_ids` is given THE SYSTEM SHALL add `managedSearchConfiguration.filter = {"in": {"key": "hotel_id",
   "value": hotel_ids}}`; WHEN it is not given THE SYSTEM SHALL send no filter.
3. THE tool's output format (hotel name from `metadata.hotel_name`, text, score) and its error handling SHALL stay.
   Fewer results than `max_results` is a normal answer.
4. THE unit tests in `packages/hotel-pms-simulation/tests/test_mcp_server.py` SHALL assert the new request shape,
   with and without `hotel_ids`.

### 4. Upgrade of an existing deployment

**User story:** As someone who deployed main before this change, I want `cdk deploy --all` to move me to the
managed knowledge base, so that I take no manual steps.

1. WHEN a stack deployed from main before this unit updates with this unit's template THE SYSTEM SHALL create the
   managed knowledge base, its data source and ingestion, switch the MCP server to it, and delete the old knowledge
   base, data source, vector index and vector bucket, without manual steps.
2. THE PR description SHALL say that branch envs are fresh deploys, that the Demo deploy after merge (an upgrade of
   the existing demo stacks) is the upgrade proof, and that a person records that run's result on the PR.

### 5. Retrieval is proven by an e2e test

**User story:** As a maintainer, I want CI to ask a hotel-knowledge question on every deploy, so that a broken
knowledge base fails a check.

1. THE SYSTEM SHALL add a test under `e2e/` marked `model` that sends a chat message through the messaging API
   asking a question whose answer is in one hotel's documents under `hotel_data/hotel-knowledge-base/` and not in
   the PMS data (`hotel_data/hotel_pms_data/`), for example a hotel's check-in time.
2. WHEN the reply arrives within the suite's reply timeout THE test SHALL pass only if it contains the fact from
   that hotel's documents, compared without case or accents, reusing the helpers in `e2e/hotel_e2e.py`.
3. `e2e/README.md` SHALL list the new test.
4. THE offline tests (`-m offline`) SHALL still pass, and any new helper in `hotel_e2e.py` SHALL get an offline test.

### 6. Least privilege

**User story:** As a security reviewer, I want each role limited to what it uses.

1. THE knowledge base role SHALL trust `bedrock.amazonaws.com` with an `aws:SourceAccount` condition equal to the
   stack account, and SHALL be allowed only `s3:ListBucket` on the documents bucket and `s3:GetObject` on objects
   under the `knowledge-base/` prefix (the documents and their sidecars).
2. THE MCP runtime role SHALL be allowed `bedrock:Retrieve` on this knowledge base's ARN only. The current
   `bedrock:RetrieveAndGenerate` grant, which the server does not call, SHALL be removed.
3. THE ingestion `on_event` handler role SHALL be allowed only `bedrock:StartIngestionJob`, and the `is_complete`
   handler role only `bedrock:GetIngestionJob`, each on this knowledge base's ARN (plus the Lambda logging policy the
   repo already uses).
4. cdk-nag (`AwsSolutionsChecks`) SHALL pass on synth, and every new suppression SHALL carry a written reason.

## Non-functional requirements

- `build` and `Branch env: deploy + e2e` pass on the PR's last commit, and the branch env destroys cleanly. That
  check runs main's e2e suite, so before merge it proves the deploy, including ingestion (requirement 2), but not
  retrieval in chat.
- Before merge, retrieval is covered by the unit tests of the `retrieve` shape (requirement 3.4) and by synth tests
  of the template (requirements 1, 2, 6). The new knowledge e2e test first runs in the Demo deploy after merge; a
  person confirms that run is green on the PR.
- No lockfile and no CDK version changes in this unit.
- The software factory has a Bedrock sandbox only and cannot deploy or read AWS resources. Its evidence is local
  lint, tests and synth; deploy and e2e evidence comes from the PR's CI jobs or from a named person after merge.

## Coverage

| Unit item | Kind | Status | Covered by |
| --- | --- | --- | --- |
| Managed KB with service-managed embedding, documents synced, ID passed as `KNOWLEDGE_BASE_ID` | Story | covered | 1.1-1.3, 1.6, 1.8, 2.1 |
| Chat answers from the managed KB through `retrieve` with `managedSearchConfiguration`, filtered to the hotel | Story | covered | 3.1-3.3, 5 |
| Per-hotel metadata from sidecars survives managed ingestion; fallback if not | Story | covered | Measurements (both forms honored), 1.6, 3.2-3.3 |
| No S3 Vectors bucket, index or Titan grant | Story | covered | 1.5 |
| Plain `cdk deploy --all` upgrades main; Demo deploy is the upgrade proof, recorded by a person | Story | covered | 1.4, 4.1-4.2 |
| Knowledge e2e test in `e2e/` | Story | covered | 5.1-5.4 |
| Failed ingestion fails the deploy | Story | covered | 2.1-2.5 |
| Least-privilege IAM for KB role and MCP server | Story | covered | 6.1-6.3 |
| `build` and branch env pass; env destroys cleanly | NFR | covered | Non-functional requirements |
| Retrieval covered before merge by unit tests and the deploy; e2e confirmed after merge | NFR | covered | 2, 3.4, Non-functional requirements |
| cdk-nag with reasons for suppressions | NFR | covered | 6.4 |
| Managed KB rejects `vectorSearchConfiguration` and semantic chunking | Risk | covered | Measurements, 1.3, 3.1 |
| Type change forces replacement and a new ID | Risk | covered | 1.4, 1.7-1.8, 4.1 |
| Ingestion time and quotas | Risk | covered | Measurements (132 s for 2 documents, quotas), 2.3 |
| aws-cdk-lib 2.279.0 has the L1 shapes; no lockfile or CDK change | Decision | covered | Measurements, Non-functional requirements |
| New construct ID (create before delete, name from construct path) | Decision | covered | 1.4 |
| New Lambda on the repo's current Python runtime | Decision | covered | 2.5 |
| Service-managed embedding and reranking (owner, elaboration Question 3) | Decision | covered | 1.1, 3.1 |
| Default chunking and a 30-minute ingestion limit (owner, spec chat) | Decision | covered | 1.3, 2.3 |
