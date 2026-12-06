# syntax=docker/dockerfile:1
FROM python:3.12.14-slim AS dependencies
COPY --from=ghcr.io/astral-sh/uv:0.12.5 /uv /bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project --no-default-groups --group ml --extra nli --no-cache

FROM dependencies AS verified_models
COPY artifacts/phase2b/models-v1 artifacts/phase2b/models-v1
RUN cd artifacts/phase2b/models-v1 && sha256sum --check SHA256SUMS

FROM python:3.12.14-slim
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 NEUROROUTE_MODE=container PGSSLROOTCERT=/etc/ssl/certs/ca-certificates.crt
WORKDIR /app
COPY backend/certs/supabase-root-2021.crt /usr/local/share/ca-certificates/supabase-root-2021.crt
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates && rm -rf /var/lib/apt/lists/* \
    && update-ca-certificates \
    && groupadd --gid 10001 neuroroute && useradd --uid 10001 --gid 10001 --no-create-home neuroroute && install -d -o 10001 -g 10001 /app/.runtime
COPY --from=dependencies /app/.venv .venv
COPY backend/__init__.py backend/__init__.py
COPY backend/app backend/app
COPY ml/collect/pilot.py ml/collect/phase2a.py ml/collect/
COPY ml/prepare/phase2a.py ml/prepare/phase2a_tasks.py ml/prepare/
COPY ml/train/phase2b.py ml/train/phase2b_data.py ml/train/phase2b_features.py ml/train/phase2b_models.py ml/train/
COPY ml/evaluate/phase2b.py ml/evaluate/phase2c.py ml/evaluate/phase2c_policy.py ml/evaluate/phase2c_estimators.py ml/evaluate/
COPY benchmarks/runner/phase2a_residency.py benchmarks/runner/phase2b.py benchmarks/runner/phase5a_resources.py benchmarks/runner/
COPY --from=verified_models /app/artifacts/phase2b/models-v1/correctness.joblib /app/artifacts/phase2b/models-v1/latency.joblib /app/artifacts/phase2b/models-v1/feature-schema.json /app/artifacts/phase2b/models-v1/training-manifest.json artifacts/phase2b/models-v1/
COPY artifacts/phase2c/v1/policy-config.json artifacts/phase2c/v1/manifest.json artifacts/phase2c/v1/warm-execution.joblib artifacts/phase2c/v1/
RUN python -c "import os; from backend.app.routing.artifacts import load; load(); import backend.app.main, backend.app.agent, backend.app.providers, backend.app.tools, backend.app.api.assistant; os.environ.update({'NEUROROUTE_MODE':'container','NEUROROUTE_CLOUD_MODE':'cloud_only','NEUROROUTE_ENABLE_NLI':'false','DATABASE_URL':'postgresql://neuroroute_app:fixture@db.invalid:5432/postgres?sslmode=verify-full','TAVILY_API_KEY':'','GUEST_PROVISION_SECRET':''}); from backend.app.config import load_runtime; from backend.app.main import create_app; cfg = load_runtime(); app = create_app(cfg); assert cfg.neuroroute_cloud_mode == 'cloud_only' and app is not None"
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=20s --timeout=7s --start-period=20s CMD ["python", "-c", "import os; from urllib.request import urlopen; urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8000\")}/readyz', timeout=6).close()"]
CMD ["python", "-m", "backend.app.main"]
