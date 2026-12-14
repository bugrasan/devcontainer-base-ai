#!/bin/bash
# Expire or prune the on-request :base-go image in GHCR (D14): when :latest
# is MAX_AGE_DAYS old or older, delete the whole package in one call;
# otherwise delete each version no current tag references, such as those a
# rebuild left behind. Needs gh and docker buildx with packages: write.
set -euo pipefail

OWNER="${OWNER:-bugrasan}"
PACKAGE="${PACKAGE:-devcontainer-base-ai/base-go}"
MAX_AGE_DAYS="${MAX_AGE_DAYS:-7}"
NOW="${NOW:-$(date -u +%s)}"
IMAGE="ghcr.io/${OWNER}/${PACKAGE}"
API="users/${OWNER}/packages/container/${PACKAGE//\//%2F}"

# All versions as one JSON array; a missing package is not an error.
# The API answers 404 for a package it can't see, too: then the registry
# must not serve :latest either. GHCR answers 403 for a missing package;
# the build pushes with this token, so "denied" means absent, too.
err="$(mktemp)"
trap 'rm -f "${err}"' EXIT
if ! versions="$(gh api --paginate "${API}/versions?per_page=100" \
    --jq '.[]' 2>"${err}" | jq -s .)"; then
    if grep -q 'HTTP 404' "${err}"; then
        if docker buildx imagetools inspect "${IMAGE}:latest" >/dev/null 2>"${err}"; then
            echo "::error::${IMAGE}:latest exists, but the API can't see the package; make it public, or grant this repository admin access to it" >&2
            exit 1
        fi
        if ! grep -qiE 'not found|MANIFEST_UNKNOWN|NAME_UNKNOWN|denied|403 Forbidden|unauthorized' "${err}"; then
            cat "${err}" >&2
            exit 1
        fi
        echo "::notice::No package ${PACKAGE}; nothing to do."
        exit 0
    fi
    cat "${err}" >&2
    exit 1
fi

# Age of :latest, or of the newest version if no version has that tag.
created="$(jq -r '
    (map(select(.metadata.container.tags | index("latest"))) | first)
    // (sort_by(.created_at) | last) | .created_at // empty' <<< "${versions}")"
if [ -z "${created}" ]; then
    echo "Package ${PACKAGE} has no versions; nothing to do."
    exit 0
fi
age=$(( NOW - $(date -u -d "${created}" +%s) ))
echo ":latest created ${created} ($(( age / 3600 )) hours ago)"

if [ "${age}" -ge $(( MAX_AGE_DAYS * 86400 )) ]; then
    echo "Older than ${MAX_AGE_DAYS} days: deleting package ${PACKAGE}."
    gh api -X DELETE "${API}" >/dev/null
    exit 0
fi

# Digests reachable from the tagged versions: indexes, per-platform
# manifests, and attestation manifests, which GHCR lists untagged.
declare -A keep=()
# A failed lookup must stop the script: a partial set would delete
# referenced versions. Plain assignments keep set -e in force.
walk() {
    local digest="$1" raw children child
    [ -n "${keep[${digest}]:-}" ] && return
    keep["${digest}"]=1
    raw="$(docker buildx imagetools inspect --raw "${IMAGE}@${digest}")"
    children="$(jq -r '.manifests[]?.digest' <<< "${raw}")"
    for child in ${children}; do
        walk "${child}"
    done
}
for digest in $(jq -r '.[] | select(.metadata.container.tags | length > 0)
    | .name' <<< "${versions}"); do
    walk "${digest}"
done

pruned=0
while IFS=$'\t' read -r id digest; do
    if [ -z "${keep[${digest}]:-}" ]; then
        echo "Deleting unreferenced version ${id} (${digest})"
        gh api -X DELETE "${API}/versions/${id}" >/dev/null
        pruned=$(( pruned + 1 ))
    fi
done < <(jq -r '.[] | [.id, .name] | @tsv' <<< "${versions}")
echo "Kept ${#keep[@]} referenced versions, deleted ${pruned}."
