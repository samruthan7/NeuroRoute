# Studio & Live Assistant Demo Guide

## Live Public Assistant (`https://neuro-route-orpin.vercel.app`)

The production assistant runs independently of any local laptop via Vercel (`https://neuro-route-orpin.vercel.app`), Render (`https://neuroroute-api-o2yd.onrender.com`), Cloudflare Workers AI, and Supabase PostgreSQL + `pgvector`. Note that Render Free spins down after 15 minutes of inactivity (~40–60s cold start, handled automatically by the status banner's bounded retries).

## Public video walkthrough

| Time | Show |
| --- | --- |
| 0:00–0:20 | Click Launch Studio in a fresh browser. Point to the Recorded mode label and the service availability indicator. |
| 0:20–0:55 | Choose Symbolic correction. Step from the original graph to revision 1, inspect a node and show the exact final answer. |
| 0:55–1:25 | Open the learned and capability examples. Change the constraint screen and explain the distinction between recorded predictions and measured attempts. |
| 1:25–1:50 | Replay the stronger-model retry and evidence retry. Inspect the verification reason and the abstention, then download a structured report. |
| 1:50–2:20 | Open the comparison arena. Show all five policies and paired uncertainty. State that the full verified pipeline missed the original performance target. |

Use the private Studio only for the separate live demonstration after availability is verified.

Start FastAPI, Ollama and the Studio as described in the README. Sign in with a development workspace token. Open the Playground and choose an illustrative example.

The Studio sidebar groups authoring and history under Workspace, and graph analysis under Inspect. On mobile, open the navigation drawer from the top bar. Use the execution tabs to move among Graph, Routing, Verification, Escalation and Resources while retaining the current execution. **Open in Playground** keeps the selected journal and outcome alongside the task composer.

| Demonstration | Studio interaction |
| --- | --- |
| Direct symbolic and verified arithmetic | Choose Direct symbolic computation or Exact verification. Compile, execute and inspect the calculation node and outcome. |
| Small and strong models | Run the two fixed examples serially and open the direct component result and attempt telemetry. |
| Symbolic-assisted and multibranch graphs | Use Symbolic-assisted explanation or Parallel calculations and inspect the declared dependencies. |
| Evidence retrieval | In Evidence, ingest an illustrative source such as “Pine observatory memo” with “The observatory maintenance code is LARK-72.” Choose it under Evidence and retry budgets in Playground. Inspect the retrieval node for the quoted excerpt and similarity when recorded. |
| Automatic escalation | Try Arithmetic escalation candidate and open Escalation Timeline. For a document query, reserve some output tokens for retrieval retry under a verified graph policy. Escalation depends on findings and budget. |
| Budget rejection | Try Budget rejection. A 0.1-second cap can exhaust admission time. Inspect any backend reason or terminal outcome. |
| Cancellation | Run Cancellation practice and select Cancel execution while the graph is active. Verify the durable cancelled state in Graph Studio and History. |

Live examples use development inputs. Provider availability, model residency and generated output affect each run. A task can finish before cancellation or pass verification without revision. Open `/evaluation` for the public recorded comparison and development revision summaries. The authenticated Benchmark Laboratory includes additional owner-scoped evidence.

## Timed walkthrough

Use the existing approved development owner on the Windows-native release. Keep the app local and keep credentials out of the recording. Run the deployment preflight and recorded fallback before presenting. [Deployment](DEPLOYMENT_GUIDE.md)

### Two-minute script

| Time | Show |
| --- | --- |
| 0:00–0:20 | Landing and Overview. Describe visible component readiness and the distinction between recorded evidence and estimates. |
| 0:20–0:50 | In Playground select Exact verification. Compile, then execute. Show the direct symbolic calculation and the real SSE events updating Graph Studio. |
| 0:50–1:20 | Use an arithmetic escalation candidate or open the recorded development escalation if the live model finishes differently. Show the typed failure, exact symbolic correction and revision selector. |
| 1:20–1:45 | Open Recorded Evaluation. Show all five policies and the paired intervals, then explain the verified arms' abstention and the unmet hypothesis. |
| 1:45–2:00 | Open Resource Analytics and Execution History. Call out host-wide samples versus execution telemetry and show the durable run. |

### Longer technical walkthrough

1. Start on Overview and compare registration, backend health and last observed CPU NLI readiness.
2. Run a direct symbolic task and a capability-routed language task. Compare the routing reasons and chosen component. Open the graph's node timings.
3. Follow real SSE updates, refresh the execution route, and show durable recovery. Inspect the exact verification outcome.
4. Use the arithmetic escalation development fixture and inspect both revisions. If output varies, show the prior recorded correction with its provenance.
5. In Evidence ingest a short synthetic source and select it for the Evidence retrieval example. Inspect citation, cosine similarity and any abstention. Keep similarity separate from factual correctness.
6. Open Recorded Evaluation for the original held-out comparison. Use the authorized Benchmark Laboratory for the separate recovery wave, then show resources and history filters.

When the provider or network is unavailable, use the committed public and synthetic screenshots and the authorized recorded development graph. Label each recorded step. See the [pitch, submission text and measured results](HACKATHON_SUBMISSION_GUIDE.md).
