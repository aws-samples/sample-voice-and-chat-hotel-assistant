# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Reap branch environments whose pull request is closed or older than a TTL.

An environment pr-<n> is two stacks: pr-<n>-HotelPmsStack exports values that pr-<n>-VirtualAssistantStack
imports, so VirtualAssistantStack is deleted first and HotelPmsStack only after that delete finished.
Runs from the default branch on a schedule. It never deploys and never runs PR code.

Safety model, ported from the FdA reap-orphan-envs.sh:
  - plan-only unless armed (REAP_ARMED=1 or --armed). Arm after watching real cycles.
  - only stack names matching ^pr-[0-9]+-(VirtualAssistantStack|HotelPmsStack)$ are considered, so the demo stacks
    and anything else are never enumerated and a diffing bug cannot reach them.
  - round-trip guard: tags cicd:env and cicd:pr must both agree with the number in the stack name, and
    cicd:repo must name this repository, so a stack another repository deployed into the account is never reaped.
    A refusal of either stack refuses the whole environment.
  - REAP_MAX (default 5): more candidate environments than that means the listing is wrong, so act on nothing.
  - REAP_PER_RUN (default 2): at most that many environments are deleted per run, the rest wait for the next run.
    Two serial stack deletes take a while, and the role session lasts one hour.
  - after both stacks are gone, the log groups Lambda and the AgentCore runtimes created outside the stacks, and the
    stack-named ones custom-resource providers recreate during the delete, are deleted by prefixes built from the environment number and the stack names (log_group_prefixes). A failure
    there, such as a missing logs permission, is a warning: the stacks are already gone.

usage: reap.py [--armed | --plan-only] [--ttl-days N] [--repo OWNER/NAME] [--pr N]
       --pr N considers only the two stacks of pr-N (teardown after PR close), with the same guards; it still
       refuses when PR N is open. Armed, for a closed PR whose stacks are already gone, it deletes only the
       environment's leftover log groups.
       reads GH_TOKEN and AWS credentials from the environment (aws CLI), GITHUB_REPOSITORY as default repo.
