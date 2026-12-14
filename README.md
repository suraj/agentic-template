# Application starter

A copyable FastAPI + React/TypeScript + PostgreSQL repository. The frontend,
backend and migrations travel in one non-root Docker image. There is no
authentication, sample business schema, demo account or seed step.

## Start locally

Install Docker Engine with Compose v2, Bash and `flock` (util-linux on Linux).
`mise` is a task runner convenience; host Python, Node and PostgreSQL are not needed.
On macOS/Windows, run the shell commands in a Linux environment such as WSL2.

```sh
cp .env.example .env
mise trust
mise run up
# Open http://127.0.0.1:3000
mise run down
```

Without mise, use `bash scripts/local.sh up` and `bash scripts/local.sh down`.
Startup builds the image, waits for PostgreSQL, applies migrations, then starts
the app. `down` retains local database data. Tests use a separate Compose
project and disposable database. Never use `down --volumes` on the local stack
unless you intend to erase its data. PostgreSQL 18 mounts `/var/lib/postgresql`;
major database upgrades require dump/restore rather than changing the image tag.

## Use for a new project

Create a repository from this template or copy the files, excluding `.git`,
`.local`, `.env`, caches and build outputs. Set its remote to your own repository.
Set `APP_NAME` and optionally `APP_PORT` in `.env`. The default internal module
is `app`, and the internal HTTP port is 8000. Keeping these stable avoids
unnecessary renaming. The app name comes from `/api/info`; customize the static
HTML title, favicon and React page as part of your product.

Add product business rules and port protocols under `app/domain/` (pure Python,
no framework or database imports). Add FastAPI routers and SQLAlchemy models/repositories
under `app/adapters/`, register routers in `app/adapters/__init__.py` (`routers`)
so `app/main.py` mounts them before the SPA fallback, and import model modules
inside `app/adapters/__init__.py` (`import_models()`) so Alembic discovers their
metadata automatically. Models inherit from `app.core.db.Base`; handlers depend
on `app.core.db.get_session` and own their transaction with
`async with session.begin()`. On the frontend, keep transport primitives in
`frontend/src/core/`, pure TypeScript domain types/rules in `frontend/src/domain/`,
and React views in `frontend/src/ui/`. These boundaries are enforced by
`tests/test_architecture.py` (see [ADR 0006](docs/adr/0006-core-domain-architecture.md)).
There are no implicit commits. Add a migration for each schema change; do not
replace the empty `0001` baseline once used.

To generate a migration against the running local database:

```sh
# Builds current models and writes a revision back using your host UID.
mise run db:revision -- -m "describe schema change"
```

Run `mise run up` first if the local database is not yet at `head`; `db:revision`
rebuilds the image with your current models before autogenerating a revision.
Migration jobs run before web startup, never as a side effect of importing the app. Keep deployed migrations compatible with the
old application during rollout; reverting an image does not reverse a schema
change. Backups and restore drills remain an operator responsibility.

### Read-only endpoint policy

Endpoints intended to retrieve, report, export or preview data must not explicitly
acquire locks or initiate data writes, regardless of HTTP method. Review their
entire dependency and helper chain, including authentication and data access.
Advisory locks, explicit table locks and row locks (`SELECT FOR UPDATE`,
`SELECT FOR SHARE`, their variants and ORM equivalents) belong in write paths.

Separate retrieval from mutation in shared helpers. Reads must handle missing
state without creating records, lazily initializing data or persisting fallback
selections. Put initialization in an explicit write path or migration. Preserve
the locks needed across write validation and commit when separating those paths.

PostgreSQL's implicit internal locks for ordinary reads are outside this policy;
reads can still wait on conflicting schema changes. The policy does not change
transaction isolation. The starter's current reads do not acquire explicit locks
or initialize data. Future database-backed read features need focused checks for
read-path purity, missing state and concurrent writes. See
[ADR 0004](docs/adr/0004-read-only-endpoint-lock-policy.md) for the decision.

## Verification

```sh
mise run test:fast       # Python unit checks, Vitest, TypeScript and frontend build
mise run test:database   # real PostgreSQL, fresh/repeated migrations, transactions
mise run test:e2e        # browser smoke checks against the production image
mise run build           # all checks, production build, browser checks, non-root check
mise run deps:check      # regenerate in scratch space and compare hashed locks
mise run deps:audit      # Python + frontend npm + browser-tooling npm advisories
mise run security:scan   # build image and run Trivy CycloneDX SBOM + vuln/secret scan
mise run commit:check    # validate latest commit message against Conventional Commits
```

`test` aliases the full build gate. Stack commands take a nonblocking checkout
lock before any build, cleanup or Compose operation. A concurrent command fails
with a clear message; separate checkouts have distinct projects and image tags.
Use these wrappers rather than direct Compose commands for normal testing.
Database tests additionally require the exact disposable database identity and
test marker before running migration downgrades. These guards are accidental
misuse protection; the test Compose network provides isolation.

