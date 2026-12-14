#!/usr/bin/env bash
set -euo pipefail
: "${GH_TOKEN:?}" "${VERSION:?}" "${TESTED_SHA:?}" "${GITHUB_REPOSITORY:?}"
[[ "$GITHUB_REF" == refs/heads/main ]]
[[ "$(git rev-parse HEAD)" == "$TESTED_SHA" ]]
# All versions are new publications. Recovery redeploys an existing digest;
# this script never rewrites a tag or replaces an existing image.
if git rev-parse -q --verify "refs/tags/$VERSION" >/dev/null; then
  echo 'Release tag already exists; use the existing digest or choose a new version.' >&2; exit 1
fi
export IMAGE_REPOSITORY="${GITHUB_REPOSITORY,,}"
image="ghcr.io/$IMAGE_REPOSITORY"
printf '%s' "$GH_TOKEN" | docker login ghcr.io --username "$GITHUB_ACTOR" --password-stdin
# Inspect with a repository-scoped token; only authenticated HTTP 404 means absent.
script_directory="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if ! docker run --rm -v "$script_directory:/scripts:ro" \
  -e IMAGE_REPOSITORY -e VERSION -e GITHUB_ACTOR -e GH_TOKEN \
  python:3.14.10-slim-bookworm python /scripts/registry_check.py; then
  echo 'Registry preflight failed; refusing publication.' >&2; exit 1
fi
docker load -i /tmp/tested-image.tar
revision="$(docker image inspect release-candidate:tested --format '{{index .Config.Labels "org.opencontainers.image.revision"}}')"
[[ "$revision" == "$TESTED_SHA" ]]
version_label="$(docker image inspect release-candidate:tested --format '{{index .Config.Labels "org.opencontainers.image.version"}}')"
[[ "$version_label" == "$VERSION" ]]
docker tag release-candidate:tested "$image:$VERSION"
docker push "$image:$VERSION"
ref="$(docker image inspect "$image:$VERSION" --format '{{index .RepoDigests 0}}')"
[[ "$ref" == "$image@sha256:"* ]]
git config user.name 'github-actions[bot]'
git config user.email '41898282+github-actions[bot]@users.noreply.github.com'
git tag -a "$VERSION" "$TESTED_SHA" -m "Release $VERSION: $ref"
git push origin "refs/tags/$VERSION"
printf 'Commit: %s\nImage: %s\n' "$TESTED_SHA" "$ref" > /tmp/release-notes.txt
gh release create "$VERSION" --draft --verify-tag --title "$VERSION" --notes-file /tmp/release-notes.txt
printf 'Published %s from %s\n' "$ref" "$TESTED_SHA" >> "$GITHUB_STEP_SUMMARY"
