# NeuroRoute judge demo

Use an operator-provisioned, empty judge workspace with only synthetic inputs. Keep the sign-in screen off camera. Only enable hosted mode after the operator records gateway and authenticated smoke acceptance. Otherwise use the Windows-native fallback or present the recorded path.

## Rehearsal inputs and inspection points

In Studio open **Execution Playground**. For adaptive graphs select **Capability routing**, then **Compile graph** to inspect the selection and **Execute** to dispatch. Reset the form between cases. Use a 90-second deadline and up to 12 attempts unless indicated. Run model cases serially and let each finish before starting another.

| Requirement | Input and controls | Expected routing and evidence |
| --- | --- | --- |
| R1 · Components | Run **Small-model generation** (“Explain why a bicycle stays upright while moving in one paragraph.”) then **Strong-model generation** (“Compare breadth-first and depth-first search in three short sentences.”). Use 64 output tokens each. | Fixed direct runs use Qwen 2.5 1.5B and Qwen 2.5 7B respectively. Inspect the actual component result and telemetry. Direct runs have no graph revision. The exact and evidence cases below exercise SymPy, MiniLM and CPU DeBERTa NLI. |
| R2 · Adaptive selection | Compile **Exact verification** and then **Evidence retrieval** with the source below. Compare both in **Routing Intelligence** after execution. | The exact request selects a symbolic graph. The document request selects embeddings, retrieval and language generation. Inspect eligible candidates and selection reasons. For trained candidate correctness use the recorded learned arm and [Phase 2B report](PHASE_2B_REPORT.md). Fresh learned execution needs separate owner approval. |
| R3 · Verification | Choose **Exact verification** (“Compute 12 × 14 exactly.”). Verify answer on, arithmetic expression 12*14, output cap 32. Then in **Evidence** ingest source name “Pine observatory memo” and source text “The observatory maintenance code is LARK-72.” Choose **Evidence retrieval**, select that source and leave verification on with 64 output tokens. Prompt “What is the observatory’s maintenance code? Cite the source.” | The exact graph should return 168 at revision 0 and accept after an exact check. For evidence, inspect the selected MiniLM excerpt, claim relation from CPU DeBERTa when available, and final action. Missing or unresolved support can be inconclusive and trigger abstention. Even recorded entailment can end in abstention. Predicted route correctness belongs to the learned candidate route. Calibrated answer confidence is unavailable. |
| R4 · Resources | Select both completed direct runs and the exact or evidence graph under **Resource Analytics**. On **Recorded Evaluation** show 7B dispatch counts across policies. | Read actual wall time, provider load, generation, verifier time and input/output tokens from the recorded execution fields. Read observed availability as displayed. Model loading can be near zero for a warm model. Separate host samples from per-run measurements and both from predicted latency. |
| R5 · Exact correction | Choose **Arithmetic escalation candidate** (“Compute 783 × 176 exactly.”). Use expression 783*176 with **Verify answer** and **Generate arithmetic candidate before exact check** on. Cap output at 64. | Model-first revision 0. An eligible incorrect or unsupported candidate with sufficient budget can trigger revision 1 using SymPy, retaining completed analysis. Exact target 137808. Show the actual verifier and final action. If revision 0 already verifies, show the recorded correction in the Phase 4 report. |
| R5 · Larger model | Enter “Return a single JSON object and no markdown. Give these five fields with string values: museum, exhibit, city, curator, and accession. Use the values Cedar Museum, Glass Birds, Hill City, Noor Lee, and CT-2026-041 respectively.” Enable verification with required JSON fields museum,exhibit,city,curator,accession. Set deadline 120, cap 128 and **Larger-model retry tokens** to 112. | A small-model-first graph has 16 initial tokens. If it fails the supported structural check and the controller admits a retry, revision 1 uses Qwen 7B and retains analysis and prompt. Valid JSON establishes structure. Use the recorded Phase 4 example if no retry occurs or the result remains truncated. |
| R5 · Retrieval retry | Reuse the observatory source. Enter “What is the observatory’s emergency backup code? Cite the source.” Enable verification, select the source, set cap 96 and **Retrieval retry tokens** to 48. | Missing support can admit revision 1. With this one-chunk source the retry can exhaust distinct evidence and abstain. For a recorded successful retrieval of additional evidence, show Phase 4’s COBALT FINCH case, which still abstained. |
| R6 · Frozen comparison | Open **Recorded Evaluation** from the landing page, or /evaluation. Inspect the five primary policies and paired effects. | Read the original held-out comparison and the separate recovery evidence. The accuracy and latency intervals cross zero for capability routing versus fixed 7B. R6 performance acceptance remains open. |

