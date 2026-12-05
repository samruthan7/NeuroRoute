"""Add private graph, event and evidence records."""

from alembic import op

revision = "0004_graphs"
down_revision = "0003_dispatch_revision"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE neuroroute.graphs (
            id uuid PRIMARY KEY,
            owner_id uuid NOT NULL REFERENCES neuroroute.owners(id),
            request_key text NOT NULL,
            definition jsonb NOT NULL,
            routing jsonb NOT NULL,
            status text NOT NULL DEFAULT 'queued',
            event_cursor integer NOT NULL DEFAULT 0,
            UNIQUE (owner_id, request_key),
            UNIQUE (id, owner_id)
        );
        CREATE TABLE neuroroute.graph_events (
            graph_id uuid NOT NULL,
            owner_id uuid NOT NULL,
            sequence integer NOT NULL,
            kind text NOT NULL,
            node_id text,
            payload jsonb NOT NULL,
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            PRIMARY KEY (graph_id, sequence),
            FOREIGN KEY (graph_id, owner_id) REFERENCES neuroroute.graphs(id, owner_id)
        );
        CREATE TABLE neuroroute.evidence_documents (
            id uuid PRIMARY KEY,
            owner_id uuid NOT NULL REFERENCES neuroroute.owners(id),
            source text NOT NULL,
            content_hash text NOT NULL,
            UNIQUE (id, owner_id)
        );
    """)
    op.execute("""
        DO $migration$
        DECLARE extension_schema text;
        BEGIN
            SELECT n.nspname INTO STRICT extension_schema
            FROM pg_catalog.pg_extension e JOIN pg_catalog.pg_namespace n ON n.oid = e.extnamespace
            WHERE e.extname = 'vector';
            EXECUTE format('CREATE TABLE neuroroute.evidence_chunks (
                id uuid PRIMARY KEY,
                owner_id uuid NOT NULL,
                document_id uuid NOT NULL,
                ordinal integer NOT NULL,
                content text NOT NULL,
                content_hash text NOT NULL,
                model text NOT NULL,
                model_digest text NOT NULL,
                embedding %I.vector(384) NOT NULL,
                UNIQUE (document_id, ordinal),
                FOREIGN KEY (document_id, owner_id)
                    REFERENCES neuroroute.evidence_documents(id, owner_id)
            )', extension_schema);
        END
        $migration$;
    """)
    for table in ("graphs", "graph_events", "evidence_documents", "evidence_chunks"):
        op.execute(f"""
            ALTER TABLE neuroroute.{table} ENABLE ROW LEVEL SECURITY;
            ALTER TABLE neuroroute.{table} FORCE ROW LEVEL SECURITY;
            CREATE POLICY owner_scope ON neuroroute.{table} TO neuroroute_app
                USING (owner_id = nullif(current_setting('neuroroute.owner_id', true), '')::uuid)
                WITH CHECK (owner_id = nullif(current_setting('neuroroute.owner_id', true), '')::uuid);
            GRANT SELECT, INSERT ON neuroroute.{table} TO neuroroute_app;
        """)
    op.execute(
        "GRANT UPDATE (status, event_cursor) ON neuroroute.graphs TO neuroroute_app"
    )


def downgrade() -> None:
    raise RuntimeError("Graph evidence is retained. Use a forward migration.")
