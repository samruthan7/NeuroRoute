from alembic import context
from sqlalchemy import create_engine, pool

from backend.app.config import MigrationSettings
from backend.app.persistence.connection import connect_database


def run() -> None:
    if context.is_offline_mode():
        raise RuntimeError(
            "Use the online migration command with the migration identity"
        )
    credential = MigrationSettings().migration_database_url
    engine = create_engine(
        "postgresql+psycopg://",
        creator=lambda: connect_database(
            credential,
            connect_timeout=5,
            options="-c statement_timeout=15000 -c lock_timeout=5000",
        ),
        poolclass=pool.NullPool,
        hide_parameters=True,
    )
    try:
        with engine.connect() as connection, connection.begin():
            connection.exec_driver_sql("CREATE SCHEMA IF NOT EXISTS neuroroute")
            context.configure(connection=connection, version_table_schema="neuroroute")
            context.run_migrations()
    finally:
        engine.dispose()


run()
