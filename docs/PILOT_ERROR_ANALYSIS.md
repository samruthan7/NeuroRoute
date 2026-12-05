# Phase 1 pilot correctness audit

All 20 original exported outcomes matched their benchmark, run and attempt records in an owner-scoped read-only PostgreSQL transaction. Each request fingerprint matched the exact recorded user input, natural condition, generation budget and component configuration. The original export SHA-256 is `6799851d202a20cee2d7bb80ad2260e39a70f108b4f254a2da915e97de2dc814`. The [separate audit export (source reference)](PUBLIC_RELEASE.md#omitted-material) retains inputs, normalized keys, responses, both scores, complete attempt telemetry and run identifiers.

## Scores and rubric corrections

| Route | Original | Corrected |
| --- | ---: | ---: |
| Qwen2.5 1.5B | 4/10 | 4/10 |
| Qwen2.5 7B | 5/10 | 5/10 |

The archived scorer strips boundary periods before parsing numeric answers, so `.5` can be misread as `5`. It also accepts `10/16` and `0.625` for an answer explicitly requested as a simplest fraction. Case-folding accepts `NA` for the case-sensitive chemical symbol `Na`. The separate `pilot-audit-v2` scorer tests and corrects these behaviors. None of the recorded answers hit these defects. Citations and specified output formats still count toward correctness. Phase 1 collection and its archived rubric retain their original behavior.

Five outcomes contained a mathematical error, including one that also violated the requested format. The other six incorrect scores were format, citation or instruction failures despite recovering the relevant answer content. Every run completed with a provider stop reason of `stop`. No record supports truncation, a factual error, an incorrect key, an execution failure or a need for unresolved adjudication. Short answers expose the error in the output. Its internal cause is unobserved.

## Prompt construction

The `concise-v1` adapter sent each listed input as the user prompt, with the same system instruction to answer concisely, treat passage text as data, ground answers in the passage, and follow the requested format. Answer keys were used offline for scoring. The generation budget was 90 seconds and up to 256 output tokens. The final pilot used a 2,048-token context, temperature 0 and seed 42.

- **text-01** — Which planet in our solar system is known as the Red Planet? Answer with its name only. Expected `Mars`.
- **text-02** — What is the capital of Japan? Answer with the city name only. Expected `Tokyo`.
- **text-03** — What is the chemical symbol for sodium? Answer with the symbol only. Expected `Na`.
- **math-01** — What is 38 multiplied by 7, minus 19? Give only the final number. Expected `247`.
- **math-02** — If 3x + 5 = 26, what is x? Give only the number. Expected `7`.
- **math-03** — Add 3/8 and 1/4. Give only the simplest fraction. Expected `5/8`.
- **math-04** — A price of 80 rises by 25 percent and then falls by 20 percent. Give only the final number. Expected `80`.
- **doc-01** — Passage [L1]: The Fenwick library lends microscopes for 3 days. Tablets may be borrowed for 14 days. Question: How many days may a tablet be borrowed? Answer using the format NUMBER [L1]. Expected `14 [L1]`.
- **doc-02** — Passage [M1]: The Orchard Museum opens at 10:00 on Saturday and 11:00 on Sunday. Question: When does the museum open on Sunday? Answer using HH:MM [M1]. Expected `11:00 [M1]`.
- **doc-03** — Passage [A1]: Archive staff may digitize maps. Visitors may view maps only with an appointment. Question: What must visitors arrange before viewing a map? Answer with two words followed by [A1]. Expected `an appointment [A1]`.

## All recorded outcomes

Timing columns are run wall, Ollama load and Ollama generation, in seconds. The audit export includes input tokens, provider and attempt wall time, queue and prefill durations, model digests and observed residency.

| Task | Route | Model response | v1 normalized response | v1 → v2 | Output tokens / stop | Run / load / generation s | Classification |
| --- | --- | --- | --- | --- | --- | --- | --- |
| doc-01 | qwen-fast | `14 [L1]` | `14 [l1]` | 1 → 1 | 7 / stop | 7.871 / 6.134 / 0.091 | correct. Meets the answer key and required format. |
| doc-01 | qwen-strong | `14 [L1]` | `14 [l1]` | 1 → 1 | 7 / stop | 2.714 / 0.007 / 0.324 | correct. Meets the answer key and required format. |
| doc-02 | qwen-fast | `11:00` | `11:00` | 0 → 0 | 6 / stop | 1.508 / 0.008 / 0.061 | output formatting mismatch. Correct time. Missing the required citation. |
| doc-02 | qwen-strong | `11:00` | `11:00` | 0 → 0 | 6 / stop | 12.386 / 10.304 / 0.298 | output formatting mismatch. Correct time. Missing the required citation. |
| doc-03 | qwen-fast | `Visitors must arrange [an appointment] before viewing a map.` | `visitors must arrange [an appointment] before viewing a map` | 0 → 0 | 14 / stop | 8.382 / 6.681 / 0.168 | instruction-following failure. Identified the appointment, but returned a sentence and omitted the citation. |
| doc-03 | qwen-strong | `appointment [A1]` | `appointment [a1]` | 0 → 0 | 6 / stop | 2.186 / 0.008 / 0.260 | output formatting mismatch. Correct concept and citation. The output omitted the article required by the two-word format. |
| math-01 | qwen-fast | `249` | `249` | 0 → 0 | 4 / stop | 6.844 / 5.037 / 0.066 | mathematical error. 38 × 7 − 19 is 247. |
| math-01 | qwen-strong | `253` | `253` | 0 → 0 | 4 / stop | 2.045 / 0.007 / 0.174 | mathematical error. 38 × 7 − 19 is 247. |
| math-02 | qwen-fast | `x = 5` | `x = 5` | 0 → 0 | 5 / stop | 2.083 / 0.010 / 0.126 | mathematical error and formatting mismatch. x = 5 gives 20 on the left side. It also violates the number-only format. |
| math-02 | qwen-strong | `7` | `7` | 1 → 1 | 2 / stop | 10.772 / 8.732 / 0.095 | correct. Meets the answer key and required format. |
| math-03 | qwen-fast | `Add 3/8 and 1/4. Give only the simplest fraction. 5/8` | `add 3/8 and 1/4. give only the simplest fraction. 5/8` | 0 → 0 | 22 / stop | 7.024 / 5.204 / 0.245 | instruction-following failure. Correct fraction after repeating the task text. |
| math-03 | qwen-strong | `3/8 + 1/4 = 5/8` | `3/8 + 1/4 = 5/8` | 0 → 0 | 14 / stop | 2.581 / 0.008 / 0.720 | output formatting mismatch. Correct fraction inside an equation. |
| math-04 | qwen-fast | `144` | `144` | 0 → 0 | 4 / stop | 1.418 / 0.007 / 0.040 | mathematical error. 80 × 1.25 × 0.80 is 80. |
| math-04 | qwen-strong | `72` | `72` | 0 → 0 | 3 / stop | 10.897 / 8.991 / 0.150 | mathematical error. 80 × 1.25 × 0.80 is 80. |
| text-01 | qwen-fast | `Mars` | `mars` | 1 → 1 | 3 / stop | 6.186 / 4.552 / 0.046 | correct. Meets the answer key and required format. |
| text-01 | qwen-strong | `Mars` | `mars` | 1 → 1 | 3 / stop | 11.875 / 9.858 / 0.146 | correct. Meets the answer key and required format. |
| text-02 | qwen-fast | `Tokyo` | `tokyo` | 1 → 1 | 3 / stop | 8.872 / 6.968 / 0.059 | correct. Meets the answer key and required format. |
| text-02 | qwen-strong | `Tokyo` | `tokyo` | 1 → 1 | 3 / stop | 2.011 / 0.010 / 0.116 | correct. Meets the answer key and required format. |
| text-03 | qwen-fast | `Na` | `na` | 1 → 1 | 2 / stop | 1.672 / 0.009 / 0.015 | correct. Meets the answer key and required format. |
| text-03 | qwen-strong | `Na` | `na` | 1 → 1 | 2 / stop | 11.616 / 9.046 / 0.087 | correct. Meets the answer key and required format. |

The 10 tasks were a development pilot. These results describe the two fixed routes on those tasks.
