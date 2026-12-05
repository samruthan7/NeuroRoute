"""Credential-safe connection boundary for runtime and migration clients."""

from typing import Any

import psycopg
from pydantic import SecretStr


class DatabaseConnectionError(psycopg.OperationalError):
    """Connection failure with a fixed diagnostic and no driver traceback."""


def connect_database(credential: SecretStr, **kwargs: Any) -> psycopg.Connection:
    try:
        return psycopg.connect(credential.get_secret_value(), **kwargs)
    except Exception:  # noqa: BLE001, S110 - a driver traceback can contain credentials
        pass
    raise DatabaseConnectionError("Database connection failed") from None


async def connect_database_async(
    credential: SecretStr, **kwargs: Any
) -> psycopg.AsyncConnection:
    try:
        return await psycopg.AsyncConnection.connect(
            credential.get_secret_value(), **kwargs
        )
    except Exception:  # noqa: BLE001, S110 - a driver traceback can contain credentials
        pass
    raise DatabaseConnectionError("Database connection failed") from None
