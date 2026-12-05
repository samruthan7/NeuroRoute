from alembic import op

revision = "0001_foundation"
down_revision = None

PRIVATE_TABLES = (
    "runs",
    "run_events",
    "node_attempts",
    "benchmark_runs",
    "benchmark_results",
)


def upgrade() -> None:
    op.get_bind().exec_driver_sql("""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'neuroroute_app') THEN
                CREATE ROLE neuroroute_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE
                    NOINHERIT NOREPLICATION NOBYPASSRLS;
            END IF;
            IF EXISTS (
                SELECT 1 FROM pg_roles r WHERE rolname = 'neuroroute_app'
                  AND (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls
                       OR NOT rolcanlogin OR EXISTS (
                           SELECT 1 FROM pg_auth_members WHERE member = r.oid
                       ))
            ) THEN
                RAISE EXCEPTION 'Runtime role has unexpected privileges';
            END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector') THEN
                RAISE EXCEPTION 'The approved pgvector extension must be installed';
            END IF;
        END $$;
        REVOKE ALL ON SCHEMA neuroroute FROM PUBLIC;
        GRANT USAGE ON SCHEMA neuroroute TO neuroroute_app;

        CREATE TABLE neuroroute.owners (
            id uuid PRIMARY KEY,
            subject text NOT NULL UNIQUE,
            credential_digest text NOT NULL UNIQUE CHECK (credential_digest ~ '^[0-9a-f]{64}$'),
            created_at timestamptz NOT NULL DEFAULT now()
        );

        CREATE FUNCTION neuroroute.authenticate(candidate text) RETURNS uuid
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog
        AS $$ SELECT id FROM neuroroute.owners WHERE credential_digest = candidate $$;
        REVOKE ALL ON FUNCTION neuroroute.authenticate(text) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION neuroroute.authenticate(text) TO neuroroute_app;

        CREATE FUNCTION neuroroute.active_owner() RETURNS uuid
        LANGUAGE sql STABLE SET search_path = pg_catalog
        AS $$
            SELECT CASE WHEN setting ~
                '^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$'
            THEN setting::uuid ELSE NULL END
            FROM (SELECT current_setting('neuroroute.owner_id', true) AS setting) AS context
        $$;
        REVOKE ALL ON FUNCTION neuroroute.active_owner() FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION neuroroute.active_owner() TO neuroroute_app;

        CREATE TABLE neuroroute.components (
            id text NOT NULL,
            version text NOT NULL,
            model text,
            capabilities jsonb NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (id, version)
        );

        CREATE TABLE neuroroute.runs (
            id uuid PRIMARY KEY,
            owner_id uuid NOT NULL REFERENCES neuroroute.owners(id),
            idempotency_key text NOT NULL,
            request_fingerprint text NOT NULL,
            component_id text NOT NULL,
            component_version text NOT NULL,
            configuration_digest text NOT NULL,
            prompt_version text,
            budget jsonb NOT NULL,
            status text NOT NULL CHECK (status IN ('queued','running','completed','failed','cancelled')),
            result jsonb,
            error_code text,
            created_at timestamptz NOT NULL DEFAULT now(),
            started_at timestamptz,
            finished_at timestamptz,
            run_wall_ms double precision CHECK (run_wall_ms >= 0),
            UNIQUE (id, owner_id),
            UNIQUE (owner_id, idempotency_key),
            FOREIGN KEY (component_id, component_version) REFERENCES neuroroute.components(id, version)
        );

        CREATE TABLE neuroroute.run_events (
            run_id uuid NOT NULL,
            owner_id uuid NOT NULL,
            event_sequence integer NOT NULL CHECK (event_sequence BETWEEN 1 AND 3),
            status text NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (run_id, event_sequence),
            FOREIGN KEY (run_id, owner_id) REFERENCES neuroroute.runs(id, owner_id)
        );

        CREATE TABLE neuroroute.node_attempts (
            run_id uuid NOT NULL,
            owner_id uuid NOT NULL,
            attempt_number integer NOT NULL CHECK (attempt_number BETWEEN 1 AND 2),
            status text NOT NULL CHECK (status IN ('completed','failed','cancelled')),
            error_code text,
            telemetry jsonb NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (run_id, attempt_number),
            FOREIGN KEY (run_id, owner_id) REFERENCES neuroroute.runs(id, owner_id)
        );

        CREATE TABLE neuroroute.dataset_tasks (
            dataset_version text NOT NULL,
            task_id text NOT NULL,
            group_id text NOT NULL,
            category text NOT NULL,
            provenance text NOT NULL,
            manifest_digest text NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (dataset_version, task_id)
        );

        CREATE TABLE neuroroute.benchmark_runs (
            id uuid PRIMARY KEY,
            owner_id uuid NOT NULL REFERENCES neuroroute.owners(id),
            dataset_version text NOT NULL,
            config_digest text NOT NULL,
            rubric_version text NOT NULL,
            regime text NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (id, owner_id, dataset_version),
            UNIQUE (owner_id, dataset_version, config_digest, regime)
        );

        CREATE TABLE neuroroute.benchmark_results (
            benchmark_id uuid NOT NULL,
            owner_id uuid NOT NULL,
            dataset_version text NOT NULL,
            task_id text NOT NULL,
            route text NOT NULL,
            run_id uuid NOT NULL,
            score smallint CHECK (score IN (0, 1)),
            evaluation_status text NOT NULL
                CHECK (evaluation_status IN ('scored','human_review','execution_failed')),
            created_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (benchmark_id, task_id, route),
            FOREIGN KEY (benchmark_id, owner_id, dataset_version)
                REFERENCES neuroroute.benchmark_runs(id, owner_id, dataset_version),
            FOREIGN KEY (run_id, owner_id) REFERENCES neuroroute.runs(id, owner_id),
            FOREIGN KEY (dataset_version, task_id)
                REFERENCES neuroroute.dataset_tasks(dataset_version, task_id),
            CHECK ((evaluation_status = 'human_review') = (score IS NULL))
        );

        CREATE INDEX runs_owner_created ON neuroroute.runs(owner_id, created_at);
        CREATE INDEX benchmark_results_run_owner ON neuroroute.benchmark_results(run_id, owner_id);

        INSERT INTO neuroroute.components(id, version, model, capabilities) VALUES
            ('qwen-fast', '1', 'qwen2.5:1.5b', '{"generation":true}'),
            ('qwen-strong', '1', 'qwen2.5:7b', '{"generation":true}'),
            ('minilm', '1', 'all-minilm:l6-v2', '{"embedding_dimensions":384}'),
            ('symbolic', '1', NULL, '{"bounded_algebra":true}');

        GRANT SELECT ON neuroroute.components TO neuroroute_app;
        GRANT SELECT, INSERT ON neuroroute.dataset_tasks, neuroroute.benchmark_runs,
            neuroroute.benchmark_results, neuroroute.node_attempts, neuroroute.run_events
            TO neuroroute_app;
        GRANT SELECT, INSERT ON neuroroute.runs TO neuroroute_app;
        GRANT UPDATE (status, result, error_code, started_at, finished_at, run_wall_ms)
            ON neuroroute.runs TO neuroroute_app;
    """)
    for table in PRIVATE_TABLES:
        op.execute(f"ALTER TABLE neuroroute.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE neuroroute.{table} FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY owner_scope ON neuroroute.{table} TO neuroroute_app
            USING (owner_id = neuroroute.active_owner())
            WITH CHECK (owner_id = neuroroute.active_owner())
        """)


def downgrade() -> None:
    raise RuntimeError("Destructive down migrations are disabled")
