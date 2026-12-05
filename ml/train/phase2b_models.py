"""Bounded sklearn candidates, grouped cross-validation and fold-local transforms."""

from typing import Any

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, ClassifierMixin, RegressorMixin
from sklearn.compose import ColumnTransformer
from sklearn.decomposition import PCA
from sklearn.ensemble import (
    GradientBoostingClassifier,
    GradientBoostingRegressor,
    RandomForestClassifier,
    RandomForestRegressor,
)
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import log_loss, mean_absolute_error
from sklearn.model_selection import GridSearchCV, GroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from ml.train.phase2b_features import EMBEDDING, LEXICAL, ROUTE, STATE

SEED = 42
FOLDS = 4
VARIANTS = ("lexical", "semantic", "combined")
DIMENSIONS = (2, 4)


class RoutePrior(ClassifierMixin, BaseEstimator):
    def fit(self, X: pd.DataFrame, y: pd.Series) -> "RoutePrior":
        data = X.assign(correct=np.asarray(y))
        totals = data.groupby("route")["correct"].agg(["sum", "count"])
        self.priors_ = ((totals["sum"] + 1) / (totals["count"] + 2)).to_dict()
        self.fallback_ = (float(y.sum()) + 1) / (len(y) + 2)
        self.classes_ = np.array([0, 1])
        return self

    def predict_proba(self, X: pd.DataFrame) -> np.ndarray:
        positive = X["route"].map(self.priors_).fillna(self.fallback_).to_numpy()
        return np.column_stack((1 - positive, positive))

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        return (self.predict_proba(X)[:, 1] >= 0.5).astype(int)


class ResidencyMedian(RegressorMixin, BaseEstimator):
    def fit(self, X: pd.DataFrame, y: pd.Series) -> "ResidencyMedian":
        data = X.assign(wall_ms=np.asarray(y))
        self.conditions_ = (
            data.groupby(["route", "residency"])["wall_ms"].median().to_dict()
        )
        self.routes_ = data.groupby("route")["wall_ms"].median().to_dict()
        self.fallback_ = float(y.median())
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        return np.array(
            [
                self.conditions_.get(
                    (route, state), self.routes_.get(route, self.fallback_)
                )
                for route, state in zip(X["route"], X["residency"], strict=True)
            ]
        )


def columns(task: str, variant: str) -> list[str]:
    names = ["route", *ROUTE]
    if task == "latency":
        names += ["residency", *STATE]
    if variant in {"lexical", "combined"}:
        names += list(LEXICAL)
    if variant in {"semantic", "combined"}:
        names += list(EMBEDDING)
    return names


def preprocess(task: str, variant: str) -> ColumnTransformer:
    categories = ["route", "residency"] if task == "latency" else ["route"]
    numbers = [
        c for c in columns(task, variant) if c not in categories and c not in EMBEDDING
    ]
    blocks = [
        (
            "categorical",
            OneHotEncoder(handle_unknown="ignore", sparse_output=False),
            categories,
        ),
        (
            "numeric",
            Pipeline(
                [
                    (
                        "imputer",
                        SimpleImputer(
                            strategy="median",
                            keep_empty_features=True,
                            add_indicator=True,
                        ),
                    ),
                    ("scale", StandardScaler()),
                ]
            ),
            numbers,
        ),
    ]
    if variant in {"semantic", "combined"}:
        blocks.append(("semantic", PCA(svd_solver="full"), list(EMBEDDING)))
    return ColumnTransformer(blocks, verbose_feature_names_out=True)


def candidates(task: str) -> dict[str, tuple[Any, dict[str, list]]]:
    if task == "correctness":
        return {
            "logistic": (
                LogisticRegression(
                    solver="liblinear", max_iter=2000, random_state=SEED
                ),
                {"C": [0.1, 1.0], "class_weight": [None, "balanced"]},
            ),
            "random_forest": (
                RandomForestClassifier(
                    n_estimators=80, min_samples_leaf=5, random_state=SEED, n_jobs=1
                ),
                {"max_depth": [2, 4], "class_weight": [None, "balanced"]},
            ),
            "gradient_boosting": (
                GradientBoostingClassifier(
                    n_estimators=50, learning_rate=0.05, random_state=SEED
                ),
                {"max_depth": [1, 2]},
            ),
        }
    return {
        "ridge": (Ridge(), {"alpha": [1.0, 10.0, 100.0]}),
        "random_forest": (
            RandomForestRegressor(
                n_estimators=80, min_samples_leaf=5, random_state=SEED, n_jobs=1
            ),
            {"max_depth": [2, 4]},
        ),
        "gradient_boosting": (
            GradientBoostingRegressor(
                n_estimators=50, learning_rate=0.05, random_state=SEED
            ),
            {"max_depth": [1, 2]},
        ),
    }


