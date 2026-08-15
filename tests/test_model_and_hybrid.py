import pytest

from amlgraph.models import AccountFeatures
from amlgraph.scoring.hybrid import compute_risk_score
from amlgraph.scoring.model import AnomalyModel


def _features(account_id: str, **overrides) -> AccountFeatures:
    defaults = dict(
        account_id=account_id, in_degree=1, out_degree=1, total_in_amount=100.0, total_out_amount=100.0,
        velocity_1h=1.0, amount_deviation=0.1, net_flow_ratio=0.0, account_age_days=500.0,
    )
    defaults.update(overrides)
    return AccountFeatures(**defaults)


def _trained_model() -> AnomalyModel:
    # a tiny but separable synthetic training set: high in_degree + high
    # velocity = positive, everything quiet = negative
    train_features = [
        _features(f"pos-{i}", in_degree=10, velocity_1h=8, net_flow_ratio=0.02,
                   total_in_amount=50000, total_out_amount=48000)
        for i in range(20)
    ] + [
        _features(f"neg-{i}", in_degree=1, velocity_1h=0.5, net_flow_ratio=0.8,
                   total_in_amount=200, total_out_amount=0)
        for i in range(20)
    ]
    labels = [1] * 20 + [0] * 20
    return AnomalyModel().fit(train_features, labels)


class TestAnomalyModel:
    def test_predict_before_fit_raises(self):
        model = AnomalyModel()
        with pytest.raises(RuntimeError, match="fit"):
            model.predict_proba_one(_features("x"))

    def test_a_suspicious_looking_profile_scores_higher_than_a_quiet_one(self):
        model = _trained_model()
        suspicious = _features("s1", in_degree=9, velocity_1h=7, net_flow_ratio=0.05,
                                total_in_amount=45000, total_out_amount=43000)
        quiet = _features("q1", in_degree=1, velocity_1h=0.5, net_flow_ratio=0.9,
                           total_in_amount=150, total_out_amount=0)
        assert model.predict_proba_one(suspicious) > model.predict_proba_one(quiet)

    def test_predict_proba_returns_one_score_per_input(self):
        model = _trained_model()
        scores = model.predict_proba([_features("a"), _features("b"), _features("c")])
        assert len(scores) == 3
        assert all(0.0 <= s <= 1.0 for s in scores)


class TestComputeRiskScore:
    def test_combined_score_blends_rule_and_model_scores(self):
        model = _trained_model()
        features = _features("x", in_degree=9, velocity_1h=7, net_flow_ratio=0.05,
                              total_in_amount=45000, total_out_amount=43000)
        result = compute_risk_score(features, model)
        assert result.account_id == "x"
        assert 0.0 <= result.rule_score <= 1.0
        assert 0.0 <= result.model_score <= 1.0
        expected = round(0.4 * result.rule_score + 0.6 * result.model_score, 4)
        assert result.combined_score == expected

    def test_triggered_rules_are_carried_through_to_the_risk_score(self):
        model = _trained_model()
        features = _features("x", in_degree=9, velocity_1h=7, net_flow_ratio=0.05,
                              total_in_amount=45000, total_out_amount=43000)
        result = compute_risk_score(features, model)
        assert "many_senders" in result.triggered_rules
        assert "high_velocity" in result.triggered_rules
