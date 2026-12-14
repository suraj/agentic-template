"""Validated deployment inputs, shared by the web service and migrations."""
from dataclasses import dataclass, field
import os
import ssl
from typing import Literal, Mapping

from dotenv import load_dotenv
from sqlalchemy.engine import make_url


def boolean(env: Mapping[str, str], key: str, default: bool = False) -> bool:
    value = env.get(key)
    if value is None:
        return default
    if value not in {"true", "false"}:
        raise ValueError(f"{key} must be true or false")
    return value == "true"


def integer(env: Mapping[str, str], key: str, default: int, minimum: int = 1, maximum: int = 3600000) -> int:
    value = env.get(key, str(default))
    if len(value) > len(str(maximum)) or not value.isascii() or not value.isdecimal() or not minimum <= int(value) <= maximum:
        raise ValueError(f"{key} must be an integer between {minimum} and {maximum}")
    return int(value)


def app_environment(env: Mapping[str, str]) -> Literal["dev", "stg", "prd"]:
    value = env.get("APP_ENV")
    if value is None:
        if boolean(env, "APP_ENV_REQUIRED"):
            raise ValueError("APP_ENV must be explicitly set: dev, stg, or prd")
        return "prd"
    if value not in {"dev", "stg", "prd"}:
        raise ValueError("APP_ENV must be dev, stg, or prd")
    return value


@dataclass(frozen=True)
class Settings:
    name: str
    environment: Literal["dev", "stg", "prd"]
    profile: Literal["runtime", "test"]
    version: str
    database_url: str = field(repr=False)
    ssl_context: ssl.SSLContext | bool = field(repr=False)
    connect_timeout: int = 5
    pool_timeout: int = 5
    pool_size: int = 5
    max_overflow: int = 0
    statement_timeout_ms: int = 30000
    lock_timeout_ms: int = 5000
    idle_in_transaction_session_timeout_ms: int = 15000
    migration_statement_timeout_ms: int = 300000
    migration_lock_timeout_ms: int = 5000

    @property
    def is_hosted(self) -> bool:
        return self.environment in {"stg", "prd"}

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        if env is None:
            # Only explicit local dev outside containers reads .env; unset APP_ENV fails closed to prd.
            if os.environ.get("APP_ENV") == "dev" and not boolean(os.environ, "APP_ENV_REQUIRED"):
                load_dotenv()
            env = os.environ
        environment = app_environment(env)
        profile = env.get("APP_PROFILE", "runtime")
        if profile not in {"runtime", "test"} or (profile == "test" and environment != "dev"):
            raise ValueError("APP_PROFILE must be runtime, or test with APP_ENV=dev")
        hosted = environment in {"stg", "prd"}
        raw = env.get("DATABASE_URL")
        if not raw:
            raise ValueError("DATABASE_URL is required")
        try:
            url = make_url(raw)
            if url.drivername not in {"postgresql", "postgresql+asyncpg"} or not url.host or not url.database:
                raise ValueError()
            if url.port is not None and not 1 <= url.port <= 65535:
                raise ValueError()
            if set(url.query) - {"sslmode", "sslrootcert"}:
                raise ValueError()
        except Exception:
            raise ValueError("DATABASE_URL must be a valid PostgreSQL URL; only sslmode and sslrootcert query options are supported") from None
        mode = env.get("DATABASE_SSL_MODE") or url.query.get("sslmode", "verify-full")
        if mode not in {"disable", "verify-full"}:
            raise ValueError("DATABASE_SSL_MODE/sslmode must be disable or verify-full")
        if mode == "disable" and hosted:
            raise ValueError("Hosted databases (stg, prd) require verified TLS")
        ca_file = env.get("DATABASE_SSL_CA_FILE") or url.query.get("sslrootcert")
        ca_cert = env.get("DATABASE_SSL_CA_CERT")
        if mode == "disable" and (ca_file or ca_cert):
            raise ValueError("CA configuration requires verify-full TLS")
        if ca_cert:
            ca_cert = ca_cert.strip()
            if len(ca_cert) >= 2 and ca_cert[0] in {'"', "'"} and ca_cert[-1] == ca_cert[0]:
                ca_cert = ca_cert[1:-1]
            ca_cert = ca_cert.replace("\\r\\n", "\n").replace("\\n", "\n")
        try:
            ssl_context: ssl.SSLContext | bool = False if mode == "disable" else ssl.create_default_context(
                cafile=None if ca_file == "system" else ca_file, cadata=ca_cert
            )
        except Exception:
            raise ValueError("Database TLS configuration is invalid; check DATABASE_SSL_CA_FILE and DATABASE_SSL_CA_CERT") from None
        raw_version = env.get("APP_VERSION", "dev")
        if not raw_version.isascii() or any(ord(ch) < 32 or ord(ch) == 127 for ch in raw_version):
            raise ValueError("APP_VERSION must be printable ASCII without control characters")
        version = raw_version.strip() or "dev"
        normalized = url.set(drivername="postgresql+asyncpg").difference_update_query(["sslmode", "sslrootcert"])
        return cls(
            name=env.get("APP_NAME", "Starter"),
            environment=environment,
            profile=profile,
            version=version,
            database_url=normalized.render_as_string(hide_password=False),
            ssl_context=ssl_context,
            connect_timeout=integer(env, "DATABASE_CONNECT_TIMEOUT_SECONDS", 5, maximum=120),
            pool_timeout=integer(env, "DATABASE_POOL_TIMEOUT_SECONDS", 5, maximum=120),
            pool_size=integer(env, "DATABASE_POOL_SIZE", 5, maximum=100),
            max_overflow=integer(env, "DATABASE_MAX_OVERFLOW", 0, minimum=0, maximum=100),
            statement_timeout_ms=integer(env, "DATABASE_STATEMENT_TIMEOUT_MS", 30000),
            lock_timeout_ms=integer(env, "DATABASE_LOCK_TIMEOUT_MS", 5000),
            idle_in_transaction_session_timeout_ms=integer(env, "DATABASE_IDLE_IN_TRANSACTION_TIMEOUT_MS", 15000),
            migration_statement_timeout_ms=integer(env, "MIGRATION_STATEMENT_TIMEOUT_MS", 300000),
            migration_lock_timeout_ms=integer(env, "MIGRATION_LOCK_TIMEOUT_MS", 5000),
        )