**Live system checks.** Open **Graph Studio** as an execution starts. Watch the journal update, then reload and reopen it from **Execution History** to show durable state. The hosted smoke exercises resume with Last-Event-ID. On a separate **Cancellation practice** run, cancel while active and reopen History to check the terminal state. A run that completed before the click is a completed run.

**Recorded revision evidence.** Open the [Phase 4 report](PHASE_4_REPORT.md). The arithmetic trace advanced from revision 0 to 1 at sequence 19, retained analysis, and verified 99051080/143 with zero residual. The larger-model panel recorded a 16-token truncated first response and a 42-token retry with valid JSON and unverified meaning. The retrieval panel recorded an additional excerpt and entailment for COBALT FINCH, followed by abstention. Show these as earlier development executions.

## Four-minute presentation

| Time | Action | Narration |
| --- | --- | --- |
| 0:00–0:30 | Open Studio Overview and show the registry. If using the fallback, label the source now. | “NeuroRoute routes each request through a bounded graph. It uses Qwen 2.5 at two sizes, SymPy, MiniLM retrieval and CPU DeBERTa.” |
| 0:30–1:15 | Compile and execute Exact verification. Open Graph Studio, Routing Intelligence and Verification Inspector for the same run. | “The compiler selects SymPy for this operation. The journal shows the nodes as they execute. The verifier checks the value 168 exactly.” |
| 1:15–1:50 | Open the rehearsed evidence run and its verification. Show candidate estimates using recorded learned evidence. | “This request retrieves workspace evidence with MiniLM. DeBERTa evaluates the claim against the excerpt. The learned estimator predicts route correctness. Calibrated answer confidence is unavailable.” |
| 1:50–2:35 | In Escalation Timeline show a rehearsed revision or the Phase 4 report. Open Resource Analytics for the rehearsed fixed runs. | “The controller can correct arithmetic, retry structure with a larger model, or retrieve another excerpt. This timeline shows the retained work. Here are actual loading, generation, verification and token measurements.” |
| 2:35–3:35 | Open Recorded Evaluation. Compare the five policies, then show paired intervals and the separate ablation recovery. | “Capability routing scored 19 of 30 versus 18 of 30 for fixed 7B, with lower observed mean latency and zero 7B dispatches. The paired intervals don’t establish superiority. Both verified arms abstained 25 times. The performance acceptance gate remains open.” |
| 3:35–4:00 | Return to Execution History and reopen the exact run. | “The workspace retains the graph and outcome with an owner-scoped event journal that supports resuming from a cursor.” |

## Windows-native and recorded fallback

Prepare the same judge inputs in an authorized isolated local workspace. Use the Windows-native commands in [Deployment](DEPLOYMENT_GUIDE.md#windows-native-startup) and [Public quickstart](PUBLIC_QUICKSTART.md). Run backend and Studio in separate terminals and use the launcher health check from the repository root. Open http://localhost:3000. If the authorized database, providers or judge identity are unavailable, open public Recorded Evaluation or the local copy of the Phase 5A report and show the Phase 4 report alongside it. Label screenshots and earlier runs as recorded. Keep token entry, private paths and owner history out of the recording.

## Public video walkthrough

Begin at [the production landing page](https://neuro-route-orpin.vercel.app) in a fresh browser. Public replay uses genuine recorded development traces and needs no credentials or running inference server.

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
