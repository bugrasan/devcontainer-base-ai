#!/bin/bash
# Fail unless ACTOR has admin permission on GITHUB_REPOSITORY. Every job of
# publish-base-go-image.yml that writes packages runs it first, so a re-run
# of one job is checked against the person who re-ran it.
set -euo pipefail
perm="$(gh api "repos/${GITHUB_REPOSITORY}/collaborators/${ACTOR}/permission" --jq .permission)"
if [ "${perm}" != admin ]; then
    echo "::error::${ACTOR} has '${perm}' permission; only repository admins may publish :base-go"
    exit 1
fi
echo "${ACTOR} is a repository admin"