exit:  0 ok; 1 guard refusal or a failed deletion; 2 usage
"""

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
import urllib.request

# Stack suffixes in delete order (the reverse of deploy order). env-name.sh holds the same two; a test keeps them equal.
STACKS = ("VirtualAssistantStack", "HotelPmsStack")
STACK_RE = re.compile(r"^pr-([0-9]+)-(VirtualAssistantStack|HotelPmsStack)$")
DEFAULT_TTL_DAYS = 14
DEFAULT_MAX = 5
DEFAULT_PER_RUN = 2
DELETE_ATTEMPTS = 4
SETTLE_SECONDS = 120  # S3 server access log delivery is best effort and usually lands within minutes
# Tag contract shared with the deploy workflow and packages/infra/app.py.
TAG_REPO, TAG_ENV, TAG_PR = "cicd:repo", "cicd:env", "cicd:pr"


ARN_RE = re.compile(r"arn:aws[a-z-]*:[^\s\"',]*")
ACCOUNT_RE = re.compile(r"(?<![0-9])[0-9]{12}(?![0-9])")


def mask(text: str) -> str:
    """The logs are public: hide ARNs and account IDs before printing anything AWS returned."""
    return ACCOUNT_RE.sub("************", ARN_RE.sub("arn:***", text or ""))


def run_aws(*args: str) -> dict:
    proc = subprocess.run(["aws", *args, "--output", "json"], capture_output=True, text=True)
    if proc.returncode != 0:
        print(f"reap: aws {' '.join(args[:2])} exited {proc.returncode}: {mask(proc.stderr.strip())}", file=sys.stderr)
        raise subprocess.CalledProcessError(proc.returncode, ["aws", *args[:2]], proc.stdout, proc.stderr)
    return json.loads(proc.stdout) if proc.stdout.strip() else {}


def describe_stack(name: str, aws=run_aws) -> list[dict]:
    """The named stack, or [] when it does not exist (a destroy for a PR that never had an environment)."""
    try:
        return aws("cloudformation", "describe-stacks", "--stack-name", name).get("Stacks", [])
    except subprocess.CalledProcessError as e:
        if "does not exist" in (e.stderr or ""):
            return []
        raise


def open_pr_numbers(repo: str) -> set[int]:
    """Numbers of all open PRs. Raises on any failure: an empty answer from a broken listing must not look real."""
    numbers, page = set(), 1
    while True:
        req = urllib.request.Request(
            f"https://api.github.com/repos/{repo}/pulls?state=open&per_page=100&page={page}",
            headers={"Authorization": f"Bearer {os.environ['GH_TOKEN']}", "Accept": "application/vnd.github+json",
                     "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "hotel-reap"},
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            items = json.loads(resp.read())
        numbers.update(p["number"] for p in items)
        if len(items) < 100:
            return numbers
        page += 1


def list_stacks(aws=run_aws) -> list[dict]:
    stacks, token = [], None
    while True:
        resp = aws("cloudformation", "describe-stacks", *(["--starting-token", token] if token else []))
        stacks += resp.get("Stacks", [])
        token = resp.get("NextToken")
        if not token:
            return stacks


def _tags(stack: dict) -> dict:
    return {t["Key"]: t["Value"] for t in stack.get("Tags", [])}


def env_stacks(n: int) -> list[str]:
    """The stack names of environment pr-<n>, in delete order."""
    return [f"pr-{n}-{suffix}" for suffix in STACKS]


def _created(stack: dict) -> dt.datetime:
    created = stack["CreationTime"]
    return dt.datetime.fromisoformat(created.replace("Z", "+00:00")) if isinstance(created, str) else created


def plan(stacks, open_prs, now, repo, ttl_days=DEFAULT_TTL_DAYS):
    """Return (reap, refused, kept). reap: [{env, pr, reason, stacks}] with stacks in delete order;
    refused/kept: [(name, why)]."""
    envs = {}
    for s in stacks:
        m = STACK_RE.match(s["StackName"])
        if m:  # anything else is never enumerated: the demo stacks and every other stack
            envs.setdefault(int(m.group(1)), []).append(s)
    reap, refused, kept = [], [], []
    for n in sorted(envs):
        members = envs[n]
        bad = []
        for s in members:
            tags = _tags(s)
            if tags.get(TAG_ENV) != f"pr-{n}" or tags.get(TAG_PR) != str(n):
                bad.append((s["StackName"], f"round-trip guard: tags {TAG_ENV}={tags.get(TAG_ENV)!r} {TAG_PR}={tags.get(TAG_PR)!r} do not match name"))
            elif tags.get(TAG_REPO) != repo:
                bad.append((s["StackName"], f"round-trip guard: tag {TAG_REPO}={tags.get(TAG_REPO)!r} is not {repo!r}"))
        if bad:
            refused += bad  # one refused stack refuses the environment: its sibling is not deleted either
            continue
        names = {s["StackName"] for s in members}
        ordered = [name for name in env_stacks(n) if name in names]
        if n not in open_prs:
            reason = "PR is closed"
        elif now - min(_created(s) for s in members) > dt.timedelta(days=ttl_days):
            reason = f"older than {ttl_days} days"
        else:
            kept += [(name, "PR open and within TTL") for name in ordered]
            continue
        reap.append({"env": f"pr-{n}", "pr": n, "reason": reason, "stacks": ordered})
    return reap, refused, kept


def failed_buckets(name: str, aws=run_aws) -> list[str]:
    """Buckets of this stack that failed to delete.

    CloudFormation names a generated bucket after the stack, lower-cased and truncated to fit the logical id
    (SPO saw pr-175-smart-product-onbo-configurationbucket...), so only pr-<n>- plus the first five letters of the
    suffix are checked (pr-1-hotel..., pr-1-virtu...), on top of the bucket being one of this stack's own resources.
    """
    m = STACK_RE.match(name)
    if not m:
        return []
    prefix = f"pr-{m.group(1)}-{m.group(2).lower()[:5]}"
    resources = aws("cloudformation", "describe-stack-resources", "--stack-name", name).get("StackResources", [])
    return [
        r["PhysicalResourceId"]
        for r in resources
        if r.get("ResourceType") == "AWS::S3::Bucket"
        and r.get("ResourceStatus") == "DELETE_FAILED"
        and (r.get("PhysicalResourceId") or "").startswith(prefix)
    ]


def empty_bucket(bucket: str, aws=run_aws, rounds: int = 50) -> int:
    """Delete every object version and delete marker in the bucket, 1000 at a time. Returns how many it deleted."""
    deleted = 0
    for _ in range(rounds):
        page = aws("s3api", "list-object-versions", "--bucket", bucket, "--max-items", "1000")
        objects = [{"Key": v["Key"], "VersionId": v["VersionId"]} for v in page.get("Versions") or []]
        objects += [{"Key": m["Key"], "VersionId": m["VersionId"]} for m in page.get("DeleteMarkers") or []]
        if not objects:
            return deleted
        aws("s3api", "delete-objects", "--bucket", bucket, "--delete", json.dumps({"Objects": objects, "Quiet": True}))
        deleted += len(objects)
    raise RuntimeError(f"{bucket} still has objects after {rounds} rounds")


def delete_stack(name: str, aws=run_aws, log=print, sleep=time.sleep) -> bool:
    """Delete the stack, and recover from the one failure seen in practice.

    S3 delivers server access logs late, so a log can land in the logs bucket after its autoDeleteObjects custom
    resource emptied it, and CloudFormation then fails to delete the non-empty bucket. Then: wait for delivery to
    settle, empty this stack's failed buckets, and delete again. Any other failure is returned as is.
    """
    for attempt in range(1, DELETE_ATTEMPTS + 1):
        try:
            aws("cloudformation", "delete-stack", "--stack-name", name)
            aws("cloudformation", "wait", "stack-delete-complete", "--stack-name", name)
            return True
        except subprocess.CalledProcessError as e:
            buckets = failed_buckets(name, aws) if attempt < DELETE_ATTEMPTS else []
            if not buckets:
                log(f"reap: FAILED to delete {name} (attempt {attempt}): {e}")
                return False
            log(f"reap: {name}: buckets not empty after delete attempt {attempt}: {buckets}; "
                f"waiting {SETTLE_SECONDS}s for log delivery, then emptying them and deleting again")
            sleep(SETTLE_SECONDS)
            for bucket in buckets:
                log(f"reap: emptied {bucket}: {empty_bucket(bucket, aws)} object versions")
    return False


# The deploy role may delete log groups only under these patterns (github-cicd-bootstrap, branch role). Every prefix
# log_group_prefixes returns must fall inside one of them; a test checks it.
LOG_GROUP_GRANTS = (
    "/aws/lambda/pr-*-HotelPmsStack-*",
    "/aws/lambda/pr-*-VirtualAssistantStack-*",
    "/aws/bedrock-agentcore/runtimes/pr*HotelPmsStack_*",
    "/aws/bedrock-agentcore/runtimes/pr_*_VirtualAssistantRuntime-*",
    "/aws/vendedlogs/bedrock-agentcore/pr-*",
    "pr-*-HotelPmsStack-*",
    "pr-*-VirtualAssistantStack-*",
)


def log_group_prefixes(n: int) -> list[str]:
    """Prefixes of the log groups that environment pr-<n> leaves behind after both stacks are deleted.

    Lambda and the AgentCore runtimes create most of these at run time, outside the stacks. The pr-<n>-<Stack>-...
    groups are the stacks' own (OwnedLogGroup, no /aws/ prefix): the CDK custom-resource providers (BucketDeployment,
    S3 auto-delete-objects, AwsCustomResource) write to them again while their delete handlers run, after
    CloudFormation removed them, so they come back once the stack is gone. The runtime names come from the
    stack names with the dashes dropped (pr<n>HotelPmsStack_...) or replaced by underscores
    (pr_<n>_VirtualAssistantRuntime-...). Each prefix ends in a non-digit, so pr-1 never matches pr-12.
    shortcut: CloudFormation cuts some generated function names to pr-<n>-VirtualAssistantS-..., which these
    prefixes (and the role) do not cover; widen both together if those groups matter.
    """
    return [
        *(f"/aws/lambda/pr-{n}-{suffix}-" for suffix in STACKS),
        f"/aws/bedrock-agentcore/runtimes/pr{n}HotelPmsStack_",
        f"/aws/bedrock-agentcore/runtimes/pr_{n}_VirtualAssistantRuntime-",
        f"/aws/vendedlogs/bedrock-agentcore/pr-{n}-",
        *(f"pr-{n}-{suffix}-" for suffix in STACKS),
    ]


def clean_log_groups(n: int, aws=run_aws, log=print) -> None:
    """Delete the leftover log groups of pr-<n>. Called only after both stacks are gone.

    Never fails the run: the stacks, which are what cost money, are already deleted, and the deploy role may lack a
    logs permission. Each failure is logged as a warning and the rest still go; the reaper does not retry them,
    because the environment has no stack left; an armed `--pr N` rerun for a closed PR does.
    """
    for prefix in log_group_prefixes(n):
        try:
            groups = aws("logs", "describe-log-groups", "--log-group-name-prefix", prefix).get("logGroups", [])
        except subprocess.CalledProcessError as e:
            log(f"reap: WARNING could not list the log groups under {prefix}: {mask((e.stderr or '').strip())}")
            continue
        for name in (g.get("logGroupName", "") for g in groups):
            if not name.startswith(prefix):  # the API filters by prefix; check again before deleting
                continue
            try:
                aws("logs", "delete-log-group", "--log-group-name", name)
                log(f"reap: deleted log group {name}")
            except subprocess.CalledProcessError as e:
                log(f"reap: WARNING could not delete log group {name}: {mask((e.stderr or '').strip())}")


def execute(item, aws=run_aws, log=print, sleep=time.sleep) -> bool:
    """Delete the environment's stacks in order. Stop at the first failure: HotelPmsStack cannot be deleted while
    VirtualAssistantStack still imports its exports, and trying would only hide the first error. Once both stacks
    are gone, delete the log groups the environment left behind."""
    for name in item["stacks"]:
        if not delete_stack(name, aws, log, sleep):
            return False
        log(f"reap: deleted {name}")
    if all(not describe_stack(name, aws) for name in env_stacks(item["pr"])):
        clean_log_groups(item["pr"], aws, log)
    return True


def main(argv=None, aws=run_aws, prs=open_pr_numbers, now=None, log=print, sleep=time.sleep) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--armed", action="store_true")
    ap.add_argument("--plan-only", action="store_true")
    ap.add_argument("--ttl-days", type=int, default=DEFAULT_TTL_DAYS)
    ap.add_argument("--pr", type=int, help="only reap the environment of this PR")
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""))
    args = ap.parse_args(argv)
    if not args.repo:
        print("reap: --repo or GITHUB_REPOSITORY required", file=sys.stderr)
        return 2
    armed = (args.armed or os.environ.get("REAP_ARMED") == "1") and not args.plan_only
    limit = int(os.environ.get("REAP_MAX", DEFAULT_MAX))
    per_run = int(os.environ.get("REAP_PER_RUN", DEFAULT_PER_RUN))
    if args.pr is not None:
        if args.pr < 1:
            print("reap: --pr must be a positive integer", file=sys.stderr)
            return 2
        stacks = [s for name in env_stacks(args.pr) for s in describe_stack(name, aws) if s["StackName"] == name]
        if not stacks:
            # A rerun after both stacks are gone still clears the log groups left behind (including ones written
            # after the first cleanup), but only armed and only for a closed PR.
            if not armed or args.pr in prs(args.repo):
                log(f"reap: no stack for PR {args.pr}; nothing to do")
                return 0
            log(f"reap: no stack for PR {args.pr}; deleting its leftover log groups")
            clean_log_groups(args.pr, aws, log)
            return 0
    else:
        stacks = list_stacks(aws)
    reap, refused, kept = plan(stacks, prs(args.repo), now or dt.datetime.now(dt.timezone.utc), args.repo, args.ttl_days)
    for name, why in kept:
        log(f"reap: keep {name}: {why}")
    for name, why in refused:
        log(f"reap: REFUSED {name}: {why}")
    for r in reap:
        log(f"reap: {'DELETE' if armed else 'would delete'} {r['env']} ({', '.join(r['stacks'])}): {r['reason']}")
    if len(reap) > limit:
        log(f"reap: {len(reap)} candidates exceeds REAP_MAX={limit}; a listing fault is likelier than a leak, acting on nothing")
        return 1
    now_batch, deferred = reap[:per_run], reap[per_run:]
    for r in deferred:
        log(f"reap: {r['env']} deferred to the next run (REAP_PER_RUN={per_run})")
    failed = 0
    if armed:
        failed = sum(not execute(r, aws, log, sleep) for r in now_batch)
    log(f"reap: mode={'armed' if armed else 'plan-only'} candidates={len(reap)} deferred={len(deferred)} "
        f"refused={len(refused)} failed={failed}")
    return 1 if refused or failed else 0


if __name__ == "__main__":
    sys.exit(main())
