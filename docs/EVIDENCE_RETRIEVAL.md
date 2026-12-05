# Evidence retrieval

The authenticated evidence endpoint accepts a bounded text payload suitable for plain text, Markdown and serialized JSON. It creates up to six chunks of 512 characters and calls the shared MiniLM adapter. Each stored chunk has a UUID, ordinal, content digest, embedding model metadata and a 384-dimensional vector. The migration defines forced owner RLS and composite owner references.

Retrieval uses exact pgvector cosine distance within the caller's chosen document. At most three rows are returned, and the prompt uses an excerpt of the first result. Citation metadata points to the source chunk used for the prompt. The model sees quoted evidence as data and citations do not certify answer correctness. The Phase 3 report records the live migration, embedding, retrieval and isolation evidence.
