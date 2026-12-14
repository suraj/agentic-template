# 0003: Verification and opt-in delivery

Status: Accepted

PR checks provide fast feedback; every main push runs the full gate. Verification
uses read-only repository permissions and needs no production secrets.
Ship a small manual release recipe, independently gated version planning and
GHCR publication, and a separate disabled experimental DigitalOcean adapter.
Use Conventional Commit version selection with an explicit no-tag bootstrap.

Release tests and deployment helpers come from the selected commit. Transfer
and publish the tested image without rebuilding. Record its revision and digest
in release metadata; refuse existing identities and uncertain registry state.
Recovery redeploys an existing digest or publishes a new version. Provider
deployment updates web and predeploy migration to the same digest, preserving
unrelated settings, retrying transient API errors, and verifying live HTTPS
readiness, expected version, frontend entry-script delivery, and final active
deployment identity. Container scanning and CycloneDX SBOM reporting via pinned
Trivy are enforced in CI and release
([ADR 0005](0005-runtime-security-and-operational-limits.md)). Signing,
provisioning and automated rollback remain outside scope; documentation must
state actual coverage.
