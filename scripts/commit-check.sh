#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

if [[ "${1:-}" == "--stdin" ]]; then
  docker run --rm -i -v "$PWD/scripts:/policy:ro" python:3.14.10-slim-bookworm \
    python /policy/release_policy.py commit
else
  git log -1 --pretty=%B | docker run --rm -i -v "$PWD/scripts:/policy:ro" python:3.14.10-slim-bookworm \
    python /policy/release_policy.py commit
fi
