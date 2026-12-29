#!/usr/bin/env bash
# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0
#
# The one place that derives a branch-environment name. An environment is two stacks: HotelPmsStack exports values
# that VirtualAssistantStack imports, so deploy PMS first and delete VA first. Everything else reads names back
# from stack outputs instead of deriving them again, because two derivations that drift apart leave an environment
# nobody can find or destroy. reap.py holds the same suffixes in STACKS (delete order); a test keeps them equal.
#
# usage: env-name.sh pr <number>          -> pr-<number>     (the BRANCH value)
#        env-name.sh stack pms pr <number> -> pr-<number>-HotelPmsStack
#        env-name.sh stack va pr <number>  -> pr-<number>-VirtualAssistantStack
#        env-name.sh stacks pr <number>    -> pr-<number>-HotelPmsStack pr-<number>-VirtualAssistantStack (deploy order)
set -euo pipefail

PMS_SUFFIX="HotelPmsStack"
VA_SUFFIX="VirtualAssistantStack"

# Assign pr_name's output before echoing it: `echo "$(pr_name x)-..."` would print a bare suffix and exit 0.
die() { echo "env-name: $*" >&2; exit 2; }

pr_name() {
  [[ "${1:-}" =~ ^[1-9][0-9]{0,6}$ ]] || die "PR number must be a positive integer of at most 7 digits, got '${1:-}'"
  echo "pr-$1"
}

case "${1:-}" in
  pr) pr_name "${2:-}" ;;
  stack)
    [ "${3:-}" = pr ] || die "usage: env-name.sh stack pms|va pr <number>"
    case "${2:-}" in
      pms) env="$(pr_name "${4:-}")"; echo "${env}-${PMS_SUFFIX}" ;;
      va) env="$(pr_name "${4:-}")"; echo "${env}-${VA_SUFFIX}" ;;
      *) die "usage: env-name.sh stack pms|va pr <number>" ;;
    esac ;;
  stacks)
    [ "${2:-}" = pr ] || die "usage: env-name.sh stacks pr <number>"
    env="$(pr_name "${3:-}")"
    echo "${env}-${PMS_SUFFIX} ${env}-${VA_SUFFIX}" ;;
  *) die "usage: env-name.sh pr <number> | stack pms|va pr <number> | stacks pr <number>" ;;
esac
