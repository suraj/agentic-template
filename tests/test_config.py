import ssl
from unittest.mock import patch
import pytest
from app.core.config import Settings
from app.core.db import database_connect_args


def test_url_normalization_and_tls(monkeypatch):
    monkeypatch.setenv("APP_ENV", "prd")
    monkeypatch.delenv("APP_PROFILE", raising=False)
    monkeypatch.setenv("DATABASE_SSL_MODE", "verify-full")
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:p%40ss@db.example/app?sslmode=verify-full&sslrootcert=system")
    settings = Settings.from_env()
    assert settings.environment == "prd"
    assert settings.is_hosted
    assert settings.database_url == "postgresql+asyncpg://user:p%40ss@db.example/app"
    assert settings.ssl_context.verify_mode == ssl.CERT_REQUIRED
    assert settings.ssl_context.check_hostname


@pytest.mark.parametrize("environment,mode", [("prd", "disable"), ("stg", "disable"), ("dev", "require"), ("dev", "invalid")])
def test_unsafe_tls_modes_rejected(monkeypatch, environment, mode):
    monkeypatch.setenv("APP_ENV", environment)
    monkeypatch.delenv("APP_PROFILE", raising=False)
    monkeypatch.setenv("DATABASE_SSL_MODE", mode)
    with pytest.raises(ValueError):
        Settings.from_env()


def test_environment_and_profile_validation(monkeypatch):
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("APP_PROFILE", raising=False)
    monkeypatch.setenv("APP_ENV_REQUIRED", "true")
    with pytest.raises(ValueError, match="APP_ENV must be explicitly set"):
        Settings.from_env()

    monkeypatch.delenv("APP_ENV_REQUIRED", raising=False)
    monkeypatch.setenv("DATABASE_SSL_MODE", "disable")
    # Unset APP_ENV defaults to fail-closed prd and rejects plaintext DB connections.
    with pytest.raises(ValueError, match="verified TLS"):
        Settings.from_env()

    monkeypatch.setenv("APP_ENV", "stg")
    monkeypatch.setenv("APP_PROFILE", "test")
    monkeypatch.setenv("DATABASE_SSL_MODE", "verify-full")
    with pytest.raises(ValueError, match="APP_PROFILE"):
        Settings.from_env()

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("APP_PROFILE", raising=False)
    with pytest.raises(ValueError, match="dev, stg, or prd"):
        Settings.from_env()


def test_dotenv_not_loaded_unless_explicit_dev_outside_container(monkeypatch):
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("APP_PROFILE", raising=False)
    monkeypatch.setenv("DATABASE_SSL_MODE", "verify-full")
    with patch("app.core.config.load_dotenv") as loader:
        settings = Settings.from_env()
    assert settings.environment == "prd"
    loader.assert_not_called()

    monkeypatch.setenv("APP_ENV", "prd")
    with patch("app.core.config.load_dotenv") as loader:
        Settings.from_env()
    loader.assert_not_called()

    monkeypatch.setenv("APP_ENV", "dev")
    monkeypatch.setenv("APP_ENV_REQUIRED", "true")
    monkeypatch.setenv("DATABASE_SSL_MODE", "disable")
    with patch("app.core.config.load_dotenv") as loader:
        Settings.from_env()
    loader.assert_not_called()


def test_app_version_rejects_control_and_non_ascii_characters(monkeypatch):
    monkeypatch.setenv("APP_ENV", "dev")
    monkeypatch.setenv("DATABASE_SSL_MODE", "disable")
    for bad in ("v1.0\r\nX-Injected: 1", "v1.0\n", "v1.0-é"):
        monkeypatch.setenv("APP_VERSION", bad)
        with pytest.raises(ValueError, match="APP_VERSION"):
            Settings.from_env()


def test_custom_ca_strips_quotes_and_crlf(monkeypatch):
    monkeypatch.setenv("APP_ENV", "dev")
    monkeypatch.setenv("DATABASE_SSL_MODE", "verify-full")
    monkeypatch.setenv("DATABASE_SSL_CA_CERT", '"pem\\r\\nlines\\nend"')
    with patch("app.core.config.ssl.create_default_context") as context:
        Settings.from_env()
    context.assert_called_once_with(cafile=None, cadata="pem\nlines\nend")


def test_local_plaintext_is_explicit(monkeypatch):
    monkeypatch.setenv("APP_ENV", "dev")
    monkeypatch.setenv("DATABASE_SSL_MODE", "disable")
    assert Settings.from_env().ssl_context is False


def test_missing_or_invalid_database_url_rejected(monkeypatch):
    monkeypatch.delenv("DATABASE_URL")
    with pytest.raises(ValueError, match="required"):
        Settings.from_env()

    monkeypatch.setenv("APP_ENV", "dev")
    monkeypatch.setenv("DATABASE_SSL_MODE", "disable")
    for bad in (
        "postgresql://user:pw@db/app?application_name=extra",
        "postgresql:///app",
        "sqlite:///tmp.db",
    ):
        monkeypatch.setenv("DATABASE_URL", bad)
        with pytest.raises(ValueError, match="PostgreSQL URL"):
            Settings.from_env()


def test_finite_database_limits_and_migration_connect_args(monkeypatch):
    monkeypatch.setenv("APP_ENV", "dev")
    monkeypatch.setenv("DATABASE_SSL_MODE", "disable")
    monkeypatch.setenv("DATABASE_POOL_SIZE", "8")
    monkeypatch.setenv("DATABASE_MAX_OVERFLOW", "2")
    monkeypatch.setenv("DATABASE_STATEMENT_TIMEOUT_MS", "20000")
    monkeypatch.setenv("DATABASE_LOCK_TIMEOUT_MS", "4000")
    monkeypatch.setenv("DATABASE_IDLE_IN_TRANSACTION_TIMEOUT_MS", "12000")
    monkeypatch.setenv("MIGRATION_STATEMENT_TIMEOUT_MS", "180000")
    monkeypatch.setenv("MIGRATION_LOCK_TIMEOUT_MS", "6000")
    settings = Settings.from_env()
    assert (settings.pool_size, settings.max_overflow) == (8, 2)

    runtime = database_connect_args(settings, migration=False)
    assert runtime["timeout"] == 5
    assert runtime["command_timeout"] == 25.0
    assert runtime["server_settings"] == {
        "statement_timeout": "20000",
        "lock_timeout": "4000",
        "idle_in_transaction_session_timeout": "12000",
    }

    migration = database_connect_args(settings, migration=True)
    assert migration["command_timeout"] == 185.0
    assert migration["server_settings"] == {
        "statement_timeout": "180000",
        "lock_timeout": "6000",
        "idle_in_transaction_session_timeout": "12000",
    }

    monkeypatch.setenv("DATABASE_POOL_SIZE", "0")
    with pytest.raises(ValueError, match="DATABASE_POOL_SIZE"):
        Settings.from_env()
