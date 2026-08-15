"""The learned half of the hybrid scorer: a logistic regression over the
same `AccountFeatures` the rule engine reads.

Logistic regression, not a heavier model, for the same reason
`credit-risk-mlops` prefers an interpretable model where one is good
enough: the point of the *hybrid* design (docs/adr/0003) is that rules
handle the patterns an analyst can name in one sentence, and the model
handles everything else — weighted combinations of features that no single
rule threshold captures, not necessarily a fundamentally different kind of
pattern. A simple model that outperforms the rules-only baseline
(README §Numeri misurati) is proof enough; a heavier model was not tried
because there was no evidence this dataset needed it.
"""

from __future__ import annotations

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from amlgraph.models import AccountFeatures

FEATURE_NAMES = [
    "in_degree", "out_degree", "total_in_amount", "total_out_amount",
    "velocity_1h", "amount_deviation", "net_flow_ratio", "account_age_days",
]


def _to_matrix(features_list: list[AccountFeatures]) -> np.ndarray:
    return np.array([
        [
            f.in_degree, f.out_degree, f.total_in_amount, f.total_out_amount,
            f.velocity_1h, f.amount_deviation, f.net_flow_ratio, f.account_age_days,
        ]
        for f in features_list
    ])


class AnomalyModel:
    def __init__(self) -> None:
        self._scaler = StandardScaler()
        self._clf = LogisticRegression(max_iter=1000)
        self._fitted = False

    def fit(self, features_list: list[AccountFeatures], labels: list[int]) -> AnomalyModel:
        X = _to_matrix(features_list)
        X_scaled = self._scaler.fit_transform(X)
        self._clf.fit(X_scaled, labels)
        self._fitted = True
        return self

    def predict_proba(self, features_list: list[AccountFeatures]) -> list[float]:
        if not self._fitted:
            raise RuntimeError("AnomalyModel.fit(...) must be called before predict_proba()")
        X = _to_matrix(features_list)
        X_scaled = self._scaler.transform(X)
        return self._clf.predict_proba(X_scaled)[:, 1].tolist()

    def predict_proba_one(self, features: AccountFeatures) -> float:
        return self.predict_proba([features])[0]
