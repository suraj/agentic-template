# 0004: Keep explicit locks out of read-only endpoint paths

Status: Accepted
Extends: [0002](0002-database-and-tests.md)

## Context

Shared helpers can hide lock acquisition and data initialization behind an
ordinary read. That couples retrieval to write transactions and makes behavior
depend on whether missing data has already been initialized. Projects built from
this starter need an explicit boundary between retrieval and mutation.

## Decision

Read-only endpoints must never explicitly acquire locks or initiate data writes.
This covers endpoints intended only to retrieve, report, export or preview data,
regardless of HTTP method. The rule applies transitively to every endpoint
dependency and shared helper, including authentication and data-access helpers.
Moving a lock or write into a helper does not make it permissible.

Prohibited locks include advisory locks, explicit table locks and row locks such
as `SELECT FOR UPDATE` and `SELECT FOR SHARE`, their variants and ORM equivalents.
Shared helpers used by reads and writes must separate retrieval from mutation.
Read paths query existing state and handle missing state without creating records,
performing lazy initialization or persisting fallback selections. Initialization
belongs in an appropriate write path or migration.

PostgreSQL's implicit internal locks for ordinary reads are outside this rule.
Ordinary reads can still wait on database activity, such as conflicting schema
changes. This policy does not change transaction isolation or weaken write-side
transaction boundaries, audit atomicity or serialization across validation and
commit.

## Consequences

Review the full call chain when adding or changing a read-only endpoint. Keep
write-side locks intact when separating shared read/write helpers. Add focused
checks for read-path purity, missing-state behavior and concurrent writes when
introducing database-backed reads or changing their shared dependencies.

The current starter's API identity, health and frontend handlers do not initialize
data or explicitly acquire locks. Readiness uses an ordinary `SELECT 1`. The
generic session dependency opens and closes a session without committing or
initializing records. No runtime or schema change is needed to adopt this policy;
future features must preserve it. This documentation is not a database-level
enforcement mechanism.

## Evidence

- [`app/main.py`](../../app/main.py): current reads and readiness query.
- [`app/core/db.py`](../../app/core/db.py): database factory and session dependency.
- [`AGENTS.md`](../../AGENTS.md): invariant for future changes.
- [`README.md`](../../README.md#read-only-endpoint-policy): contributor guidance.
