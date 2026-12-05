# NeuroRoute 150 v1 dataset card

`neuroroute-150-v1` contains 150 English-language benchmark tasks for the fixed NeuroRoute components, with 30 families of five tasks. It extends the Phase 1 text, math and passage QA scope. The separate 10-task pilot is outside this manifest.

## Composition

| Category | Tasks | Example skill |
| --- | ---: | --- |
| Arithmetic and numerical reasoning | 15 | Exact products, rational expressions and powers |
| Algebra and symbolic mathematics | 25 | Single-root equations, polynomial evaluation and sequences |
| Logical reasoning | 20 | Ordering, set counts, implication and truth tables |
| Structured data interpretation | 15 | Inventory, time series and filtered aggregates |
| Factual QA | 15 | Solar system, water cycle and SI base units |
| Text classification | 10 | Support intent and weather tag precedence |
| Instruction following | 10 | Ordered extraction and delimiter constraints |
| Evidence-grounded reasoning | 25 | Answering from synthetic policies with cited spans |
| Multi-step reasoning | 15 | Full cartons, totals after fees and cheapest paths |

The easy, medium and difficult design tiers contain 60, 60 and 30 tasks respectively. They reflect author-assigned ordering within families. Some families use the same operation across tiers. Observed difficulty will depend on the route and rubric.

## Sources and answer keys

- Synthetic prompts, documents and policy texts were authored for NeuroRoute. The generator records each family method and per-item seed. The split seed is `20261201`. The texts contain fictional examples and public facts. They include no private records or sensitive personal data.
- Factual tasks use original questions and independently checked answer keys. The recorded source family identifies the relevant authoritative facts. The canonical USGS page is linked here because the initial dataset's water-cycle URL did not resolve during follow-up verification. [NASA Solar System Exploration](https://science.nasa.gov/solar-system/) · [USGS Water Cycle](https://www.usgs.gov/special-topics/water-science-school/water-cycle) · [BIPM SI Base Units](https://www.bipm.org/en/measurement-units/si-base-units)
- Integer arithmetic, fractions, equation construction, sequence indices and structured aggregates use standard-library ground truth. The factual keys and fictional policy keys were authored from their sources. No evaluated model labeled the tasks. No external benchmark records or source media were imported.

## Splits and use

The seed assigns groups within six strata, with three training, one validation and one test family in each stratum. Factual families are distributed one per split. Algebra validation includes an eligible symbolic family. All variants that reuse a template, source page or document stay in its family. SHA-256 covers the task files, individual prompts and task records, and split assignments. Test answer keys reside in a dedicated file for corpus verification and later evaluation. The Phase 2A collector opens the development task file and split assignments. The manifest identifies a 50-task gate with seven training groups and three validation groups. It spans six strata and seven task categories. Arithmetic-only and structured-interpretation families are outside this gate. The selected tasks include algebra and multi-step numerical word problems.

There are 90 training, 30 validation and 30 held-out test tasks. Category coverage differs by split because each of the two smaller splits contains six entire families. In particular, both classification families are assigned to training. Samples from the same family share structure. The effective independent sample size for generalization is smaller than the number of tasks.

## Eligibility and scoring

Both fixed Qwen routes are eligible for every selected task. A task must carry an authored, typed bounded math operation to be eligible for SymPy. The symbolic input is part of the task specification and available before execution. General word problems and evidence prompts have no symbolic payload. A missing eligible output has no binary correctness label, and an ineligible route has no run or failure label.

`phase2a-rubric-v1` scores an answer in isolation. Numeric equality uses rational arithmetic and requires a bare number or fraction. Evidence requires the normalized answer and exactly the supporting citation IDs in the requested order. Instruction-following answers preserve the required spelling, delimiters and case. Other short answers use Unicode, case and whitespace normalization with boundary punctuation removed. These constrained rubrics can mark an otherwise correct explanation or unsupported answer incorrect.

Any future pre-execution features must derive from permitted request fields and pre-dispatch environment signals. Keys, responses, scoring, verifier signals and execution telemetry are reserved for their appropriate scoring or training targets. The grouped execution data characterize predominantly warm throughput. Mixed-residency latency needs separately conditioned measurements. The held-out outcomes remain reserved for a later approved evaluation.
