#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
project_id="$(pwd -P | cksum | cut -d ' ' -f 1)"
mkdir -p .local
# Protect shared image tags and all Compose mutations in this checkout.
exec 9>.local/stack.lock
if ! flock -n 9; then
  echo 'Another stack command is running in this checkout; wait for it to finish.' >&2
  exit 1
fi
export LOCAL_IMAGE="${LOCAL_IMAGE:-starter-${project_id}:local}"
local_compose=(docker compose --project-name "starter-local-${project_id}" -f compose.yaml)
test_compose=(docker compose --project-name "starter-test-${project_id}" -f compose.test.yaml)
cleanup() { "${test_compose[@]}" down --volumes --remove-orphans; }
build_image() { "${local_compose[@]}" build migrate; }
unit() { "${test_compose[@]}" run --rm --no-deps unit; }
frontend() { "${test_compose[@]}" run --rm --no-deps frontend; }
database() {
  "${test_compose[@]}" up -d --wait db
  "${test_compose[@]}" run --rm --no-deps database
}
e2e() {
  "${test_compose[@]}" up -d --wait web
  "${test_compose[@]}" run --rm --no-deps browser
}
case "${1:-}" in
  up)
    "${local_compose[@]}" up --build -d --wait app
    address="$("${local_compose[@]}" port app 8000)"
    echo "Local app: http://$address"
    ;;
  down) "${local_compose[@]}" down --remove-orphans ;;
  security:scan)
    build_image
    bash scripts/scan-image.sh "$LOCAL_IMAGE"
    ;;
  db:revision)
    shift
    build_image
    "${local_compose[@]}" up -d --wait db
    "${local_compose[@]}" run --rm --user "$(id -u):$(id -g)" -v "$PWD/migrations:/app/migrations" migrate alembic revision --autogenerate "$@"
    ;;
  test:unit|test:frontend|test:database|test:e2e|test:fast|test|build)
    trap cleanup EXIT
    case "$1" in
      test:unit) "${test_compose[@]}" build unit; unit ;;
      test:frontend) "${test_compose[@]}" build frontend; frontend ;;
      test:database) "${test_compose[@]}" build database; database ;;
      test:e2e) build_image; "${test_compose[@]}" build browser; e2e ;;
      test:fast) "${test_compose[@]}" build unit frontend; unit; frontend ;;
      test|build)
        "${test_compose[@]}" build unit database frontend browser
        unit; frontend; database; build_image; e2e
        docker run --rm --entrypoint python "$LOCAL_IMAGE" -c 'import os; assert os.getuid() != 0'
        ;;
    esac
    ;;
  *) echo 'Usage: local.sh up|down|db:revision|security:scan|test:unit|test:frontend|test:database|test:e2e|test:fast|test|build' >&2; exit 2 ;;
esac
