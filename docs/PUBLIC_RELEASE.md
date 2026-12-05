# Public research snapshot

This snapshot derives from approved NeuroRoute engineering commit `37b5470876a54c9b82bb3df4c83cb44f251ed9cc`. It retains the original repository layout. The private research checkout and its Git history are preserved separately. Publish this snapshot with a new initial commit after review.

## Included evidence

The original Phase 5A aggregate, protocol, accounting and recovery-wave summary are included. The recovery wave remains separate from the primary result. Phase 4 scored CSVs preserve task-level decision and measured resource fields. Public JSONL projections retain scalar fields from selected development and validation outcomes and omit raw responses, telemetry payloads and workspace identifiers. Projections are derived from historical results. They cannot substitute for original inputs in checksum-gated replay. Public CI omits the historical Phase 2C replay test because it requires the original development outcome files.

The training and validation prompts are project-authored and ship together with their grouped split manifest. The completed 30-task held-out split contains authored prompts, fictional source passages and public-fact questions. It is public historical evaluation material. Future evaluation claims require fresh independent test families. Public task records include their authored expected answers. The separate protected scorer inputs and SQLite journals, raw provider responses and live workspace evidence are outside this snapshot. The pilot and development fixtures support local experimentation. See the [dataset card](DATASET_CARD_PHASE_2A.md).

The original Phase 2B and 2C payload manifests remain intact. The Phase 5A `SHA256SUMS` files cover retained public files and differ from the private checkpoint manifests. The protocol and primary and recovery aggregate bytes remain traceable to the approved checkpoint. See the [exact inclusion manifest](../PUBLIC_RELEASE_MANIFEST.json).

## Omitted material

The manifest records every omitted tracked path and the reason. The master build guide PDF awaits redistribution permission. Earlier reports retain its provenance. The private live GitHub Actions runner configuration, credentials, local database, upstream provider weights and CPU NLI model files are outside the export. Public source distributions install their separately licensed dependencies from lockfiles. Container image redistribution requires a separate inventory of bundled notices and license obligations.

Native validation and the reported scientific experiments ran against the original engineering checkout on its documented laptop. The export supports inspection of the application and reported results and setup with separately provisioned services and assets. Full private journal replay and clean-machine reproduction have not been established for this snapshot.
