# CI/CD roles and tags

The deploy workflows in `.github/workflows/` assume AWS IAM roles through
GitHub's OIDC provider. Nothing in this repository creates the demo and branch
roles: the maintainers provision the OIDC provider and both roles in the target
account outside this repository. The AI review role is the exception; its
template is [`.github/ai-review/iam.yaml`](../.github/ai-review/iam.yaml) (see
the [AI review README](../.github/ai-review/README.md)). A fork that wants its
own demo or branch environments must provision equivalent roles in its own
account. This page is the contract those roles must meet.

## GitHub environments and secrets

| Environment           | Deployment branches             | Reviewers | Secret                | Used by                                                                               |
| --------------------- | ------------------------------- | --------- | --------------------- | ------------------------------------------------------------------------------------- |
| `demo`                | `main` only                     | optional  | `DEMO_ROLE_ARN`       | `demo-deploy.yml`, `model-eval.yml`                                                   |
| `branch-env-auto`     | `main` only                     | none      | `BRANCH_ENV_ROLE_ARN` | `branch-env.yml` (trusted authors), `branch-env-destroy.yml`, `branch-env-reaper.yml` |
| `branch-env-approval` | `main` only                     | required  | `BRANCH_ENV_ROLE_ARN` | `branch-env.yml` (forks and other authors)                                            |
| `ai-review`           | any (the lanes run for PR refs) | none      | `AI_REVIEW_ROLE_ARN`  | `ai-review-lane.yml`                                                                  |
| `deps-update`         | `main` only                     | none      | `DEPS_UPDATE_TOKEN`   | the weekly dependency refresh (`weekly-deps.yml`)                                     |

Store role ARNs as environment secrets, not variables: Actions logs print
variables, and an ARN contains the account ID. Optional repository variables:
`AWS_REGION` (default `us-east-1`), `OWNER_TAG` and `PURPOSE_TAG` (stack tags),
`BRANCH_ENV_REAPER_ARMED` (`true` lets the reaper delete; any other value
keeps it plan-only), and `DEMO_LIVEKIT_SECRET_NAME` (the name of the LiveKit
secret; set, the demo gets the LiveKit voice agent, branch environments never do).

`DEPS_UPDATE_TOKEN` is a fine-grained personal access token for this repository
only, with Contents and Pull requests read and write, owned by a machine user
with write permission. A GitHub App token does not work, because `gate.py` never
trusts a bot. Rotate it before it expires.

## Accepted risks

- **Approving a run in `branch-env-approval` deploys that pull request's
  templates with account-admin rights.** The default CDK bootstrap execution
  role has `AdministratorAccess`. Review the PR's code and infrastructure
  changes as you would an admin change before you approve.
- **PRs authored by the machine user `aws-latam-pace-blueprint-maintainer`
  deploy without a human approval.** That user has write permission and is not a
  bot, so `gate.py` trusts it like a maintainer. This covers the PRs Strands
  Factory opens and the weekly dependency refresh. Their templates deploy
  through the admin bootstrap role before anyone has reviewed them. The
  maintainers accept this for a sandbox account that holds only synthetic data.
  A person still reviews and merges every such PR.

## Required check: "Branch env: deploy + e2e"

`branch-env.yml` runs from `main` and posts one check run, **Branch env:
deploy + e2e**, on the PR's head SHA:

- `in_progress` while it deploys and tests;
- `success` or `failure` after the e2e tests;
- `action_required` when the author is a fork or has no write permission and
  the PR has a deployable change, until a maintainer comments
  `/deploy-env <full head sha>` or uses **Run workflow** (a docs-only PR gets
  the docs-only success below with no start or approval);
- `success` with "No deployable change: only docs changed" when every changed
  file is `*.md` outside `hotel_data/`, or under `documentation/`, `aidlc/`
  (sprint plans) or `.kiro/specs/` (feature specs).

To make it required, a repository admin adds a **separate** ruleset on `main`
(this repository does not create rulesets) with the rule "Require status checks
to pass" for `Branch env: deploy + e2e` from the **GitHub Actions** app, and an
**empty** bypass list. It must be a ruleset of its own because a bypass applies
to a whole ruleset: an admin bypass of the main protection ruleset would skip a
required check placed there too.

No workflow triggered by `pull_request` may have `checks: write` or
`statuses: write`, except the AI review lanes, which post their own `AI review:`
checks. `.github/scripts/tests/test_pr_report.py` enforces this.

## Trust policy

Each role has one `sts:AssumeRoleWithWebIdentity` statement for
`token.actions.githubusercontent.com`. Every condition is `StringEquals`, with
no wildcards:

| Claim              | Demo role                                                          | Branch role                                                                                                                     |
| ------------------ | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------- |
| `aud`              | `sts.amazonaws.com`                                                | `sts.amazonaws.com`                                                                                                             |
| `sub`              | `repo:<owner>/<name>:environment:demo`                             | `...:environment:branch-env-auto` and `...:environment:branch-env-approval`                                                     |
| `repository_id`    | the repository's numeric ID                                        | same                                                                                                                            |
| `job_workflow_ref` | `<owner>/<name>/.github/workflows/demo-deploy.yml@refs/heads/main`, `.../model-eval.yml@refs/heads/main` | `.../branch-env.yml@refs/heads/main`, `.../branch-env-destroy.yml@refs/heads/main`, `.../branch-env-reaper.yml@refs/heads/main` |

