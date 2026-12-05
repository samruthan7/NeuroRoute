"""Persist routing decisions on the existing owner-protected run row."""

from alembic import op

revision = "0002_routing"
down_revision = "0001_foundation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE neuroroute.runs ADD COLUMN routing jsonb;
        GRANT UPDATE (routing) ON neuroroute.runs TO neuroroute_app;
    """)


def downgrade() -> None:
    raise RuntimeError("Routing history requires a forward migration")
