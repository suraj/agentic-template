# Working guide

Read README.md and docs/adr/ before changing deployment or runtime policy.

- `app/main.py`: composition root assembling `app/core` and `app/adapters/`
  (`routers`) before the SPA fallback.
- `app/core/`: reusable platform primitives (`config`, `db`, `observability`).
  Must not import `app.domain`, `app.adapters`, or `app.main`.
- `app/domain/`: pure Python business logic (entities, rules, port protocols).
  Must not import `app.core`, `app.adapters`, `app.main`, or web/DB frameworks.
- `app/adapters/`: FastAPI routers and SQLAlchemy models/repositories bridging
  `app.domain` and `app.core` (`routers` and `import_models()`).
- `frontend/src/`: strict `core/` (framework-free API transport), `domain/`
  (pure TypeScript types/rules with no React/DOM/`fetch`/`core`/`ui` imports),
  and `ui/` (React components/views). See [ADR 0006](docs/adr/0006-core-domain-architecture.md).
- `migrations/`: Alembic; `0001` is an intentionally empty baseline.
- `tests/`, `e2e/`: unit, disposable PostgreSQL, frontend and production-image checks.
- `scripts/`, `compose*.yaml`, `Dockerfile*`, `mise.toml`: container workflow.
- `.github/workflows/`: always-enabled verification and separately gated delivery.

Use Docker for Python/Node/PostgreSQL. Run `mise run build` for full verification;
use `bash scripts/local.sh build` when mise is unavailable. The wrapper takes an
exclusive checkout lock. Never bypass it to clean up another active command.
Never delete the local database volume as a test cleanup step.

Keep verified TLS mandatory in hosted environments (`stg`, `prd`). Standardize
`APP_ENV` on `dev`, `stg`, or `prd` (containers require `APP_ENV` explicitly via
`APP_ENV_REQUIRED=true`; test containers also set `APP_PROFILE=test`). Do not
add real credentials, payload logging, raw URLs or exception messages to
operational summaries. Preserve generic 500s, strict security headers (including
CSP, HSTS in hosted environments, `no-referrer`, and `X-App-Version` on `/api/*`),
disabled OpenAPI/docs routes in hosted environments, API/asset 404s and separate
liveness/readiness behavior. Self-host fonts and static assets so strict
`'self'` CSP stays intact. Dispose database engines on shutdown; keep finite DB
pool/timeout limits enabled, keep transactions owned by handlers, and release
database connections/transactions before slow CPU or export work (such as
password hashing or file/spreadsheet generation). See
[ADR 0005](docs/adr/0005-runtime-security-and-operational-limits.md).

Read-only endpoints must never explicitly acquire locks or initiate data writes,
including through dependencies and shared helpers. This covers retrieval,
reporting, exports and previews regardless of HTTP method. Prohibit advisory,
explicit table and row locks (`SELECT FOR UPDATE` / `SELECT FOR SHARE`, variants
and ORM equivalents). Keep lazy initialization and persisted fallback selections
in write paths; reads handle missing state without creating it. PostgreSQL's
implicit internal locks for ordinary reads are outside this rule. Preserve write
serialization across validation and commit. See
[ADR 0004](docs/adr/0004-read-only-endpoint-lock-policy.md).

Add meaningful checks for changed behavior. Schema changes need migrations and
data-preserving upgrade coverage. Do not add business tables just to exercise the
starter. Test-only fixtures belong solely in the disposable database.

Direct Python inputs are `requirements*.in`; regenerate hashed locks using
`mise run deps:lock`. Keep production/dev resolution consistent. Audit both npm
locks, keep `.dockerignore` as an explicit allowlist, keep GitHub Actions pinned
to full commit SHAs, and run Trivy container scanning (`mise run security:scan`).
Align pinned CPython/Node helper images, Trivy, and Playwright package/image;
update runtime policy tests with deliberate changes.

Verification must work without publishing credentials. Release planning, publishing
and deployment are separate opt-ins. Never grant PR code publication permissions,
borrow tests from another commit, rebuild a tested artifact for publishing, or
overwrite an existing version/digest mapping during recovery.

Update README for workflow changes and add/supersede ADRs for architectural decisions.
