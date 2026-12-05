"""Allow atomic revision of the selected component on the owner-protected run row."""

from alembic import op

revision = "0003_dispatch_revision"
down_revision = "0002_routing"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        GRANT UPDATE (component_id, component_version, configuration_digest, prompt_version)
        ON neuroroute.runs TO neuroroute_app;
    """)


def downgrade() -> None:
    op.execute("""
        REVOKE UPDATE (component_id, component_version, configuration_digest, prompt_version)
        ON neuroroute.runs FROM neuroroute_app;
    """)
