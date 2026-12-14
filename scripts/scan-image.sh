#!/usr/bin/env bash
set -euo pipefail

image="${1:?Usage: scan-image.sh IMAGE}"
trivy_image="ghcr.io/aquasecurity/trivy:0.77.0"
project_id="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P | cksum | cut -d ' ' -f 1)"
cache_volume="${TRIVY_CACHE_VOLUME:-starter-trivy-cache-${project_id}}"

sbom_file="$(mktemp)"
trap 'rm -f "$sbom_file"' EXIT

docker run --rm \
  -v /var/run/docker.sock:/var/run/docker.sock:ro \
  -v "$cache_volume:/root/.cache" \
  "$trivy_image" image \
  --format cyclonedx \
  --scanners vuln \
  --no-progress \
  --quiet \
  "$image" > "$sbom_file"

components="$(grep -c '"purl":' "$sbom_file" || true)"

docker run --rm \
  -v /var/run/docker.sock:/var/run/docker.sock:ro \
  -v "$cache_volume:/root/.cache" \
  "$trivy_image" image \
  --scanners vuln,secret \
  --severity CRITICAL,HIGH \
  --ignore-unfixed \
  --exit-code 1 \
  --no-progress \
  "$image"

summary="Trivy scan passed for $image (CycloneDX SBOM: ${components} components; 0 fixable CRITICAL/HIGH vulnerabilities or secrets)."
echo "$summary" >&2
if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
  printf '%s\n' "$summary" >> "$GITHUB_STEP_SUMMARY"
fi
