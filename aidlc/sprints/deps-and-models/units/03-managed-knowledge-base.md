# Unit: Managed knowledge base

Before merging this unit, run unit-completion.

**Description:** Replace the customer-managed knowledge base (S3 Vectors bucket and index, Titan Text Embeddings v2,
`knowledge_base_s3_vectors_construct.py`) with an Amazon Bedrock managed knowledge base
(`AWS::Bedrock::KnowledgeBase` `Type: MANAGED`) that uses the service-managed embedding model and reranker. Keep
the same S3 source documents (with their `*.md.metadata.json` sidecars), the in-stack upload and ingestion, and the
`KNOWLEDGE_BASE_ID` hand-off to the hotel MCP server. A managed knowledge base changes three shapes, and this unit
owns all three: the MCP server's `retrieve` call moves from `vectorSearchConfiguration` to
`managedSearchConfiguration` (`hotel_pms_simulation/mcp/server.py:62-76`; the `in` filter on hotel is still allowed);
chunking moves from `SEMANTIC` (not supported on managed knowledge bases) to `DEFAULT` or `FIXED_SIZE`
(`knowledge_base_s3_vectors_construct.py:237-245`); and the data source type becomes
`MANAGED_KNOWLEDGE_BASE_CONNECTOR`. The locked aws-cdk-lib 2.279.0 already has
`CfnKnowledgeBase.ManagedKnowledgeBaseConfigurationProperty`, so this unit changes no lockfile and no CDK version
(the aws-cdk-lib refresh is in Unit 05, after Unit 02 moves the CDK CLI). Give the managed knowledge base a new
construct ID or name suffix: changing `type` forces replacement, CloudFormation creates the new resource before
deleting the old one, and the name comes from the construct path (`Names.unique_resource_name`, construct :157-170).
Failing the deploy on failed ingestion needs a provider with an is-complete handler (today's `AwsCustomResource`
starts ingestion and does not wait, :378-379); a new repo-owned Lambda for it uses the repo's current Python runtime.

**Bounded Context Rationale:** The knowledge base is one CloudFormation resource group in `HotelPmsStack` with one
reader (the MCP server). It owns its data and lifecycle, plus the one reader call that must change with it.

**User Stories:**

- WHEN `HotelPmsStack` deploys THE SYSTEM SHALL create a managed knowledge base with the service-managed embedding
  model, sync the S3 hotel documents into it, and pass its ID to the MCP server as `KNOWLEDGE_BASE_ID`.
- WHEN a guest asks a hotel-knowledge question in chat THE SYSTEM SHALL answer from the managed knowledge base through
  the MCP server's `retrieve` tool using `managedSearchConfiguration`, filtered to the guest's hotel.
- THE SYSTEM SHALL keep the per-hotel metadata from the `*.md.metadata.json` sidecars through managed ingestion, so the
  hotel filter and the `hotel_name` field (`server.py:66-69,80`) still work; IF the managed connector does not honor
  the sidecars THEN the unit SHALL find the managed way to attach that metadata and the PR SHALL say which.
- THE SYSTEM SHALL no longer create the S3 Vectors bucket, the vector index or any grant on
  `amazon.titan-embed-text-v2:0`.
- WHEN an existing deployment of main upgrades with plain `cdk deploy --all` THE SYSTEM SHALL replace the old
  knowledge base without manual steps. Branch envs are fresh deploys, so the Demo deploy after merge (which upgrades
  the existing demo stacks) is the upgrade proof; the PR says so, and a person records that run's result in the PR.
- THE SYSTEM SHALL add an e2e test (`e2e/`) that asks a hotel-knowledge question in chat and checks the answer comes
  from the hotel's documents, so retrieval is proven by CI from then on.
- IF ingestion fails during deploy THEN THE SYSTEM SHALL fail the deployment (not report success with an empty
  knowledge base).
- THE SYSTEM SHALL keep least-privilege IAM: the knowledge base role reads only the documents bucket, and the MCP
  server may only `bedrock:Retrieve` on this knowledge base.

**NFRs:**

- `build` and `Branch env: deploy + e2e` pass on the PR's last commit; the branch env destroys cleanly. That check
  runs main's e2e suite, which asks no knowledge question, so it does not prove retrieval.
- Before merge, retrieval is covered by unit tests of the `retrieve` request shape and by the branch env deploy
  itself (a failed ingestion fails it). The new knowledge e2e test first runs in the Demo deploy after merge, because
  CI runs main's e2e suite; a person confirms that run is green.
- cdk-nag passes with no new suppression without a written reason.

**Risks:**

- Managed knowledge bases reject `vectorSearchConfiguration` and semantic chunking — owned in this unit (above).
- Changing the knowledge base type forces replacement, and the ID changes — mitigate by deriving the ID from the
  resource everywhere (no pinned exports) and proving the upgrade from main.
- Managed-KB ingestion time or quotas differ — mitigate by checking the
  [quotas](https://docs.aws.amazon.com/bedrock/latest/userguide/kb-managed-quotas.html) and the deploy timeout.

**Dependencies:** None (foundational unit)

**Merge hotspots:** `packages/hotel-pms-simulation/hotel_pms_simulation/mcp/server.py` — a certain conflict: Unit 1
ports it to fastmcp 4 and this unit changes the `retrieve` call; the second to merge rebases.
`packages/infra/stack/hotel_pms_stack.py` (Unit 5 changes Lambda runtimes).

**Suggested steps:**

- Step 1: managed knowledge base construct (new construct ID) replaces the S3 Vectors construct; chunking, data
  source type, ingestion that fails the deploy on failure, IAM; synth and unit tests.
- Step 2: MCP server `retrieve` on `managedSearchConfiguration`, sidecar metadata check.
- Step 3: knowledge e2e test; open the PR and get `Branch env: deploy + e2e` green.

## Implementation Reference

> ⚠ **This section applies only after all units are defined, validated, and
> the HANDOFF phase is reached.** Ignore this section during decomposition.

When ready to implement this unit, create three implementation documents:

1. **`requirements.md`** — Full requirements using EARS notation
2. **`design.md`** — Technical design document
3. **`tasks.md`** — Implementation task breakdown with checkpoints

See the handoff reference for detailed instructions on each document.
