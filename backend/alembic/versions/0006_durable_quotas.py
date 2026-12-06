"""Add durable atomic per-owner and global daily quota accounting with forced RLS."""

from alembic import op

revision = "0006_durable_quotas"
down_revision = "0005_assistant"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE neuroroute.daily_quotas (
            day date NOT NULL,
            owner_id uuid NOT NULL REFERENCES neuroroute.owners(id) ON DELETE CASCADE,
            request_count integer NOT NULL DEFAULT 0 CHECK (request_count >= 0),
            updated_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (day, owner_id)
        );
        ALTER TABLE neuroroute.daily_quotas ENABLE ROW LEVEL SECURITY;
        ALTER TABLE neuroroute.daily_quotas FORCE ROW LEVEL SECURITY;
        CREATE POLICY owner_scope ON neuroroute.daily_quotas TO neuroroute_app
            USING (owner_id = neuroroute.active_owner())
            WITH CHECK (owner_id = neuroroute.active_owner());
        GRANT SELECT, INSERT, UPDATE ON neuroroute.daily_quotas TO neuroroute_app;

        CREATE TABLE neuroroute.global_daily_quotas (
            day date PRIMARY KEY,
            neurons_used integer NOT NULL DEFAULT 0 CHECK (neurons_used >= 0),
            request_count integer NOT NULL DEFAULT 0 CHECK (request_count >= 0),
            updated_at timestamptz NOT NULL DEFAULT now()
        );
        REVOKE ALL ON TABLE neuroroute.global_daily_quotas FROM PUBLIC;

        CREATE OR REPLACE FUNCTION neuroroute.reserve_daily_quota(
            p_owner_id uuid,
            p_day date,
            p_owner_limit integer,
            p_global_limit integer,
            p_neurons integer
        ) RETURNS text
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog
        AS $$
        DECLARE
            v_owner_count integer;
            v_global_neurons integer;
        BEGIN
            IF p_neurons < 0 OR p_owner_limit < 1 OR p_global_limit < 1 THEN
                RAISE EXCEPTION 'Invalid quota parameters';
            END IF;

            INSERT INTO neuroroute.global_daily_quotas (day, neurons_used, request_count)
            VALUES (p_day, 0, 0)
            ON CONFLICT (day) DO NOTHING;

            SELECT neurons_used INTO v_global_neurons
            FROM neuroroute.global_daily_quotas
            WHERE day = p_day
            FOR UPDATE;

            INSERT INTO neuroroute.daily_quotas (day, owner_id, request_count)
            VALUES (p_day, p_owner_id, 0)
            ON CONFLICT (day, owner_id) DO NOTHING;

            SELECT request_count INTO v_owner_count
            FROM neuroroute.daily_quotas
            WHERE day = p_day AND owner_id = p_owner_id
            FOR UPDATE;

            IF v_owner_count >= p_owner_limit THEN
                RETURN 'owner_daily_quota_exceeded';
            END IF;

            IF v_global_neurons + p_neurons > p_global_limit THEN
                RETURN 'global_daily_quota_exceeded';
            END IF;

            UPDATE neuroroute.daily_quotas
            SET request_count = request_count + 1, updated_at = now()
            WHERE day = p_day AND owner_id = p_owner_id;

            UPDATE neuroroute.global_daily_quotas
            SET neurons_used = neurons_used + p_neurons,
                request_count = request_count + 1,
                updated_at = now()
            WHERE day = p_day;

            RETURN NULL;
        END
        $$;
        REVOKE ALL ON FUNCTION neuroroute.reserve_daily_quota(uuid, date, integer, integer, integer) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION neuroroute.reserve_daily_quota(uuid, date, integer, integer, integer) TO neuroroute_app;

        CREATE OR REPLACE FUNCTION neuroroute.read_daily_quota_snapshot(p_day date)
        RETURNS TABLE(neurons_used integer, request_count integer)
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog
        AS $$
            SELECT COALESCE((SELECT g.neurons_used FROM neuroroute.global_daily_quotas g WHERE g.day = p_day), 0),
                   COALESCE((SELECT g.request_count FROM neuroroute.global_daily_quotas g WHERE g.day = p_day), 0)
        $$;
        REVOKE ALL ON FUNCTION neuroroute.read_daily_quota_snapshot(date) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION neuroroute.read_daily_quota_snapshot(date) TO neuroroute_app;
    """)


def downgrade() -> None:
    raise RuntimeError("Quota ledger is retained. Use a forward migration.")
