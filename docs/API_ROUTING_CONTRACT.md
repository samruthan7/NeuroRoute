# Phase 2D routing API

All endpoints use the existing bearer authentication on the loopback backend. The authenticated principal supplies owner context. The existing /v1 alias and explicitly selected component requests remain supported.

| Method and path | Contract |
| --- | --- |
| POST /api/v1/runs | Use the original component request or the routed request below. Requires Idempotency-Key. Returns 202 with run_id and status. |
| POST /api/v1/routing/preview | Evaluates routing and returns candidate estimates, runtime observations and decisions with HTTP 200. It only performs metadata reads and CPU scoring. |
| GET /api/v1/runs/{run_id} | Returns the run state, actual output and executed component metadata. |
| GET /api/v1/runs/{run_id}/routing | Returns ordered decision records. An explicit legacy component run has an empty decision list. |
| GET /api/v1/runs/{run_id}/telemetry | Returns actual component attempts with available provider timings. |
| GET /api/v1/routing/policies | Lists modes and versions with deployment availability and caller authorization. |
| GET /api/v1/models/status | Reports checked inference predictor artifacts and degradation reasons. Per-request Ollama installation and residency are in routing decisions. |

Both POST forms reject extra fields. A routed POST requires text of 1–768 characters and accepts an optional typed symbolic operation and expression. The default mode is capability. Other modes are fixed-fast, fixed-strong, learned and shadow. The profile defaults to balanced. Other profiles are accuracy-first, latency-first and resource-efficient. A supplied max_latency_ms ranges from 100 to 120,000. Omission sets a 90-second hard deadline and disables the optional historical latency feasibility filter. max_output_tokens is an integer from 1 to 256. The backend can impose a lower cap. max_compute is a finite nonnegative parameter-billion-token proxy. allowed_routes is a nonempty set of symbolic, qwen-fast and qwen-strong.

```powershell
$origin = 'http://127.0.0.1:8000/api/v1'
$headers = @{ Authorization = 'Bearer ' + (Get-Content -Raw .runtime\pilot.token).Trim() }
$body = @{
    text = 'What is 4 multiplied by 6?'
    mode = 'shadow'
    symbolic = @{ operation = 'arithmetic'; expression = '4*6' }
} | ConvertTo-Json -Depth 3
Invoke-RestMethod "$origin/routing/preview" -Method Post -Headers $headers -ContentType application/json -Body $body
$headers['Idempotency-Key'] = [guid]::NewGuid().ToString()
$run = Invoke-RestMethod "$origin/runs" -Method Post -Headers $headers -ContentType application/json -Body $body
Invoke-RestMethod "$origin/runs/$($run.run_id)/routing" -Headers $headers
```

HTTP 401 requires valid authentication. HTTP 403 covers direct learned selection by a non-allow-listed owner. HTTP 404 applies to missing and inaccessible runs. HTTP 409 covers conflicting idempotent payloads. HTTP 422 covers invalid inputs and preflight abstention at submission. Preview returns the abstention record with candidate reasons. HTTP 503 covers dependency/predictor failure or a full dispatcher. HTTP 504 covers a deadline consumed before acceptance. A deadline after acceptance appears in the run and attempt records. A repeated accepted submission with the same owner, key and payload returns the same run ID.

The candidate correctness field is a route estimate. The observed outcome and provider timing are in the snapshot and telemetry. The development evidence stores original HTTP response records with public development inputs. [Phase 2D report](PHASE_2D_REPORT.md)
