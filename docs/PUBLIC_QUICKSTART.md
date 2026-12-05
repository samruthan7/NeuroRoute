# Public checkout setup

From the checkout root in PowerShell, install Python 3.12, uv, Node 24 and Ollama. Provision a dedicated PostgreSQL database with pgvector. Copy `.env.example` to `.env` if absent and set the migration connection locally using the migration template. Use a migration login authorized to create the application schema and roles.

```powershell
uv sync --locked --python 3.12 --extra nli
uv run --locked python -m backend.app.persistence.admin inspect
uv run --locked python -m backend.app.persistence.admin migrate
uv run --locked python -m backend.app.persistence.admin runtime
uv run --locked python -m backend.app.persistence.admin owners
```

The runtime step configures the restricted role and writes ignored runtime configuration. Use a private environment file and keep issued owner tokens in the ignored runtime directory. Provision the exact Ollama and NLI assets described in the [deployment guide](DEPLOYMENT_GUIDE.md). Start Ollama, run `.\scripts\studio.ps1 preflight` from the root, then start the backend with `.\scripts\studio.ps1 backend`.

In a second PowerShell session opened at the checkout root:

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run build
$env:STUDIO_SESSION_KEY = node -e "process.stdout.write(require('node:crypto').randomBytes(32).toString('hex'))"
..\scripts\studio.ps1 frontend
```

Open the Studio at `http://localhost:3000` and enter the locally issued owner token. Try bounded arithmetic and a short text task, then inspect each graph and the durable event sequence. The authenticated benchmark view requires publication to your own authorized local workspace. The primary and recovery summaries can also be read directly in [the Phase 5A report](PHASE_5A_REPORT.md).
