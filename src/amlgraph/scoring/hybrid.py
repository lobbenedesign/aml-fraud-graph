"""Hybrid engine: combines the deterministic rules and the learned model
into one score, without hiding either half from the caller.

`RiskScore` keeps `rule_score`, `model_score` and `combined_score` all
visible — an analyst (or a test) can always tell whether an alert fired
because of an explainable rule, a model signal with no matching rule, or
both. `combined_score` weights the model higher (0.6) than the rules (0.4):
the rules are a floor of known patterns, not the whole story — see
docs/adr/0003 for the measured reason (the rules-only baseline misses
patterns the model catches).
"""

from __future__ import annotations

from amlgraph.models import AccountFeatures, RiskScore
from amlgraph.scoring.model import AnomalyModel
from amlgraph.scoring.rules import rule_score

RULE_WEIGHT = 0.4
MODEL_WEIGHT = 0.6


def compute_risk_score(features: AccountFeatures, model: AnomalyModel) -> RiskScore:
    r_score, triggered = rule_score(features)
    m_score = model.predict_proba_one(features)
    combined = RULE_WEIGHT * r_score + MODEL_WEIGHT * m_score

    return RiskScore(
        account_id=features.account_id,
        rule_score=round(r_score, 4),
        model_score=round(m_score, 4),
        combined_score=round(combined, 4),
        triggered_rules=triggered,
    )


def compute_risk_scores(features_list: list[AccountFeatures], model: AnomalyModel) -> list[RiskScore]:
    return [compute_risk_score(f, model) for f in features_list]
