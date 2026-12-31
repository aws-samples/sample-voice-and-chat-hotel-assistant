# Divergences: Python 3.15 and build hygiene

## The `DeployTimeSubstitutedFile` suppressions match no Lambda

- **Plan:** Eight `AwsSolutions-L1` suppressions sit on Lambda handlers that CDK provides.
- **Found:** The two for `DeployTimeSubstitutedFile` (`hotel_pms_stack.py`, `openapi_spec_s3_construct.py`) sit on a
  custom resource and a layer. The Lambda is the shared `BucketDeployment` singleton, which has its own suppression.
  Synth reports no error without them.
- **Done:** Kept both, as Requirement 4 says, with reasons that name `BucketDeployment`. They can be deleted later.

## `MessageProcessorLambda` is not in any stack

- **Plan:** All 13 repo-owned functions pass `AwsSolutions-L1` on 3.15.
- **Found:** No stack creates `MessageProcessingConstruct`, so synth and cdk-nag check only the other 12.
- **Done:** Moved it to `PYTHON_3_15` and removed its suppression like the rest. cdk-nag has not evaluated it.
