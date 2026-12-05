# Phase 4 verification architecture

Graph clients can opt in with `verify_answer: true`. The default graph and route selection retain their Phase 3 behavior. Clients can also request `generate_arithmetic_candidate: true` with one explicitly typed arithmetic expression. That option asks the capability-selected model for an exact numeric candidate.

| Verifier | Applicable input | Evidence and limits |
| --- | --- | --- |
| Arithmetic residual v1 | A bounded arithmetic expression and integer-expression answer, each at most 160 characters | The isolated SymPy worker evaluates their difference. Zero verifies equivalence. The worker permits bounded rational arithmetic and bounded integer powers. It does not handle decimal literals, units, arbitrary equations, or generated code. Candidate checks compare a model answer against independent deterministic computation. Checks on symbolic outputs share the original engine and can detect output inconsistency, with correlated implementation risk. |
| Citation provenance v1 | Citations and selected evidence from the owner-scoped retrieval graph | Checks document and chunk identity, source metadata and stored content digest. A valid citation leads to an inconclusive claim-support finding. |
| Required JSON fields v1 | Text-only output with a caller-supplied list of up to eight top-level fields | Rejects malformed or non-object JSON, nonfinite numbers, duplicate keys and missing fields. Valid structure leaves meaning inconclusive. |
| Unsupported answer handling v1 | Other answer contracts | Marks empty output invalid and unhandled output unsupported. |

Findings distinguish verified, contradicted, invalid, unsupported, inconclusive, not applicable and execution failure. Deadline failures carry an execution-failure reason. Unsupported syntax is neither rejected as false nor accepted as correct.

Verification events use the established graph event cursor and the same owner transaction and forced RLS. The final event records verification, the policy decision and any accepted output. An interrupted verifier is classified as an execution failure, and a completed verifier is restored from its journal record. No new tables or grants are required by these changes.

## NLI candidate assessment

The Apache-2.0 cross-encoder publishes an AVX2 QUInt8 ONNX export of approximately 87.4 MB. The publisher's configuration defines contradiction at index 0, entailment at index 1 and neutral at index 2. Model size is a download figure. See the [model card](https://huggingface.co/cross-encoder/nli-deberta-v3-xsmall), [configuration](https://huggingface.co/cross-encoder/nli-deberta-v3-xsmall/blob/main/config.json) and [published ONNX checksum](https://huggingface.co/cross-encoder/nli-deberta-v3-xsmall/blob/main/onnx/model_quint8_avx2.onnx).

The pinned model runs in a CPU-only subprocess. Each call verifies the model, tokenizer and config digests. One verifier runs at a time per executor. Claims are bounded to four sentence spans, with at most 256 characters per span and 128 tokens per NLI pair. Evidence comes from the same 200-character excerpt sent to the generator. Quoted text must occur in that excerpt. The journal stores claim spans, chunk references and categorical model scores. The scores describe premise–claim relations. The serving policy still abstains on semantic entailment because the development evidence has no calibrated acceptance rule.

Install the optional runtime with the locked dependencies. The files in the ignored runtime directory must match the hashes in the [CPU probe artifact](../artifacts/phase4/v1/nli-cpu-probe.json).

```powershell
uv sync --locked --extra nli
$nliDirectory = '.runtime/phase4-nli'
New-Item -ItemType Directory -Force -Path $nliDirectory | Out-Null
$nliOrigin = 'https://huggingface.co/cross-encoder/nli-deberta-v3-xsmall/resolve/a150876'
foreach ($artifact in @('config.json', 'tokenizer.json', 'onnx/model_quint8_avx2.onnx')) {
    $target = Join-Path $nliDirectory (Split-Path -Leaf $artifact)
    curl.exe --fail --silent --location --output $target "$nliOrigin/$artifact"
    if ($LASTEXITCODE) { throw "NLI artifact download failed: $artifact" }
}
uv run --locked --extra nli python -m ml.evaluate.phase4_nli_probe
```

## Continuation evidence

The mathematical graph verifier now recognizes whole-answer exact integer and rational formatting. It preserves the exact value and rejects ambiguous prose, units and approximate qualifiers from the numeric grammar. Strict JSON validity, semantic evidence findings and arithmetic correctness retain their existing distinctions. The [synthetic NLI threshold evaluation](../artifacts/phase4/v2/nli-threshold-analysis.json) did not establish a serving threshold.

## Phase 4 restoration and evaluation

The live recovery protocol reproduced all six restart boundaries, including a real gated backend interruption and five deterministic PostgreSQL cases. Uncertain external work is fenced from redispatch. [Recovery evidence](../artifacts/phase4/recovery-v1/passed-summary.json)
