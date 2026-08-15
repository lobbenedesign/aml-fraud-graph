"""Precision/recall of the hybrid scorer against a rules-only baseline —
the comparison that justifies adding a model at all (docs/adr/0003).

A random account-level split, not out-of-time: unlike `credit-risk-mlops`'s
backtest, there is no meaningful "before/after" for this synthetic network
(every account exists within the same generated snapshot), so the split
that matters here is by account, ensuring the model is evaluated on
accounts it never trained on, not on time it never saw.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from amlgraph.models import AccountFeatures
from amlgraph.scoring.model import AnomalyModel
from amlgraph.scoring.rules import rule_score

DEFAULT_THRESHOLD = 0.5


@dataclass(frozen=True, slots=True)
class ScoringEvalResult:
    threshold: float
    n_test: int
    n_positive: int
    baseline_precision: float
    baseline_recall: float
    hybrid_precision: float
    hybrid_recall: float


def _precision_recall(predicted_positive: list[bool], actual_positive: list[bool]) -> tuple[float, float]:
    tp = sum(1 for p, a in zip(predicted_positive, actual_positive, strict=True) if p and a)
    fp = sum(1 for p, a in zip(predicted_positive, actual_positive, strict=True) if p and not a)
    fn = sum(1 for p, a in zip(predicted_positive, actual_positive, strict=True) if not p and a)

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    return precision, recall


def evaluate_scoring(
    features_list: list[AccountFeatures],
    labels: list[int],
    test_fraction: float = 0.3,
    seed: int = 42,
    threshold: float = DEFAULT_THRESHOLD,
) -> ScoringEvalResult:
    if len(features_list) != len(labels):
        raise ValueError("features_list and labels must be the same length")

    rng = np.random.default_rng(seed)
    indices = np.arange(len(features_list))
    rng.shuffle(indices)
    split_point = int(len(indices) * (1 - test_fraction))
    train_idx, test_idx = indices[:split_point], indices[split_point:]

    train_features = [features_list[i] for i in train_idx]
    train_labels = [labels[i] for i in train_idx]
    test_features = [features_list[i] for i in test_idx]
    test_labels = [labels[i] for i in test_idx]

    model = AnomalyModel().fit(train_features, train_labels)

    baseline_scores = [rule_score(f)[0] for f in test_features]
    hybrid_model_scores = model.predict_proba(test_features)
    hybrid_scores = [
        0.4 * r + 0.6 * m for r, m in zip(baseline_scores, hybrid_model_scores, strict=True)
    ]

    actual_positive = [bool(label) for label in test_labels]
    baseline_predicted = [s >= threshold for s in baseline_scores]
    hybrid_predicted = [s >= threshold for s in hybrid_scores]

    baseline_precision, baseline_recall = _precision_recall(baseline_predicted, actual_positive)
    hybrid_precision, hybrid_recall = _precision_recall(hybrid_predicted, actual_positive)

    return ScoringEvalResult(
        threshold=threshold,
        n_test=len(test_features),
        n_positive=sum(actual_positive),
        baseline_precision=round(baseline_precision, 4),
        baseline_recall=round(baseline_recall, 4),
        hybrid_precision=round(hybrid_precision, 4),
        hybrid_recall=round(hybrid_recall, 4),
    )
