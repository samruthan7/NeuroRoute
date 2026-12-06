import sqlite3

import pytest

from scripts.hosted_identities import database_options, digest, issue, revoke, subject


class OwnerLedger:
    """Local relational fixture for the owner DML, with no production connection."""

    def __init__(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.execute("ATTACH DATABASE ':memory:' AS neuroroute")
        self.connection.execute(
            "CREATE TABLE neuroroute.owners (id TEXT PRIMARY KEY, subject TEXT UNIQUE, credential_digest TEXT UNIQUE)"
        )

    def transaction(self):
        return self.connection

    def execute(self, statement, params):
        return self.connection.execute(
            statement.replace("%s", "?"), tuple(str(value) for value in params)
        )

    def authenticated_owner(self, token):
        row = self.connection.execute(
            "SELECT id FROM neuroroute.owners WHERE credential_digest = ?",
            (digest(token),),
        ).fetchone()
        return row[0] if row else None


def test_issue_and_revoke_separate_hosted_identities():
    db = OwnerLedger()
    identities = [
        subject(role, "snh-final") for role in ("judge", "smoke-a", "smoke-b")
    ]
    tokens = [character * 43 for character in "abc"]
    for name, token in zip(identities, tokens, strict=True):
        issue(db, name, token)
    owners = [db.authenticated_owner(token) for token in tokens]
    assert None not in owners and len(set(owners)) == 3
    with pytest.raises(ValueError):
        issue(db, identities[0], "d" * 43)
    assert db.authenticated_owner(tokens[0]) == owners[0]
    revoke(db, identities[0])
    revoke(db, identities[0])
    assert db.authenticated_owner(tokens[0]) is None
    assert db.authenticated_owner(tokens[1]) == owners[1]
    assert db.connection.execute(
        "SELECT id FROM neuroroute.owners WHERE subject = ?", (identities[0],)
    ).fetchone() == (owners[0],)
    with pytest.raises(ValueError):
        revoke(db, subject("judge", "other-window"))


def test_scope_and_database_connection_fail_closed(tmp_path):
    ca = tmp_path / "provider.crt"
    ca.touch()
    accepted = "postgresql://operator:fixture@db.fixture.supabase.co/postgres"
    options = database_options(accepted, ca)
    assert options["sslmode"] == "verify-full"
    assert options["sslrootcert"] == str(ca)
    with pytest.raises(ValueError):
        database_options(accepted + "?hostaddr=127.0.0.1", ca)
    with pytest.raises(ValueError):
        database_options(accepted.replace("operator", "neuroroute_app"), ca)
    with pytest.raises(ValueError):
        subject("pilot", "snh-final")
    with pytest.raises(ValueError):
        subject("judge", "../snh-final")
