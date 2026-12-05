import asyncio
import traceback

import psycopg
import pytest
from pydantic import SecretStr

from backend.app.persistence.connection import (
    DatabaseConnectionError,
    connect_database,
    connect_database_async,
)


def fake_credential() -> SecretStr:
    return SecretStr(
        "postgresql://fixture:FakeOnly123@db.invalid/fixture?sslmode=require"
    )


def fail_driver(raw, **kwargs):
    raise psycopg.OperationalError(f"driver included {raw!r}")


async def fail_driver_async(raw, **kwargs):
    fail_driver(raw, **kwargs)


def inspect_error(error):
    rendered = "".join(
        traceback.TracebackException.from_exception(error, capture_locals=True).format()
    )
    assert error.__context__ is None
    assert error.__cause__ is None
    assert str(error) == "Database connection failed"
    for sensitive in ("FakeOnly123", "db.invalid", "driver included"):
        assert sensitive not in rendered


def test_sync_database_driver_traceback_is_discarded(monkeypatch):
    monkeypatch.setattr(psycopg, "connect", fail_driver)
    with pytest.raises(DatabaseConnectionError) as captured:
        connect_database(fake_credential(), connect_timeout=1)
    inspect_error(captured.value)


@pytest.mark.asyncio
async def test_async_database_driver_traceback_is_discarded(monkeypatch):
    monkeypatch.setattr(psycopg.AsyncConnection, "connect", fail_driver_async)
    with pytest.raises(DatabaseConnectionError) as captured:
        await connect_database_async(fake_credential(), connect_timeout=1)
    inspect_error(captured.value)


@pytest.mark.asyncio
async def test_async_database_connection_preserves_cancellation(monkeypatch):
    async def cancel(*args, **kwargs):
        raise asyncio.CancelledError

    monkeypatch.setattr(psycopg.AsyncConnection, "connect", cancel)
    with pytest.raises(asyncio.CancelledError):
        await connect_database_async(fake_credential())


@pytest.mark.asyncio
async def test_runtime_transaction_redacts_driver_traceback(monkeypatch):
    from backend.app.config import Settings
    from backend.app.persistence.database import Database

    monkeypatch.setattr(psycopg.AsyncConnection, "connect", fail_driver_async)
    database = Database(
        Settings(
            database_url=SecretStr(
                "postgresql://neuroroute_app:FakeOnly123@db.invalid/fixture?sslmode=require"
            )
        )
    )
    with pytest.raises(DatabaseConnectionError) as captured:
        async with database.transaction():
            pytest.fail("failed connection entered a transaction")
    inspect_error(captured.value)


@pytest.mark.parametrize(
    ("authority", "allowed"),
    [
        ("neuroroute_app.project:fixture@aws-0-test.pooler.supabase.com:5432", True),
        ("neuroroute_app.project:fixture@aws-0-test.pooler.supabase.com:6543", False),
        ("neuroroute_app.project:fixture@db.invalid:5432", False),
        ("postgres.project:fixture@aws-0-test.pooler.supabase.com:5432", False),
    ],
)
def test_runtime_session_pooler_identity(authority, allowed):
    from pydantic import SecretStr

    from backend.app.config import validate_db_url

    value = SecretStr(f"postgresql://{authority}/postgres?sslmode=require")
    if allowed:
        assert validate_db_url(value, runtime=True) == value
        with pytest.raises(ValueError):
            validate_db_url(value, runtime=False)
    else:
        with pytest.raises(ValueError):
            validate_db_url(value, runtime=True)