GitHub PR/merge-queue CI validates PR titles as Conventional Commits, runs fast
checks plus lock freshness, dependency audits and Trivy image scanning. Every
push to `main` runs full verification plus Trivy scanning, including
documentation-only changes. All GitHub Actions are pinned to full commit SHAs.
Configure branch protection to require `Verify`; squash merges with Conventional
Commit messages make automatic version selection predictable.

## Dependency maintenance

Edit `requirements.in` / `requirements-dev.in`, then run `mise run deps:lock`.
Both generated locks have hashes and share production version constraints.
Use `mise run deps:lock -- --upgrade` for an intentional refresh. JavaScript
locks use `npm ci`; update them with the pinned Node container:

```sh
docker run --rm -v "$PWD/frontend:/workspace" -w /workspace \
  node:24.23.0-bookworm-slim npm install --package-lock-only --ignore-scripts
```

Repeat for `e2e` when its inputs change. Dependabot covers both npm directories,
Python direct inputs (`increase-if-necessary`), Docker (ignoring Python
major/minor, Node major, and Playwright updates so runtime baselines change
deliberately) and GitHub Actions. Hash verification and audit coverage are
distinct: the version-pinned `pip-audit` tool installs its own transitive
dependencies without a hash lock. Container images patch Debian packages and
strip `pip`/`ensurepip` at build time; `scripts/scan-image.sh` uses pinned
Trivy (`0.77.0`) to emit a CycloneDX SBOM summary and fail on fixable
`CRITICAL`/`HIGH` vulnerabilities or embedded secrets. Signing remains outside
the starter scope.

Pinned runtimes exercised by the build are CPython 3.14.10 / Node 24.23.0 on
Debian Bookworm, PostgreSQL 18, Trivy 0.77.0, and Playwright 1.65.2. Keep Python/Node helper images aligned, Playwright's
package/image matched, `.dockerignore` as an allowlist, and update
`tests/test_runtime_policy.py` when deliberately changing runtime policy.

## Configuration and operational behavior

| Input | Meaning |
| --- | --- |
| `APP_NAME` | Display/API identity; defaults to Starter |
| `APP_ENV` | `dev`, `stg`, or `prd` (required in containers via `APP_ENV_REQUIRED=true`; defaults fail-closed to `prd`) |
| `APP_PROFILE` | `runtime` (default), or `test` (only valid with `APP_ENV=dev`) |
| `APP_VERSION` | Image build argument and runtime version; defaults to dev |
| `APP_REVISION` | Image build argument recording the tested Git commit |
| `APP_PORT` | Local loopback port, defaults to 3000 |
| `DATABASE_URL` | Required PostgreSQL URL (only `sslmode`/`sslrootcert` query params accepted); Compose injects a local/test URL |
| `DATABASE_SSL_MODE` | `verify-full` (default), or `disable` for `dev` only |
| `DATABASE_SSL_CA_FILE` | Optional CA file, or `system` |
| `DATABASE_SSL_CA_CERT` | Optional PEM text; surrounding quotes and escaped `\r\n`/`\n` handled |
| `DATABASE_CONNECT_TIMEOUT_SECONDS` | Connection timeout in seconds (default `5`, max `120`) |
| `DATABASE_POOL_TIMEOUT_SECONDS` | Pool checkout timeout in seconds (default `5`, max `120`) |
| `DATABASE_POOL_SIZE` | Runtime SQLAlchemy pool size (default `5`, max `100`) |
| `DATABASE_MAX_OVERFLOW` | Runtime SQLAlchemy overflow connections (default `0`, max `100`) |
| `DATABASE_STATEMENT_TIMEOUT_MS` | Runtime PostgreSQL `statement_timeout` (default `30000`) |
| `DATABASE_LOCK_TIMEOUT_MS` | Runtime PostgreSQL `lock_timeout` (default `5000`) |
| `DATABASE_IDLE_IN_TRANSACTION_TIMEOUT_MS` | PostgreSQL `idle_in_transaction_session_timeout` (default `15000`) |
| `MIGRATION_STATEMENT_TIMEOUT_MS` | Alembic migration `statement_timeout` (default `300000`) |
| `MIGRATION_LOCK_TIMEOUT_MS` | Alembic migration `lock_timeout` (default `5000`) |
| `LOCAL_IMAGE` | Optional override of the checkout-specific image tag |

Database configuration is read once per application/migration instance. Only
local source development reads `.env`; hosted processes and containers
(`APP_ENV_REQUIRED=true`) use explicit environment variables. Hosted databases
(`stg`, `prd`) require certificate and hostname verification. Provider URLs
containing `sslmode=require` must be changed to `verify-full` or explicitly
overridden with `DATABASE_SSL_MODE=verify-full`; weaker/unknown modes are
rejected. Release database connections/transactions before slow CPU or export
work (such as password hashing or spreadsheet generation) so bounded pools and
`idle_in_transaction_session_timeout` are not exhausted. Keep real connection
strings and CA material outside Git and Docker build contexts.

