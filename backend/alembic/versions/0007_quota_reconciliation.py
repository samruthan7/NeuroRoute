"""Separate per-guest request limits from atomic provider Neuron reservation and reconciliation."""

from alembic import op

revision = "0007_quota_reconciliation"
down_revision = "0006_durable_quotas"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE OR REPLACE FUNCTION neuroroute.reserve_guest_request(
            p_owner_id uuid,
            p_day date,
            p_owner_limit integer
        ) RETURNS text
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog
        AS $$
        DECLARE
            v_owner_count integer;
        BEGIN
            IF p_owner_limit < 1 THEN
                RAISE EXCEPTION 'Invalid owner limit';
            END IF;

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

            UPDATE neuroroute.daily_quotas
            SET request_count = request_count + 1, updated_at = now()
            WHERE day = p_day AND owner_id = p_owner_id;

            RETURN NULL;
        END
        $$;
        REVOKE ALL ON FUNCTION neuroroute.reserve_guest_request(uuid, date, integer) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION neuroroute.reserve_guest_request(uuid, date, integer) TO neuroroute_app;

        CREATE OR REPLACE FUNCTION neuroroute.reserve_provider_neurons(
            p_day date,
            p_global_limit integer,
            p_neurons integer
        ) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog
        AS $$
        DECLARE
            v_global_neurons integer;
        BEGIN
            IF p_neurons < 0 OR p_global_limit < 1 THEN
                RAISE EXCEPTION 'Invalid neuron parameters';
            END IF;

            INSERT INTO neuroroute.global_daily_quotas (day, neurons_used, request_count)
            VALUES (p_day, 0, 0)
            ON CONFLICT (day) DO NOTHING;

            SELECT neurons_used INTO v_global_neurons
            FROM neuroroute.global_daily_quotas
            WHERE day = p_day
            FOR UPDATE;

            IF v_global_neurons + p_neurons > p_global_limit THEN
                RETURN false;
            END IF;

            UPDATE neuroroute.global_daily_quotas
            SET neurons_used = neurons_used + p_neurons,
                request_count = request_count + 1,
                updated_at = now()
            WHERE day = p_day;

            RETURN true;
        END
        $$;
        REVOKE ALL ON FUNCTION neuroroute.reserve_provider_neurons(date, integer, integer) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION neuroroute.reserve_provider_neurons(date, integer, integer) TO neuroroute_app;

        CREATE OR REPLACE FUNCTION neuroroute.reconcile_provider_neurons(
            p_day date,
            p_reserved integer,
            p_actual integer
        ) RETURNS integer
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog
        AS $$
        DECLARE
            v_new_total integer;
        BEGIN
            IF p_reserved < 0 OR p_actual < 0 THEN
                RAISE EXCEPTION 'Invalid reconciliation parameters';
            END IF;

            INSERT INTO neuroroute.global_daily_quotas (day, neurons_used, request_count)
            VALUES (p_day, 0, 0)
            ON CONFLICT (day) DO NOTHING;

            UPDATE neuroroute.global_daily_quotas
            SET neurons_used = GREATEST(0, neurons_used - p_reserved + p_actual),
                updated_at = now()
            WHERE day = p_day
            RETURNING neurons_used INTO v_new_total;

            RETURN COALESCE(v_new_total, 0);
        END
        $$;
        REVOKE ALL ON FUNCTION neuroroute.reconcile_provider_neurons(date, integer, integer) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION neuroroute.reconcile_provider_neurons(date, integer, integer) TO neuroroute_app;
    """)


def downgrade() -> None:
    raise RuntimeError("Quota ledger is retained. Use a forward migration.")
