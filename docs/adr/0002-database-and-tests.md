# 0002: Database lifecycle and isolated tests

Status: Accepted

Use async SQLAlchemy with explicit transaction ownership and shutdown disposal.
Production PostgreSQL connections verify certificates and hostnames. Run Alembic
as a separate pre-web job, starting from an empty domain-free baseline.
Predeploy migrations must remain compatible with the previous application;
rolling back an image does not reverse schema changes.

[ADR 0004](0004-read-only-endpoint-lock-policy.md) extends the database access
policy: read-only endpoints and their full dependency/helper chains must not
explicitly acquire locks or initiate data writes. It preserves write-side
transaction boundaries and serialization and excludes PostgreSQL's implicit
internal locks for ordinary reads.

Local PostgreSQL has a persistent named volume. Test PostgreSQL has a separate
Compose project, no host port and disposable storage. Serial database suites
assert the disposable identity before mutation. One checkout lock protects
container/image operations and cleanup; simultaneous wrappers fail before any
mutation. Separate checkouts use distinct project and image identities.