Set the maximum session duration to 1 hour; the deploy refreshes its credentials
before the e2e tests.

## Permissions

Both roles, each scoped to its own stacks (demo: `HotelPmsStack` and
`VirtualAssistantStack`; branch: `pr-*-HotelPmsStack` and
`pr-*-VirtualAssistantStack`):

- `sts:AssumeRole` and `sts:TagSession` on the four CDK bootstrap roles (deploy,
  file publishing, image publishing, lookup). The deploy runs through those
  roles.
- `cloudformation:DescribeStacks` and `cloudformation:ListStacks` on `*`, for
  stack outputs, the reaper and the capacity check.
- Cognito `AdminCreateUser`, `AdminDeleteUser`, `AdminGetUser`,
  `AdminSetUserPassword`, `AdminInitiateAuth`, `DescribeUserPool` and
  `DescribeUserPoolClient` on user pools whose `aws:cloudformation:stack-name`
  tag is one of the role's stacks, for the e2e test user.
- `secretsmanager:GetSecretValue` on secrets named `<stack>/*` for the role's
  stacks.
- `ecr-public:GetAuthorizationToken` and `sts:GetServiceBearerToken` on `*`,
  as in the AWS managed `AmazonElasticContainerRegistryPublicReadOnly` policy
  (neither action supports resource scoping, and a condition on
  `sts:AWSServiceName` is denied in practice), so the deploy logs Docker in to
  `public.ecr.aws` before it builds the images. Anonymous pulls from GitHub's
  runners hit Amazon ECR Public's data limit. A role without them still
  deploys, with a warning, and pulls anonymously.

The branch role can also tear environments down:

- `cloudformation:DeleteStack` and `DescribeStackResources` on the `pr-*`
  stacks, and `iam:PassRole` on the CDK execution role only when passed to
  `cloudformation.amazonaws.com`.
- `s3:ListBucket`, `ListBucketVersions`, `DeleteObject` and
  `DeleteObjectVersion` on `pr-*-hotelpms*` and `pr-*-virtualassist*` buckets,
  to empty a bucket that late access-log delivery left non-empty.
- `logs:DescribeLogGroups` on `*`, and `logs:DeleteLogGroup` on the `pr-*` log
  groups that Lambda and the AgentCore runtimes create outside the stacks:
  `/aws/lambda/pr-*-HotelPmsStack-*`,
  `/aws/lambda/pr-*-VirtualAssistantStack-*`,
  `/aws/bedrock-agentcore/runtimes/pr*HotelPmsStack_*`,
  `/aws/bedrock-agentcore/runtimes/pr_*_VirtualAssistantRuntime-*` and
  `/aws/vendedlogs/bedrock-agentcore/pr-*`. The demo role has no `logs:`
  permission.

The demo role can also run the model evaluation (`model-eval.yml`):

- `ssm:GetParameter` on `parameter/hotel-assistant/mcp-config`.
- `dynamodb:Query` on the `guest-email-index` index of the demo reservations
  table (`ReservationsTableName` in the `HotelPmsStack` outputs) and
  `dynamodb:BatchWriteItem` on the table, to delete the eval's earlier test
  reservations.
- `bedrock:InvokeModel` and `bedrock:InvokeModelWithResponseStream` on the
  models in
  [`model_set.py`](../packages/virtual-assistant/eval/model_set.py): each
  inference profile
  (`arn:aws:bedrock:<region>:<account>:inference-profile/<model ID>`) and the
  foundation model behind it, both per Region and without one, which global
  routing is evaluated against
  (`arn:aws:bedrock:*::foundation-model/<model ID without global. or us.>` and
  `arn:aws:bedrock:::foundation-model/<same>`).

The MCP client secret the eval reads is `HotelPmsStack/mcp-credentials`, which
the `<stack>/*` secret grant above covers.

Neither role needs IAM write permissions.

## Tag contract

| Tag                | Value                                        | Set by                                                |
| ------------------ | -------------------------------------------- | ----------------------------------------------------- |
| `cicd:repo`        | `<owner>/<name>` (`github.repository`)       | the deploy action; the stacks in a branch environment |
| `cicd:env`         | `demo` or `pr-<n>`                           | the deploy action; the stacks in a branch environment |
| `cicd:pr`          | `<n>`, branch environments only              | the deploy action and the stacks                      |
| `owner`, `purpose` | optional, from `OWNER_TAG` and `PURPOSE_TAG` | the deploy action                                     |

Both stacks of an environment carry the same tags. The destroy workflow and the
reaper delete an environment only when both stack names are
`pr-<n>-HotelPmsStack` and `pr-<n>-VirtualAssistantStack`, their `cicd:env` and
`cicd:pr` match that `<n>`, and their `cicd:repo` is this repository. The
capacity check counts every `cicd:env=pr-*` environment in the account, from any
repository, and refuses a new one once 20 exist.
