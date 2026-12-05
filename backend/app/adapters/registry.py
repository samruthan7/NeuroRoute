from functools import partial

from backend.app.adapters.contracts import Component, Registry
from backend.app.adapters.ollama import Ollama
from backend.app.adapters.symbolic import Symbolic
from backend.app.schemas import (
    EmbeddingInput,
    EmbeddingOutput,
    GenerationInput,
    GenerationOutput,
    SymbolicInput,
    SymbolicOutput,
)


def create_registry(ollama: Ollama) -> Registry:
    settings = ollama.settings
    return Registry(
        [
            Component(
                "qwen-fast",
                "ollama",
                "generation",
                GenerationInput,
                GenerationOutput,
                partial(ollama.execute, model=settings.ollama_fast_model),
                settings.ollama_fast_model,
            ),
            Component(
                "qwen-strong",
                "ollama",
                "generation",
                GenerationInput,
                GenerationOutput,
                partial(ollama.execute, model=settings.ollama_strong_model),
                settings.ollama_strong_model,
            ),
            Component(
                "minilm",
                "ollama",
                "embedding",
                EmbeddingInput,
                EmbeddingOutput,
                partial(ollama.execute, model=settings.ollama_embedding_model),
                settings.ollama_embedding_model,
            ),
            Component(
                "symbolic",
                "isolated_cpu",
                "bounded algebra",
                SymbolicInput,
                SymbolicOutput,
                Symbolic().execute,
            ),
        ]
    )
