# Studio testing

Run the locked frontend and checks from PowerShell.

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run lint
npm.cmd run typecheck
npm.cmd test
npm.cmd run build
npx.cmd playwright install chromium
npm.cmd run e2e
```

For live coverage, start the local Ollama and FastAPI services before running the browser suite. The suite starts the production Next.js server on port 3100 with an ephemeral session key. Set `STUDIO_LIVE_TESTS=1` to enable the real paths. Keep the existing two test owners in `.runtime`. Set `STUDIO_TEST_BENCHMARK_OWNER` to the filename stem of the provisioned aggregate owner token if it differs from the development fixture.

Playwright runs live model and retrieval tests serially. It captures public, synthetic development-task and approved aggregate screenshots under `.runtime/studio-playwright`. Automatic trace, screenshot on failure and video capture are disabled. The revision fixture intercepts only the graph snapshot and SSE requests after workspace sign-in. The real reconnect test interrupts an actual streamed HTTP response and checks cursor replay and the terminal output. The browser and backend suites do not run the held-out evaluation.

With `STUDIO_LIVE_TESTS` unset, `final-review.spec.ts` renders the production build with a per-run synthetic session and browser fixture responses. It covers theme persistence, a 390-pixel Studio viewport, graph revisions, verification, escalation, benchmarks, nullable host readings, retrieval scores, and history filtering, pagination and empty, loading and error states. Captures are saved under `.runtime/studio-final`. The live suite uses the actual owner credentials and asserts retrieval scores and cross-owner 404 responses. The focused offline backend tests exercise real HTTP route validation and authentication logic with a test database boundary, and the Windows resource sampler separately runs against the host.

After additive backend changes, verify in a separate pass from the repository root.

```powershell
uv run --locked ruff check backend
uv run --locked ruff format --check backend
$env:NEUROROUTE_LIVE_TESTS = '1'
$env:NEUROROUTE_PHASE3_LIVE_TESTS = '1'
$env:NEUROROUTE_PHASE4_LIVE_TESTS = '1'
$env:NEUROROUTE_CONSOLIDATED_LIVE = '1'
uv run --locked python -m pytest -q
git diff --check
```

Use `uv run --locked python -m pytest -q backend/tests/unit/test_studio_observations.py` for the focused offline suite. For the real larger-model cancellation case with the API already running, keep `NEUROROUTE_CONSOLIDATED_LIVE=1`. This selects the existing dispatcher through HTTP. The standalone case acquires its own exclusive dispatcher lock.

Run the consolidated backend suite and authenticated browser suite sequentially against the same FastAPI dispatcher. The final credential-backed run passed 178 backend cases and seven authenticated Chromium cases. The eight earlier offline failures passed with access to the existing runtime files and model payloads. If frontend implementation and dependencies are unchanged, reuse the verified production build and run only the authenticated browser cases.

```powershell
$env:STUDIO_LIVE_TESTS = '1'
npm.cmd run e2e -- e2e/studio.spec.ts --grep-invert 'landing, mobile layout'
```

[Observed results and acceptance gates](PHASE_5B_REPORT.md)
