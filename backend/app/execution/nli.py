"""Local, checksummed and bounded DeBERTa premise-hypothesis inference."""

import asyncio
import json
import sys
from datetime import UTC, datetime
from hashlib import file_digest
from importlib.util import find_spec
from pathlib import Path
from typing import Literal

from pydantic import Field

from backend.app.adapters.contracts import DispatchGate
from backend.app.adapters.local_worker import run_worker
from backend.app.schemas import Contract

MODEL_DIR = Path(".runtime/phase4-nli")
MODEL_ID = "cross-encoder/nli-deberta-v3-xsmall"
MODEL_REVISION = "a150876"
CHECKSUMS = {
    "config.json": "8d9f07bf7ba54a6fc3b1962483056f94c39dcf188db4cf61843e1c88f94b2342",
    "tokenizer.json": "5124ef2ead1a10a717703bc436de7f353da76d6340e4587719b42b1693707964",
    "model_quint8_avx2.onnx": "21b14751a95520953bfcc607ceeb617de7cbeaeb6d60f4c8966716c743985337",
}
Label = Literal["contradiction", "entailment", "neutral"]
WorkerStatus = Literal["initialized", "initialization_failure", "execution_failure"]
_last_observation: tuple[WorkerStatus, datetime] | None = None


class NliReadiness(Contract):
    registered: Literal[True] = True
    available: bool
    status: Literal["available", "unavailable"] | WorkerStatus
    observed_at: datetime | None = None
    numerical_reliability: None = None
    semantic_acceptance: Literal[False] = False


def readiness() -> NliReadiness:
    try:
        available = all((MODEL_DIR / name).is_file() for name in CHECKSUMS) and all(
            find_spec(module) is not None
            for module in ("onnxruntime", "tokenizers", "numpy")
        )
    except OSError:
        available = False
    if not available:
        return NliReadiness(available=False, status="unavailable")
    if _last_observation is None:
        return NliReadiness(available=True, status="available")
    status, observed_at = _last_observation
    return NliReadiness(available=True, status=status, observed_at=observed_at)


def observe(status: WorkerStatus) -> None:
    global _last_observation
    _last_observation = status, datetime.now(UTC)


class Pair(Contract):
    premise: str = Field(min_length=1, max_length=512)
    claim: str = Field(min_length=1, max_length=256)


class Batch(Contract):
    pairs: tuple[Pair, ...] = Field(min_length=1, max_length=4)


class Prediction(Contract):
    label: Label
    score: float = Field(ge=0, le=1)


class BatchResult(Contract):
    predictions: tuple[Prediction, ...] = Field(min_length=1, max_length=4)


class CpuNli:
    def __init__(self) -> None:
        for name, expected in CHECKSUMS.items():
            with (MODEL_DIR / name).open("rb") as source:
                actual = file_digest(source, "sha256").hexdigest()
            if actual != expected:
                raise ValueError("nli_artifact_checksum_mismatch")
        import onnxruntime as ort
        from tokenizers import Tokenizer

        config = json.loads((MODEL_DIR / "config.json").read_text(encoding="utf-8"))
        self.mapping = {
            int(index): label for index, label in config["id2label"].items()
        }
        if (
            set(self.mapping) != {0, 1, 2}
            or set(self.mapping.values()) != {"entailment", "neutral", "contradiction"}
            or {label: index for index, label in self.mapping.items()}
            != config["label2id"]
        ):
            raise ValueError("invalid_nli_label_mapping")
        self.tokenizer = Tokenizer.from_file(str(MODEL_DIR / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=128)
        self.tokenizer.enable_padding()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(MODEL_DIR / "model_quint8_avx2.onnx"),
            sess_options=options,
            providers=["CPUExecutionProvider"],
        )

    def predict(self, batch: Batch) -> BatchResult:
        import numpy as np

        encodings = self.tokenizer.encode_batch(
            [(pair.premise, pair.claim) for pair in batch.pairs]
        )
        if any(row.overflowing for row in encodings):
            raise ValueError("nli_token_limit")
        inputs = {
            name: np.array(
                [getattr(row, attribute) for row in encodings], dtype=np.int64
            )
            for name, attribute in (
                ("input_ids", "ids"),
                ("attention_mask", "attention_mask"),
                ("token_type_ids", "type_ids"),
            )
        }
        logits = self.session.run(
            None, {item.name: inputs[item.name] for item in self.session.get_inputs()}
        )[0]
        if (
            logits.shape != (len(batch.pairs), len(self.mapping))
            or not np.isfinite(logits).all()
        ):
            raise ValueError("invalid_nli_logits")
        weights = np.exp(logits - logits.max(axis=1, keepdims=True))
        scores = weights / weights.sum(axis=1, keepdims=True)
        return BatchResult(
            predictions=tuple(
                Prediction(label=self.mapping[int(index)], score=float(row[index]))
                for row, index in zip(scores, scores.argmax(axis=1), strict=True)
            )
        )


async def check_in_worker(
    batch: Batch, deadline: float, *, before_dispatch: DispatchGate | None = None
) -> BatchResult:
    dispatched = False

    async def dispatch() -> None:
        nonlocal dispatched
        if before_dispatch is not None:
            await before_dispatch()
        dispatched = True

    try:
        async with asyncio.timeout_at(deadline):
            returncode, output = await run_worker(
                "backend.app.execution.nli", batch.model_dump_json().encode(), dispatch
            )
            if returncode == 10:
                observe("initialization_failure")
                raise ValueError("nli_worker_failed")
            try:
                if returncode != 0:
                    raise ValueError("nli_worker_failed")
                result = BatchResult.model_validate_json(output)
                if len(result.predictions) != len(batch.pairs):
                    raise ValueError("nli_prediction_count")
            except ValueError:
                observe("execution_failure")
                raise
    except (TimeoutError, OSError):
        if dispatched:
            observe("execution_failure")
        raise
    observe("initialized")
    return result


if __name__ == "__main__":
    payload = Batch.model_validate_json(sys.stdin.buffer.read(32768))
    try:
        verifier = CpuNli()
    except Exception:  # noqa: BLE001 - process boundary classifies any initializer failure
        sys.exit(10)
    print(verifier.predict(payload).model_dump_json())