`/healthz` is independent of the database. `/readyz` checks PostgreSQL with a
two-second deadline and returns a generic 503 on failure. Both include version;
neither response is cached. `/api/info` supplies the minimal frontend identity.
`/docs`, `/redoc`, and `/openapi.json` are enabled in `dev` and disabled in
hosted environments (`stg`, `prd`). Missing API routes and assets return 404
rather than the SPA page.

Responses, including generated 500s, carry request IDs, `nosniff`, frame denial,
`Referrer-Policy: no-referrer`, and a strict `Content-Security-Policy`
(`default-src 'self' ... frame-ancestors 'none'`, exempting `/docs` and `/redoc`
only in `dev`). Self-host fonts and assets to keep strict CSP intact. Hosted
environments also emit `Strict-Transport-Security`. API responses are `no-store`
and include `X-App-Version`, which the frontend monitors to surface a reload
notice if a newer deployment rolls out while a tab is open. Request summaries
log only fixed metadata and route templates; bodies, raw paths, queries, cookies,
credentials and exception messages are excluded. Successful probes/static loads
are suppressed. Uvicorn access logs are disabled. Configure any external proxy
logs separately. This is operational logging, not a business audit trail. See
[ADR 0005](docs/adr/0005-runtime-security-and-operational-limits.md).

## Optional releases

Releases never run automatically on a PR. The manual **Optional release** workflow
runs from `main` and verifies the selected commit without publication credentials.
With all repository variables absent it only verifies. Enable capabilities separately:

| Repository variable | Enables |
| --- | --- |
| `RELEASES_ENABLED=true` | Version planning using Conventional Commits |
| `PUBLISH_ENABLED=true` | GHCR publication, only when releases are enabled |
| `DO_DEPLOY_ENABLED=true` | Separate manual DigitalOcean deployment workflow |

For a release, pass an explicit new `vX.Y.Z` or leave blank to calculate the bump:
`fix`/`perf` patch, `feat` minor, `!`/breaking footer major; other types produce no
release. The first release-worthy history yields `v0.1.0`. Nonconforming history
fails version selection; an explicit version supports importing repositories with
older history. Verification still runs when there is no version bump or the plan
fails. The publish job gets write permissions only after both switches and a
successful full verification gate.

The tested Docker image is transferred between jobs and pushed without rebuilding
to `ghcr.io/<lowercase-owner>/<lowercase-repository>:vX.Y.Z`. Its revision label
must match the tested SHA. An annotated tag records the immutable image digest;
a draft GitHub release records digest and commit. No `latest` alias is maintained.

Existing tags/images and ambiguous registry failures cause publication to stop.
A retry cannot silently overwrite an existing identity. If publication succeeded
but tag/release creation failed, inspect the recorded registry digest and workflow
logs; recover metadata deliberately or publish a new version. Do not delete and
recreate tags as a recovery shortcut. Normal redeployment uses the digest recorded
in an existing annotated release tag. Registry administrators must also prevent
out-of-band tag changes; this workflow cannot enforce registry-wide immutability.

## Optional DigitalOcean adapter (experimental)

This adapter updates an **existing** App Platform app; it does not provision
infrastructure. It is disabled by default and fixture-tested, not live-deployment
validated. Review `scripts/deploy_do.py` against your app/API before enablement.
Its strict response checks fail closed if DigitalOcean normalizes the submitted
spec or does not return an identifiable new deployment; inspect the app before
retrying because the update may already have been accepted.

Set repository variables `DO_APP_ID`, `DO_APP_NAME`, `DO_WEB_NAME`, and
`DO_MIGRATION_NAME` (plus optional `DO_PUBLIC_BASE_URL` if overriding the app's
reported `live_url`), plus the secret `DIGITALOCEAN_ACCESS_TOKEN`. The app must
already have unique named components using the same GHCR digest from this repo.
Use a `PRE_DEPLOY` job running exactly `alembic upgrade head`, web port 8000,
and `/readyz` for readiness. Grant DigitalOcean read access to the registry and
the runtime inputs in `deploy/app-platform.env.example` to both components.
Disable independent GitHub source deployment. Never seed production.

Dispatch **Optional DigitalOcean deployment** from `main` with an existing release
tag. It validates the annotated tag and ancestry, checks out that release commit's
deployment helper, pulls its recorded digest and verifies the revision label.
The adapter preserves unrelated settings and any VPC attachment, sets the same
digest on web and migration, retries transient status polling errors, and follows
only the newly identified deployment. Once `ACTIVE`, it verifies live HTTPS
`/readyz` (healthy database and expected release version), frontend entry-script
delivery, and confirms the active deployment was not replaced concurrently. A
failed migration prevents a successful rollout. There is no automatic schema
rollback. Provisioning, backup/restore, signing and automated rollback are deferred.
