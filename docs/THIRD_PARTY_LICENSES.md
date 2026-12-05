# Third-party licensing and redistribution

The root LICENSE applies to original NeuroRoute project code. Third-party materials retain their upstream licenses, copyright notices and attribution requirements.

## Software

The native setup installs dependencies from the pinned `uv.lock` and `frontend/package-lock.json`. The lockfiles establish version scope. License texts and notices shipped in the exact wheels and npm packages govern redistribution.

| Components | License families and obligations |
| --- | --- |
| FastAPI, Uvicorn, Pydantic Settings, HTTPX, Next.js and React | BSD-3-Clause or MIT. Preserve applicable copyright, permission and disclaimer text. BSD-3-Clause also limits endorsement. |
| SymPy, NumPy, pandas, scikit-learn, joblib and threadpoolctl | BSD-3-Clause. Preserve their respective notices and inspect bundled numerical libraries for additional terms. |
| ONNX Runtime and Tokenizers | MIT and Apache-2.0, respectively. Include the applicable license and bundled third-party notices. |
| Alembic and Psycopg | MIT and LGPL-3.0-only, respectively. For redistribution of Psycopg and its binary wheel, preserve notices and license texts and verify the applicable corresponding-source and relinking or replacement obligations, including the libraries bundled in the wheel. |
| Frontend transitive packages, bundled assets, build tools and base images | Review the exact delivered files, including standalone Next.js output, fonts, browser packages if shipped, Python and Node base image layers, and bundled native libraries. Include each applicable license, attribution, notice and source disclosure in the distribution. |

For Apache-2.0 components, preserve relevant upstream copyright, patent, trademark and attribution notices, include the license text, carry forward applicable upstream NOTICE content, and prominently identify modified upstream files. The public export and image-specific inventory remain pending. The table identifies major obligations for the native release dependencies.

## Model assets

| Asset | Upstream terms and release handling |
| --- | --- |
| Qwen2.5 1.5B and 7B | The registered Ollama tags list Apache-2.0. Preserve Qwen attribution and the license and notice materials for the exact quantized package if redistributed. [1.5B package](https://ollama.com/library/qwen2.5:1.5b) · [7B package](https://ollama.com/library/qwen2.5:7b) |
| all-MiniLM-L6-v2 | The registered Ollama tag lists Apache-2.0. Preserve upstream attribution, license and any notices for the exact artifact. [Ollama package](https://ollama.com/library/all-minilm:l6-v2) |
| CPU NLI | The `cross-encoder/nli-deberta-v3-xsmall` model card declares Apache-2.0. Preserve model-card provenance, including its base model and SNLI and MultiNLI training attribution. Verify license and notices for the pinned revision and its ONNX conversion before redistributing. [Model card](https://huggingface.co/cross-encoder/nli-deberta-v3-xsmall) |
| Learned routing payloads | Preserve manifests, provenance and associated notices. Review training data, dependencies and each payload in the public export before approving redistribution. |

Native provisioning uses separately obtained Ollama and NLI artifacts. License terms for weights, training corpora and inference runtimes apply independently.

## Datasets and evidence

The NeuroRoute-150 dataset card documents project-authored synthetic prompts, policies and documents, and records the frozen split and ground-truth sources. Keep held-out inputs, keys, private scoring records and task-level research journals in the private research checkout. Review any upstream factual sources, reproduced materials, benchmark summaries, screenshots and submission assets individually before export. SNLI and MultiNLI are upstream training provenance. Any future distribution of their records requires a separate review of their source-level terms and attribution. [NeuroRoute dataset card](DATASET_CARD_PHASE_2A.md)

The public source snapshot includes the locally trained Phase 2B and Phase 2C estimators and their original checksum manifests. Its training inputs are project-authored. It includes no installed wheels, node_modules, upstream model weights or container images. Retain the [scikit-learn 1.6.1 BSD notice](licenses/scikit-learn-1.6.1.txt) with the serialized estimator distribution.
