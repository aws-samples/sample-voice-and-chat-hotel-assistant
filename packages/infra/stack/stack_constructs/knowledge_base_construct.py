# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""Amazon Bedrock managed knowledge base over the hotel documents, ingested as part of the deploy."""

from aws_cdk import CustomResource, Duration, FileSystem, Names, Stack
from aws_cdk import aws_bedrock as bedrock
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as _lambda
from aws_cdk import aws_s3_deployment as s3deploy
from aws_cdk import custom_resources as cr
from cdk_nag import NagSuppressions
from constructs import Construct

from .s3_constructs import PACEBucket


class KnowledgeBase(Construct):
    """Managed knowledge base with its S3 documents bucket, data source and ingestion."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        documents_path: str,
        s3_prefix: str = "knowledge-base/",
        description: str = "Managed knowledge base",
    ):
        """
        Initialize Knowledge Base construct.

        Args:
            scope: The scope in which to define this construct
            construct_id: The scoped construct ID
            documents_path: Local folder of documents (*.md and their *.metadata.json files), uploaded under
                            s3_prefix on every deploy and ingested whenever its content changes
            s3_prefix: S3 prefix for document storage
            description: Description for the knowledge base
        """
        super().__init__(scope, construct_id)

        # The bucket is retained outside branch environments: a new construct ID would orphan it on upgrade.
        self.document_bucket = PACEBucket(self, "DocumentBucket", lifecycle_rules=[])
        self.role = self._create_role(s3_prefix)
        self.knowledge_base = self._create_knowledge_base(description)
        self.data_source = self._create_data_source(s3_prefix)
        self._deploy_documents(documents_path, s3_prefix)

    def _create_role(self, s3_prefix: str) -> iam.Role:
        role = iam.Role(
            self,
            "ManagedRole",
            assumed_by=iam.ServicePrincipal(
                "bedrock.amazonaws.com",
                conditions={"StringEquals": {"aws:SourceAccount": Stack.of(self).account}},
            ),
        )
        role.add_to_policy(iam.PolicyStatement(actions=["s3:ListBucket"], resources=[self.bucket_arn]))
        role.add_to_policy(
            iam.PolicyStatement(
                actions=["s3:GetObject"], resources=[self.document_bucket.arn_for_objects(f"{s3_prefix}*")]
            )
        )
        NagSuppressions.add_resource_suppressions(
            role,
            [
                {
                    "id": "AwsSolutions-IAM5",
                    "reason": "The knowledge base reads every document and metadata file under its own prefix of the "
                    "documents bucket.",
                }
            ],
            apply_to_children=True,
        )
        return role

    def _create_knowledge_base(self, description: str) -> bedrock.CfnKnowledgeBase:
        scope = Construct(self, "ManagedKnowledgeBase")
        knowledge_base = bedrock.CfnKnowledgeBase(
            scope,
            "Resource",
            name=_unique_name(scope),
            description=description,
            role_arn=self.role.role_arn,
            knowledge_base_configuration=bedrock.CfnKnowledgeBase.KnowledgeBaseConfigurationProperty(
                type="MANAGED",
                managed_knowledge_base_configuration=bedrock.CfnKnowledgeBase.ManagedKnowledgeBaseConfigurationProperty(
                    embedding_model_type="MANAGED"
                ),
            ),
        )
        knowledge_base.node.add_dependency(self.role)
        return knowledge_base

    def _create_data_source(self, s3_prefix: str) -> bedrock.CfnDataSource:
        scope = Construct(self, "ManagedDataSource")
        # No chunking configuration: managed knowledge bases reject DEFAULT and SEMANTIC, and omitting it gives the
        # service default (fixed size, 300 tokens, 20% overlap).
        return bedrock.CfnDataSource(
            scope,
            "Resource",
            name=_unique_name(scope),
            knowledge_base_id=self.knowledge_base_id,
            data_deletion_policy="DELETE",
            data_source_configuration=bedrock.CfnDataSource.DataSourceConfigurationProperty(
                type="MANAGED_KNOWLEDGE_BASE_CONNECTOR",
                managed_knowledge_base_connector_configuration=bedrock.CfnDataSource.ManagedKnowledgeBaseConnectorConfigurationProperty(
                    connector_parameters={
                        "type": "S3",
                        "version": "1",
                        "connectionConfiguration": {
                            "bucketName": self.bucket_name,
                            "bucketOwnerAccountId": Stack.of(self).account,
                        },
                        "filterConfiguration": {"inclusionPrefixes": [s3_prefix]},
                    }
                ),
            ),
        )

    def _deploy_documents(self, documents_path: str, s3_prefix: str) -> None:
        """Upload the documents and, when they change, ingest them and fail the deploy if ingestion fails."""
        deployment = s3deploy.BucketDeployment(
            self,
            "DocumentsDeployment",
            sources=[s3deploy.Source.asset(documents_path)],
            destination_bucket=self.document_bucket,
            destination_key_prefix=s3_prefix,
        )

        provider = cr.Provider(
            self,
            "IngestionProvider",
            on_event_handler=self._ingestion_function("IngestionOnEvent", "on_event", "bedrock:StartIngestionJob"),
            is_complete_handler=self._ingestion_function(
                "IngestionIsComplete", "is_complete", "bedrock:GetIngestionJob"
            ),
            query_interval=Duration.seconds(30),
            total_timeout=Duration.minutes(30),
        )
        self.ingestion = CustomResource(
            self,
            "DocumentsIngestionJob",
            service_token=provider.service_token,
            properties={
                "KnowledgeBaseId": self.knowledge_base_id,
                "DataSourceId": self.data_source_id,
                "Fingerprint": FileSystem.fingerprint(documents_path),
            },
        )
        self.ingestion.node.add_dependency(deployment)
        self.ingestion.node.add_dependency(self.data_source)

        NagSuppressions.add_resource_suppressions(
            provider,
            [
                {"id": "AwsSolutions-IAM4", "reason": "Provider framework uses AWS managed policy for CloudWatch logs"},
                {
                    "id": "AwsSolutions-IAM5",
                    "reason": "Provider framework requires a wildcard to invoke any version of its handlers",
                },
                {
                    "id": "AwsSolutions-L1",
                    "reason": "Provider framework Lambda runtime is chosen by CDK and cannot be directly controlled",
                },
                {
                    "id": "AwsSolutions-SF1",
                    "reason": "The state machine is the CDK provider framework's internal waiter; the handlers log",
                },
                {
                    "id": "AwsSolutions-SF2",
                    "reason": "The state machine is the CDK provider framework's internal waiter; X-Ray is not needed",
                },
            ],
            apply_to_children=True,
        )

    def _ingestion_function(self, construct_id: str, handler: str, action: str) -> _lambda.Function:
        function = _lambda.Function(
            self,
            construct_id,
            runtime=_lambda.Runtime.PYTHON_3_14,
            handler=f"kb_ingestion.{handler}",
            code=_lambda.Code.from_asset("stack/lambdas"),
            timeout=Duration.seconds(60),
        )
        function.add_to_role_policy(iam.PolicyStatement(actions=[action], resources=[self.knowledge_base_arn]))
        NagSuppressions.add_resource_suppressions(
            function,
            [
                {"id": "AwsSolutions-IAM4", "reason": "Lambda uses AWS managed policy for CloudWatch logs"},
                {
                    "id": "AwsSolutions-L1",
                    "reason": "Python 3.14 like the other Lambda functions in this project; moving them all to "
                    "a newer runtime is a separate change.",
                },
            ],
            apply_to_children=True,
        )
        return function

    @property
    def bucket_name(self) -> str:
        """Get the S3 document bucket name where source documents are stored."""
        return self.document_bucket.bucket_name

    @property
    def bucket_arn(self) -> str:
        """Get the S3 document bucket ARN."""
        return self.document_bucket.bucket_arn

    @property
    def knowledge_base_id(self) -> str:
        """Get the Knowledge Base ID."""
        return self.knowledge_base.attr_knowledge_base_id

    @property
    def knowledge_base_arn(self) -> str:
        """Get the Knowledge Base ARN."""
        return self.knowledge_base.attr_knowledge_base_arn

    @property
    def data_source_id(self) -> str:
        """Get the Data Source ID."""
        return self.data_source.attr_data_source_id


def _unique_name(scope: Construct) -> str:
    return Names.unique_resource_name(scope, max_length=64, separator="-", allowed_special_characters="")
