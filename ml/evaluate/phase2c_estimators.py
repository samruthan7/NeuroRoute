"""Grouped calibration and component latency estimators for Phase 2C."""

import itertools

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss

from ml.train.phase2b_models import grouped_folds, prediction

BINS = (0, 0.25, 0.5, 0.75, 1)


def logits(probabilities):
    p = np.clip(np.asarray(probabilities), 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p)).reshape(-1, 1)


def sigmoid(probabilities, labels):
    if len(labels) < 20 or min(np.bincount(labels, minlength=2)) < 5:
        return None
    return LogisticRegression(C=1, solver="lbfgs").fit(logits(probabilities), labels)


def oof(model, frame):
    if set(frame.split) != {"train"}:
        raise ValueError("Calibration accepts training groups only")
    if frame.group.nunique() < 4 or frame.correct.nunique() < 2:
        return None
    result = np.full(len(frame), np.nan)
    assignments = []
    for fit, score in grouped_folds(frame):
        inside, outside = frame.iloc[fit], frame.iloc[score]
        if inside.correct.nunique() < 2:
            return None
        fitted = clone(model).fit(inside, inside.correct)
        result[score] = prediction(fitted, outside, "correctness")
        assignments.append((fit, score))
    return result, assignments


def calibration(model, train):
    crossfit = oof(model, train)
    if crossfit is None:
        raise ValueError("Insufficient grouped training evidence")
    raw, assignments = crossfit
    nested = np.full(len(train), np.nan)
    folds = np.full(len(train), -1)
    for fold, (fit, score) in enumerate(assignments):
        folds[score] = fold
        inner = train.iloc[fit]
        inner_result = oof(model, inner)
        calibrator = sigmoid(inner_result[0], inner.correct) if inner_result else None
        if calibrator is not None:
            nested[score] = calibrator.predict_proba(logits(raw[score]))[:, 1]
    return sigmoid(raw, train.correct), raw, nested, folds


def scores(labels, probabilities):
    y, p = np.asarray(labels), np.asarray(probabilities)
    bins = []
    ece = 0.0
    for low, high in itertools.pairwise(BINS):
        mask = (p >= low) & ((p < high) if high < 1 else (p <= high))
        n = int(mask.sum())
        mean, actual = (
            (float(p[mask].mean()), float(y[mask].mean())) if n else (None, None)
        )
        if n:
            ece += n / len(y) * abs(mean - actual)
        bins.append(
            {
                "low": low,
                "high": high,
                "n": n,
                "mean_probability": mean,
                "fraction_positive": actual,
            }
        )
    return {
        "n": len(y),
        "positive": int(y.sum()),
        "negative": int(len(y) - y.sum()),
        "brier": float(brier_score_loss(y, p)),
        "log_loss": float(log_loss(y, p, labels=[0, 1])),
        "ece": ece,
        "bins": bins,
        "probability_quantiles": np.quantile(p, [0, 0.25, 0.5, 0.75, 1]).tolist(),
    }


class Latency:
    """Completed-call estimates. Queue replaces, rather than adds to, the embedded queue baseline."""

    def __init__(self, model, warm, cells, methods=None):
        self.model = model
        self.warm = warm
        self.cells = cells
        self.methods = methods or {}

    @classmethod
    def fit(cls, model, train):
        components = train.dropna(subset=["queue_ms", "load_ms"]).copy()
        components["remaining"] = (
            components.wall_ms - components.load_ms - components.queue_ms
        ).clip(lower=0)
        warm = components[components.condition == "warm"]
        warm_model = clone(model).fit(warm, warm.remaining)
        cells = {}
        for route, route_rows in train.groupby("route"):
            parts = components[components.route == route]
            medians = route_rows.groupby("condition").wall_ms.median()
            loads = parts.groupby("condition").load_ms.median()
            for condition in ("warm", "cold", "peer-switch", "other-switch", "unknown"):
                exact = route_rows[route_rows.condition == condition]
                matches = parts[parts.condition == condition]
                supported = condition != "unknown"
                sample = exact if len(exact) >= 5 and supported else route_rows
                cells[f"{route}/{condition}"] = {
                    "count": len(exact),
                    "wall_ms": float(
                        exact.wall_ms.median()
                        if len(exact) >= 3 and supported
                        else medians.max()
                    ),
                    "load_ms": float(
                        matches.load_ms.median()
                        if len(matches) >= 3 and supported
                        else loads.max()
                    ),
                    "queue_ms": float(
                        (matches if len(matches) else parts).queue_ms.median()
                    ),
                    "historical_max_ms": float(sample.wall_ms.max()),
                }
        return cls(model, warm_model, cells)

    def predict(self, row, queue=None):
        cell = self.cells[f"{row['route']}/{row['condition']}"]
        learned = float(prediction(self.model, pd.DataFrame([row]), "latency")[0])
        pure_warm = float(
            prediction(
                self.warm, pd.DataFrame([{**row, "residency": "warm"}]), "latency"
            )[0]
        )
        embedded_queue = cell["queue_ms"]
        shift = max(0.0, queue - embedded_queue) if queue is not None else 0.0
        return {
            "learned": learned + shift,
            "empirical": cell["wall_ms"] + shift,
            "hybrid": pure_warm
            + cell["load_ms"]
            + (queue if queue is not None else embedded_queue),
        }

    def selected(self, row, predictions, queue=None):
        key = f"{row['route']}/{row['condition']}"
        method = self.methods.get(key, "empirical")
        # Historical completed-call envelope with current queue guard.
        return method, max(
            predictions[method], self.cells[key]["historical_max_ms"] + (queue or 0)
        )
