"""Add guest sessions, conversations, messages, executions, feedback, and nullable lexical fallback chunks."""

from alembic import op

revision = "0005_assistant"
down_revision = "0004_graphs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE neuroroute.owners
            ADD COLUMN IF NOT EXISTS kind text NOT NULL DEFAULT 'operator'
                CHECK (kind IN ('operator', 'guest')),
            ADD COLUMN IF NOT EXISTS expires_at timestamptz;

        CREATE OR REPLACE FUNCTION neuroroute.authenticate(candidate text) RETURNS uuid
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog
        AS $$
            SELECT id FROM neuroroute.owners
            WHERE credential_digest = candidate
              AND (expires_at IS NULL OR expires_at > now())
        $$;
        REVOKE ALL ON FUNCTION neuroroute.authenticate(text) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION neuroroute.authenticate(text) TO neuroroute_app;

        CREATE OR REPLACE FUNCTION neuroroute.provision_guest(
            p_subject text,
            p_digest text,
            p_expires_at timestamptz
        ) RETURNS uuid
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog
        AS $$
        DECLARE
            new_id uuid;
        BEGIN
            IF p_subject !~ '^guest-[a-zA-Z0-9_-]{8,64}$' THEN
                RAISE EXCEPTION 'Invalid guest subject';
            END IF;
            IF p_digest !~ '^[0-9a-f]{64}$' THEN
                RAISE EXCEPTION 'Invalid credential digest';
            END IF;
            IF p_expires_at <= now() THEN
                RAISE EXCEPTION 'Guest expiry must be in the future';
            END IF;
            INSERT INTO neuroroute.owners (id, subject, credential_digest, kind, expires_at)
            VALUES (gen_random_uuid(), p_subject, p_digest, 'guest', p_expires_at)
            RETURNING id INTO new_id;
            RETURN new_id;
        END
        $$;
        REVOKE ALL ON FUNCTION neuroroute.provision_guest(text, text, timestamptz) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION neuroroute.provision_guest(text, text, timestamptz) TO neuroroute_app;

        ALTER TABLE neuroroute.evidence_chunks
            ALTER COLUMN embedding DROP NOT NULL;

        GRANT DELETE ON neuroroute.evidence_documents, neuroroute.evidence_chunks TO neuroroute_app;

        CREATE TABLE neuroroute.conversations (
            id uuid PRIMARY KEY,
            owner_id uuid NOT NULL REFERENCES neuroroute.owners(id) ON DELETE CASCADE,
            title text NOT NULL DEFAULT 'New conversation',
            summary text,
            context_tokens_used integer NOT NULL DEFAULT 0 CHECK (context_tokens_used >= 0),
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (id, owner_id)
        );
        CREATE INDEX conversations_owner_updated
            ON neuroroute.conversations(owner_id, updated_at DESC);

        CREATE TABLE neuroroute.executions (
            id uuid PRIMARY KEY,
            owner_id uuid NOT NULL REFERENCES neuroroute.owners(id) ON DELETE CASCADE,
            conversation_id uuid,
            status text NOT NULL CHECK (status IN (
                'queued', 'running', 'completed', 'abstained', 'failed', 'cancelled'
            )),
            mode text NOT NULL,
            task_category text NOT NULL,
            complexity text NOT NULL,
            prompt_preview text NOT NULL DEFAULT '',
            answer_preview text NOT NULL DEFAULT '',
            routing jsonb NOT NULL DEFAULT '{}'::jsonb,
            graph jsonb NOT NULL DEFAULT '{}'::jsonb,
            events jsonb NOT NULL DEFAULT '[]'::jsonb,
            verification jsonb NOT NULL DEFAULT '{}'::jsonb,
            telemetry jsonb NOT NULL DEFAULT '{}'::jsonb,
            citations jsonb NOT NULL DEFAULT '[]'::jsonb,
            tool_results jsonb NOT NULL DEFAULT '[]'::jsonb,
            escalations jsonb NOT NULL DEFAULT '[]'::jsonb,
            termination_reason text,
            created_at timestamptz NOT NULL DEFAULT now(),
            finished_at timestamptz,
            UNIQUE (id, owner_id),
            FOREIGN KEY (conversation_id, owner_id)
                REFERENCES neuroroute.conversations(id, owner_id) ON DELETE CASCADE
        );
        CREATE INDEX executions_owner_created
            ON neuroroute.executions(owner_id, created_at DESC);

        CREATE TABLE neuroroute.messages (
            id uuid PRIMARY KEY,
            conversation_id uuid NOT NULL,
            owner_id uuid NOT NULL,
            role text NOT NULL CHECK (role IN ('user', 'assistant')),
            content text NOT NULL,
            attachments jsonb NOT NULL DEFAULT '[]'::jsonb,
            execution_id uuid,
            metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
            created_at timestamptz NOT NULL DEFAULT now(),
            FOREIGN KEY (conversation_id, owner_id)
                REFERENCES neuroroute.conversations(id, owner_id) ON DELETE CASCADE,
            FOREIGN KEY (execution_id, owner_id)
                REFERENCES neuroroute.executions(id, owner_id) ON DELETE SET NULL
        );
        CREATE INDEX messages_conv_created
            ON neuroroute.messages(conversation_id, created_at ASC);

        CREATE TABLE neuroroute.assistant_feedback (
            id uuid PRIMARY KEY,
            owner_id uuid NOT NULL REFERENCES neuroroute.owners(id) ON DELETE CASCADE,
            execution_id uuid NOT NULL,
            rating text NOT NULL CHECK (rating IN ('helpful', 'unhelpful')),
            comment text,
            created_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (owner_id, execution_id),
            FOREIGN KEY (execution_id, owner_id)
                REFERENCES neuroroute.executions(id, owner_id) ON DELETE CASCADE
        );
    """)
    for table in ("conversations", "executions", "messages", "assistant_feedback"):
        op.execute(f"""
            ALTER TABLE neuroroute.{table} ENABLE ROW LEVEL SECURITY;
            ALTER TABLE neuroroute.{table} FORCE ROW LEVEL SECURITY;
            CREATE POLICY owner_scope ON neuroroute.{table} TO neuroroute_app
                USING (owner_id = neuroroute.active_owner())
                WITH CHECK (owner_id = neuroroute.active_owner());
            GRANT SELECT, INSERT, UPDATE, DELETE ON neuroroute.{table} TO neuroroute_app;
        """)


def downgrade() -> None:
    raise RuntimeError("Assistant data is retained. Use a forward migration.")
