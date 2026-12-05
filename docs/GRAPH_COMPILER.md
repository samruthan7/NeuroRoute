# Graph compiler

Clients supply text and structured task metadata. The compiler uses this metadata and the existing capability router for Qwen selection. Compilation can probe runtime state and never dispatches graph nodes.

| Family | Outline |
| --- | --- |
| Symbolic | Analysis → symbolic → format |
| Language | Analysis → route pass-through → selected Qwen → format |
| Assisted | Analysis → symbolic → explanation prompt → selected Qwen → format, with a direct exact-result binding to format |
| Evidence | Analysis → MiniLM → vector retrieval → evidence prompt → selected Qwen → citation assembly, with direct question and provenance bindings |
| Parallel | Analysis → two independent symbolic calculations → aggregation |

Clients provide structured calculations explicitly. The prototype does not infer a symbolic expression from unrestricted natural language. Exact symbolic output is prepended to the assisted response.
