#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
mapfile -t tags < <(git tag --list 'v*' --sort=-version:refname)
candidate="${1:-}"
if [[ -z "$candidate" ]]; then
  previous=''
  while IFS= read -r tag; do
    if [[ "$tag" =~ ^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ ]]; then previous="$tag"; break; fi
  done < <(git tag --merged HEAD --list 'v*' --sort=-version:refname)
  range=HEAD
  if [[ -n "$previous" ]]; then range="$previous..HEAD"; fi
  candidate="$(git log --format='%B%x00' "$range" | docker run --rm -i -v "$PWD/scripts:/policy:ro" \
    python:3.14.10-slim-bookworm python /policy/release_policy.py next "$previous")"
fi
if [[ -n "$candidate" ]]; then
  docker run --rm -v "$PWD/scripts:/policy:ro" python:3.14.10-slim-bookworm \
    python /policy/release_policy.py tag "$candidate" "${tags[@]}"
fi
printf '%s\n' "$candidate"
