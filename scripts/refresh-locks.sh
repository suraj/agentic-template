#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

pip_tools_version="7.7.0"
pip_version="26.2.2"
mode="refresh"
upgrade=""
if [[ "${1:-}" == "--check" ]]; then
  mode="check"
elif [[ "${1:-}" == "--upgrade" ]]; then
  upgrade="--upgrade"
elif [[ "${1:-}" != "" ]]; then
  echo "Usage: $0 [--check|--upgrade]" >&2
  exit 2
fi

docker run --rm \
  -e LOCK_MODE="$mode" \
  -e PIP_VERSION="$pip_version" \
  -e PIP_TOOLS_VERSION="$pip_tools_version" \
  -e LOCK_UPGRADE="$upgrade" \
  -v "$PWD:/workspace" \
  -w /workspace \
  python:3.14.10-slim-bookworm \
  sh -eu -c '
    python -m pip install --disable-pip-version-check --no-cache-dir "pip==$PIP_VERSION" "pip-tools==$PIP_TOOLS_VERSION"
    # Work on copies so failed resolution and check mode never alter committed locks.
    temp_dir=$(mktemp -d)
    trap '\''rm -rf "$temp_dir"'\'' EXIT
    cp requirements*.in requirements*.txt "$temp_dir/"
    cd "$temp_dir"
    export CUSTOM_COMPILE_COMMAND="mise run deps:lock"
    pip-compile --generate-hashes --resolver=backtracking --no-emit-index-url --no-emit-trusted-host $LOCK_UPGRADE --output-file=requirements.txt requirements.in
    pip-compile --generate-hashes --resolver=backtracking --no-emit-index-url --no-emit-trusted-host $LOCK_UPGRADE --output-file=requirements-dev.txt requirements-dev.in
    if [ "$LOCK_MODE" = check ]; then
      diff -u /workspace/requirements.txt requirements.txt
      diff -u /workspace/requirements-dev.txt requirements-dev.txt
    else
      cp requirements.txt requirements-dev.txt /workspace/
    fi
  '
