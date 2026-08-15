import pytest

from amlgraph.data.synthetic import generate_synthetic_network
from amlgraph.models import AmlTypology
from amlgraph.scoring.evaluation import evaluate_scoring
from amlgraph.scoring.features import compute_account_features


def _real_network_features_and_labels():
    net = generate_synthetic_network()
    as_of = max(t.timestamp for t in net.transactions)
    tx_by_account = {}
    for t in net.transactions:
        tx_by_account.setdefault(t.from_account, []).append(t)
        tx_by_account.setdefault(t.to_account, []).append(t)
    features = [compute_account_features(a, tx_by_account.get(a.account_id, []), as_of) for a in net.accounts]
    labels = [0 if a.typology == AmlTypology.LEGITIMATE else 1 for a in net.accounts]
    return features, labels


class TestEvaluateScoring:
    def test_mismatched_lengths_raise(self):
        with pytest.raises(ValueError):
            evaluate_scoring([], [1])

    def test_on_the_real_synthetic_network_hybrid_beats_baseline_on_recall(self):
        # regression guard for the finding documented in the README: the
        # rules-only baseline catches almost nothing at the default
        # threshold, the hybrid model catches the large majority
        features, labels = _real_network_features_and_labels()
        result = evaluate_scoring(features, labels)
        assert result.hybrid_recall > result.baseline_recall
        assert result.hybrid_recall > 0.7
        assert result.baseline_recall < 0.3

    def test_hybrid_precision_is_high_on_the_real_synthetic_network(self):
        features, labels = _real_network_features_and_labels()
        result = evaluate_scoring(features, labels)
        assert result.hybrid_precision > 0.8

    def test_n_test_and_n_positive_are_consistent_with_the_split(self):
        features, labels = _real_network_features_and_labels()
        result = evaluate_scoring(features, labels, test_fraction=0.3)
        assert result.n_test == pytest.approx(len(features) * 0.3, abs=2)
        assert 0 <= result.n_positive <= result.n_test

    def test_same_seed_is_reproducible(self):
        features, labels = _real_network_features_and_labels()
        a = evaluate_scoring(features, labels, seed=7)
        b = evaluate_scoring(features, labels, seed=7)
        assert a == b
