# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
"""Refuse a NEW branch environment when MAX_ENVS (20) already exist. An update of an existing pr-<n> is allowed.

An environment is two stacks (pr-<n>-HotelPmsStack and pr-<n>-VirtualAssistantStack), so this counts environments:
distinct (cicd:repo, cicd:pr) pairs over every stack in the account tagged cicd:env=pr-*, whatever its name or
repository, because the cap protects account-wide quotas (every state CloudFormation lists, so a stack being
deleted still counts). A stack without cicd:pr counts by its cicd:env value.

usage: capacity.py --pr N [--max 20] [--repo OWNER/NAME]     (AWS credentials from the environment; writes GITHUB_OUTPUT when set)
exit:  0 allowed; 1 refused (at capacity)
"""

import argparse
import os
import sys

import reap

MAX_ENVS = 20


def env_key(tags: dict) -> tuple[str, str]:
    return tags.get(reap.TAG_REPO, ""), tags.get(reap.TAG_PR) or tags[reap.TAG_ENV].removeprefix("pr-")


def check(stacks, pr: int, max_envs: int = MAX_ENVS, repo: str = "") -> dict:
    envs = {env_key(t) for t in map(reap._tags, stacks) if t.get(reap.TAG_ENV, "").startswith("pr-")}
    exists = (repo, str(pr)) in envs
    allowed = exists or len(envs) < max_envs
    return {"count": str(len(envs)), "exists": str(exists).lower(), "allowed": str(allowed).lower(), "max": str(max_envs)}


def main(argv=None, aws=reap.run_aws) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pr", type=int, required=True)
    ap.add_argument("--max", type=int, default=MAX_ENVS)
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""))
    args = ap.parse_args(argv)
    if args.pr < 1:
        print("capacity: --pr must be a positive integer", file=sys.stderr)
        return 2
    if not args.repo:
        print("capacity: --repo or GITHUB_REPOSITORY required", file=sys.stderr)
        return 2
    out = check(reap.list_stacks(aws), args.pr, args.max, args.repo)
    lines = [f"{k}={v}" for k, v in out.items()]
    print("\n".join(lines))
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write("\n".join(lines) + "\n")
    if out["allowed"] != "true":
        print(f"capacity: {out['count']} branch environments exist (max {args.max}); close a PR or wait for the reaper", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
