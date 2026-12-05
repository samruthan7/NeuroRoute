"""Provision local credentials and apply the dedicated-schema migrations."""

import argparse
import json
import secrets
from hashlib import sha256
from pathlib import Path
from urllib.parse import quote, urlsplit, urlunsplit
from uuid import uuid4

import psycopg
from alembic import command
from alembic.config import Config
from psycopg import sql
from pydantic import SecretStr

from backend.app.config import MigrationSettings, Settings
from backend.app.persistence.connection import connect_database

LOCAL = Path(".runtime")
RUNTIME_ENV = Path(".env.runtime")


def inspect(connection: psycopg.Connection) -> None:
    row = connection.execute("""
        SELECT current_setting('server_version'), ssl, version,
            (SELECT extversion FROM pg_extension WHERE extname='vector'),
            to_regnamespace('neuroroute') IS NOT NULL,
            EXISTS (SELECT 1 FROM pg_roles WHERE rolname='neuroroute_app')
        FROM pg_stat_ssl WHERE pid=pg_backend_pid()
    """).fetchone()
    if row is None:
        raise RuntimeError
    print(
        json.dumps(
            dict(
                zip(
                    (
                        "postgres",
                        "tls",
                        "tls_version",
                        "vector",
                        "schema_exists",
                        "runtime_role_exists",
                    ),
                    row,
                    strict=True,
                )
            )
        )
    )


def runtime_credential(migration_url: SecretStr, password: SecretStr) -> SecretStr:
    url = urlsplit(migration_url.get_secret_value())
    host = url.netloc.rsplit("@", 1)[-1]
    userinfo = quote(password.get_secret_value(), safe="")
    return SecretStr(
        urlunsplit(url._replace(netloc=f"neuroroute_app:{userinfo}@{host}"))
    )


def runtime(connection: psycopg.Connection, migration_url: SecretStr) -> None:
    if RUNTIME_ENV.exists():
        raise FileExistsError
    row = connection.execute("""
        SELECT rolpassword IS NULL FROM pg_authid WHERE rolname='neuroroute_app'
    """).fetchone()
    if row != (True,):
        raise RuntimeError
    password = SecretStr(secrets.token_urlsafe(36))
    verifier = SecretStr(
        connection.pgconn.encrypt_password(
            password.get_secret_value().encode(),
            b"neuroroute_app",
            b"scram-sha-256",
        ).decode()
    )
    credential = runtime_credential(migration_url, password)
    try:
        with RUNTIME_ENV.open("x", encoding="utf-8") as file:
            file.write(f"DATABASE_URL={credential.get_secret_value()}\n")
        connection.execute(
            sql.SQL("ALTER ROLE neuroroute_app PASSWORD {}").format(
                sql.Literal(verifier.get_secret_value()),
            )
        )
        with connect_database(credential, connect_timeout=5) as probe:
            if probe.execute("SELECT current_user").fetchone() != ("neuroroute_app",):
                raise RuntimeError
        print("Restricted runtime credential provisioned and authenticated.")
    except (OSError, RuntimeError, psycopg.Error):
        # Preserve the credential if SQL may already have committed.
        raise RuntimeError("Check the generated .env.runtime and role state") from None


def create_owner(connection: psycopg.Connection, name: str) -> None:
    if name not in {"pilot", "isolation-a", "isolation-b"}:
        raise ValueError
    LOCAL.mkdir(exist_ok=True)
    target = LOCAL / f"{name}.token"
    if target.exists():
        print(f"Local credential already exists for {name}.")
        return
    token = secrets.token_urlsafe(32)
    with connection.transaction():
        connection.execute(
            """
            INSERT INTO neuroroute.owners(id,subject,credential_digest) VALUES (%s,%s,%s)
        """,
            (uuid4(), name, sha256(token.encode()).hexdigest()),
        )
        with target.open("x", encoding="utf-8") as file:
            file.write(token)
    print(f"Local credential provisioned for {name}.")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "operation", choices=["inspect", "migrate", "runtime", "owners"]
    )
    args = parser.parse_args()
    try:
        migration_url = MigrationSettings().migration_database_url
        if args.operation == "migrate":
            command.upgrade(Config("alembic.ini"), "head")
            print("Alembic upgrade complete.")
            return
        with connect_database(
            migration_url,
            connect_timeout=5,
            autocommit=True,
            options="-c statement_timeout=10000 -c lock_timeout=5000",
        ) as connection:
            if args.operation == "inspect":
                inspect(connection)
            elif args.operation == "runtime":
                runtime(connection, migration_url)
                Settings()
            elif args.operation == "owners":
                for name in ("pilot", "isolation-a", "isolation-b"):
                    create_owner(connection, name)
    except Exception as exc:  # noqa: BLE001 - driver errors can expose credentials
        code = getattr(exc, "sqlstate", None)
        # Driver errors can contain connection parameters, so emit only approved metadata.
        if code is None:
            code = getattr(getattr(exc, "orig", None), "sqlstate", None)
        parser.exit(
            1,
            f"{args.operation} failed ({type(exc).__name__}, SQLSTATE {code or 'unavailable'}).\n",
        )


if __name__ == "__main__":
    main()