def grouped_folds(data: pd.DataFrame) -> list[tuple[np.ndarray, np.ndarray]]:
    if data["split"].nunique() != 1 or data["split"].iloc[0] != "train":
        raise ValueError("Only training rows may define CV folds")
    return list(GroupKFold(n_splits=FOLDS).split(data, groups=data["group"]))


def prediction(model: Any, values: pd.DataFrame, task: str) -> np.ndarray:
    if task == "correctness":
        return np.asarray(model.predict_proba(values)[:, 1])
    return np.maximum(np.asarray(model.predict(values)), 0.0)


def loss(y: pd.Series, predicted: np.ndarray, task: str) -> float:
    if task == "correctness":
        return float(log_loss(y, predicted, labels=[0, 1]))
    return float(mean_absolute_error(y, predicted))


def latency_scorer(model: Any, X: pd.DataFrame, y: pd.Series) -> float:
    return -loss(y, prediction(model, X, "latency"), "latency")


def fit_candidates(
    data: pd.DataFrame, task: str
) -> tuple[dict[str, Any], list[dict], list[dict]]:
    target = "correct" if task == "correctness" else "wall_ms"
    folds = grouped_folds(data)
    fold_manifest = [
        {
            "fit_groups": sorted(set(data.iloc[train]["group"])),
            "score_groups": sorted(set(data.iloc[test]["group"])),
            "fit_rows": len(train),
            "score_rows": len(test),
        }
        for train, test in folds
    ]
    variant_names = VARIANTS if task == "correctness" else ("lexical",)
    baseline = RoutePrior if task == "correctness" else ResidencyMedian
    models: dict[str, Any] = {"baseline": baseline().fit(data, data[target])}
    cv_rows = [
        {
            "candidate": "baseline",
            "fold_loss": [
                loss(
                    data.iloc[test][target],
                    prediction(
                        baseline().fit(data.iloc[train], data.iloc[train][target]),
                        data.iloc[test],
                        task,
                    ),
                    task,
                )
                for train, test in folds
            ],
            "parameters": {},
        }
    ]
    cv_rows[0]["mean_loss"] = float(np.mean(cv_rows[0]["fold_loss"]))
    for variant in variant_names:
        names = columns(task, variant)
        X, y = data[names], data[target]
        min_groups = min(data.iloc[train]["group"].nunique() for train, _ in folds)
        for algorithm, (estimator, params) in candidates(task).items():
            key = f"{variant}/{algorithm}"
            grid = {f"model__{name}": choices for name, choices in params.items()}
            if variant != "lexical":
                grid["features__semantic__n_components"] = [
                    n for n in DIMENSIONS if n < min_groups
                ]
            search = GridSearchCV(
                Pipeline(
                    [("features", preprocess(task, variant)), ("model", estimator)]
                ),
                grid,
                cv=folds,
                n_jobs=1,
                error_score="raise",
                return_train_score=False,
                scoring="neg_log_loss" if task == "correctness" else latency_scorer,
            )
            search.fit(X, y)
            models[key] = search.best_estimator_
            for index, parameters in enumerate(search.cv_results_["params"]):
                cv_rows.append(
                    {
                        "candidate": key,
                        "parameters": parameters,
                        "fold_loss": [
                            -float(search.cv_results_[f"split{i}_test_score"][index])
                            for i in range(FOLDS)
                        ],
                        "mean_loss": -float(
                            search.cv_results_["mean_test_score"][index]
                        ),
                        "selected_in_cv": index == search.best_index_,
                    }
                )
    return models, cv_rows, fold_manifest
