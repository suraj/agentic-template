#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
# Audit tool is version pinned; its own transitive installation is not hash locked.
docker run --rm -v "$PWD:/workspace:ro" -w /workspace python:3.14.10-slim-bookworm \
  sh -eu -c 'pip install --disable-pip-version-check --no-cache-dir pip-audit==2.9.0; pip-audit --require-hashes --disable-pip -r requirements-dev.txt'
for directory in frontend e2e; do
  docker run --rm -v "$PWD/$directory:/workspace:ro" -w /workspace node:24.23.0-bookworm-slim \
    npm audit --package-lock-only --audit-level=high
done
