# 0005: Runtime security hardening and operational limits

Status: Accepted

## Context

The initial starter enforced verified TLS, non-root runtime execution, and basic
security headers, but left database pools/timeouts unbounded, allowed `.env`
loading unconditionally, used floating GitHub Action tags and a denylist
`.dockerignore`, left OpenAPI docs enabled in hosted environments, and omitted
CSP/HSTS and container vulnerability scanning.

## Decision

1. **Standardized environments and explicit container config:** `APP_ENV` accepts
   only `dev`, `stg`, or `prd` (with optional `APP_PROFILE=test` allowed only
   when `APP_ENV=dev`). `Dockerfile` sets `APP_ENV_REQUIRED=true` so containers
   fail fast if `APP_ENV` is unset. Only local source development reads `.env`;
   hosted processes and containers require explicit environment variables.
   Hosted environments (`stg`, `prd`) enforce verified TLS (`verify-full`) and
   disable `/docs`, `/redoc`, and `/openapi.json`.
2. **Finite database limits and connection discipline:** Runtime and migration
   engines apply finite `connect_timeout`, `command_timeout`, `pool_size`,
   `max_overflow`, `pool_timeout`, `statement_timeout`, `lock_timeout`, and
   `idle_in_transaction_session_timeout` (with dedicated higher migration
   timeouts and `NullPool` for Alembic). Application code must release database
   connections/transactions before slow CPU or export work.
3. **Strict security headers and rollout awareness:** All HTTP responses,
   including 500s, carry `Content-Security-Policy` (`default-src 'self' ...
   frame-ancestors 'none'`, exempting `/docs`/`/redoc` in `dev`),
   `Referrer-Policy: no-referrer`, `X-Content-Type-Options: nosniff`, and
   `X-Frame-Options: DENY`. Hosted environments add `Strict-Transport-Security`.
   Fonts and assets must be self-hosted to preserve strict CSP. API responses
   emit `X-App-Version` so the SPA can warn open tabs after a deployment rollout.
4. **Supply-chain and image hygiene:** `Dockerfile` patches Debian packages and
   removes `pip`/`ensurepip` from the runtime stage. `.dockerignore` uses a `**`
   allowlist. All GitHub Actions are pinned to 40-character commit SHAs. CI and
   release enforce pinned Trivy (`0.77.0`) CycloneDX SBOM generation and fail on
   fixable `CRITICAL`/`HIGH` vulnerabilities or embedded secrets. Dependabot
   uses `increase-if-necessary` for Python inputs and ignores deliberate
   runtime baseline jumps (`python` minor/major, `node` major, `playwright`).
   PR titles are checked against Conventional Commits before merge.
5. **Post-deploy live verification:** The optional DigitalOcean adapter retries
   transient polling errors and verifies live HTTPS `/readyz` (database health
   and expected version), frontend entry-script availability, and final active
   deployment identity before declaring success.
