"""Manage dedicated hosted workspace credentials using the existing owner table."""

import argparse
import getpass
import re
import secrets
import sys
import warnings
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
from psycopg.conninfo import conninfo_to_dict
from pydantic import SecretStr

from backend.app.persistence.connection import connect_database

ROLES = ("judge", "smoke-a", "smoke-b")
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
WINDOW = re.compile(r"[a-z0-9][a-z0-9-]{0,31}")


def subject(role, window):
    if role not in ROLES or not WINDOW.fullmatch(window):
        raise ValueError("Invalid hosted identity scope")
    return f"hosted-{role}-{window}"


def hidden(prompt):
    if not sys.stdin.isatty():
        raise ValueError("An interactive terminal is required")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        return getpass.getpass(prompt)


def digest(token):
    if not TOKEN.fullmatch(token):
        raise ValueError("Invalid workspace token format")
    return sha256(token.encode()).hexdigest()


def issue(db, name, token):
    credential = digest(token)
    with db.transaction():
        result = db.execute(
            """
            INSERT INTO neuroroute.owners (id, subject, credential_digest)
            VALUES (%s, %s, %s)
            ON CONFLICT (subject) DO NOTHING RETURNING id
            """,
            (uuid4(), name, credential),
        ).fetchone()
        if result is None:
            raise ValueError("Identity already exists; use a new approved window")


def revoke(db, name):
    with db.transaction():
        result = db.execute(
            """
            UPDATE neuroroute.owners SET credential_digest = %s
            WHERE subject = %s RETURNING id
            """,
            (secrets.token_hex(32), name),
        ).fetchone()
        if result is None:
            raise ValueError("Identity does not exist")


def database_options(dsn, ca):
    url = urlsplit(dsn)
    info = conninfo_to_dict(dsn)
    if (
        url.scheme != "postgresql"
        or url.hostname != info.get("host")
        or not url.hostname
        or not url.hostname.endswith((".pooler.supabase.com", ".supabase.co"))
        or not url.username
        or not info.get("password")
        or url.username.split(".")[0] == "neuroroute_app"
        or set(info)
        - {"host", "port", "dbname", "user", "password", "sslmode", "sslrootcert"}
        or not ca.is_absolute()
        or not ca.is_file()
    ):
        raise ValueError(
            "Expected the privileged Supabase DNS DSN and absolute CA path"
        )
    return {
        "hostaddr": "",
        "sslmode": "verify-full",
        "sslrootcert": str(ca),
        "gssencmode": "disable",
        "connect_timeout": 5,
        "autocommit": True,
        "options": "-c statement_timeout=8000 -c lock_timeout=3000",
    }


def verify(token, revoked):
    digest(token)
    with httpx.Client(trust_env=False, follow_redirects=False, timeout=10) as client:
        result = client.get(
            "http://127.0.0.1:8000/api/v1/session",
            headers={"Authorization": f"Bearer {token}"},
        )
    expected = 401 if revoked else 200
    print(f"Loopback identity probe: HTTP {result.status_code}; expected {expected}.")
    return result.status_code == expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("issue", "revoke"):
        command = sub.add_parser(action)
        command.add_argument("--role", required=True, choices=ROLES)
        command.add_argument("--window", required=True)
        command.add_argument("--ca", required=True, type=Path)
        command.add_argument("--approved", action="store_true", required=True)
    check = sub.add_parser("verify")
    check.add_argument("--revoked", action="store_true")
    args = parser.parse_args()
    try:
        if args.action == "verify":
            return 0 if verify(hidden("Workspace token: "), args.revoked) else 1
        name = subject(args.role, args.window)
        token = (
            hidden("New workspace token from password manager: ")
            if args.action == "issue"
            else None
        )
        if token is not None and token != hidden("Confirm workspace token: "):
            raise ValueError("Token confirmation differs")
        if token is not None:
            digest(token)
        dsn = hidden("Approved privileged database DSN: ")
        with connect_database(SecretStr(dsn), **database_options(dsn, args.ca)) as db:
            transport = db.execute(
                "SELECT ssl FROM pg_catalog.pg_stat_ssl WHERE pid = pg_backend_pid()"
            ).fetchone()
            if not db.pgconn.ssl_in_use or transport != (True,):
                raise ValueError("TLS required on both database connection legs")
            if args.action == "issue":
                issue(db, name, token)
            else:
                revoke(db, name)
        print(f"{args.action} committed for {name}. Verify through the loopback API.")
    except Exception as error:  # noqa: BLE001 - never print driver diagnostics
        # Driver diagnostics can contain connection details.
        print(f"{args.action} failed ({type(error).__name__}).", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
