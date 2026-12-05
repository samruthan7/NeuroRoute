# CI and release validation

[Offline validation](../.github/workflows/validate.yml) checks the uv lock, Python lint and format, offline tests, retained checksums, credential indicators, the npm lock, frontend lint and strict types, Vitest, production compilation, Chromium fixtures and two Docker image builds. Pull requests receive read-only repository permissions and no live credentials or GPU access. The workflows are defined locally and have no observed GitHub run.

[Approved live validation (source reference)](PUBLIC_RELEASE.md#omitted-material) is manually dispatched on master. It expects a dedicated trusted Windows runner with the exact dispatched revision, the approved native provider and database, and the existing protected test owners. Configure the approved environment review and runner label before enabling the workflow. Keep untrusted jobs off that runner. The job uses the existing dispatcher, then runs browser cases serially. It does not provision access or deploy.

Run the commands in [Studio testing](FRONTEND_TESTING.md) for the native suite. Use `uv run --locked python scripts/release_integrity.py --nli` for local model and release integrity. Use `uv run --locked python scripts/release_scan.py --history --protected` in the authorized workspace for historical and exact-current credential comparisons. Publication review paths require human approval even when the credential scanner reports no matches.

The historical private live workflow referenced above is excluded from this export. Use the documented live test flags with your own authorized local services. The included workflow covers offline validation and container builds.
