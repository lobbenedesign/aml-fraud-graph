from datetime import datetime, timedelta

from amlgraph.models import Account, AmlTypology, Transaction
from amlgraph.scoring.features import compute_account_features


def _account(opened_days_ago: int = 100) -> Account:
    opened_at = datetime(2026, 1, 1) - timedelta(days=opened_days_ago)
    return Account("acc-1", opened_at, "IT", AmlTypology.LEGITIMATE)


def _tx(src: str, dst: str, amount: float, when: datetime) -> Transaction:
    return Transaction(f"{src}-{dst}-{when.isoformat()}", src, dst, amount, "EUR", when)


class TestComputeAccountFeatures:
    def test_no_transactions_yields_zeroed_features(self):
        account = _account()
        features = compute_account_features(account, [], datetime(2026, 1, 1))
        assert features.in_degree == 0
        assert features.out_degree == 0
        assert features.velocity_1h == 0.0
        assert features.net_flow_ratio == 0.0

    def test_in_and_out_degree_count_distinct_counterparties(self):
        account = _account()
        t0 = datetime(2026, 1, 1)
        txs = [
            _tx("x", "acc-1", 100, t0),
            _tx("x", "acc-1", 100, t0 + timedelta(minutes=5)),  # same sender twice
            _tx("y", "acc-1", 100, t0),
            _tx("acc-1", "z", 50, t0),
        ]
        features = compute_account_features(account, txs, t0 + timedelta(days=1))
        assert features.in_degree == 2  # x and y, not 3
        assert features.out_degree == 1

    def test_pure_passthrough_has_zero_net_flow_ratio(self):
        account = _account()
        t0 = datetime(2026, 1, 1)
        txs = [_tx("x", "acc-1", 1000, t0), _tx("acc-1", "y", 1000, t0 + timedelta(hours=1))]
        features = compute_account_features(account, txs, t0 + timedelta(days=1))
        assert features.net_flow_ratio == 0.0

    def test_pure_inflow_only_has_net_flow_ratio_near_one(self):
        account = _account()
        t0 = datetime(2026, 1, 1)
        txs = [_tx("x", "acc-1", 1000, t0)]
        features = compute_account_features(account, txs, t0 + timedelta(days=1))
        assert features.net_flow_ratio == 1.0

    def test_velocity_counts_the_busiest_one_hour_window(self):
        account = _account()
        t0 = datetime(2026, 1, 1, 12, 0)
        # 4 transactions within one hour, then a gap, then 1 more far away
        txs = [
            _tx("x", "acc-1", 10, t0), _tx("x", "acc-1", 10, t0 + timedelta(minutes=10)),
            _tx("x", "acc-1", 10, t0 + timedelta(minutes=20)),
            _tx("x", "acc-1", 10, t0 + timedelta(minutes=30)),
            _tx("x", "acc-1", 10, t0 + timedelta(days=2)),
        ]
        features = compute_account_features(account, txs, t0 + timedelta(days=3))
        assert features.velocity_1h == 4.0

    def test_consistent_amounts_have_low_deviation(self):
        account = _account()
        t0 = datetime(2026, 1, 1)
        txs = [_tx("x", "acc-1", 1000, t0 + timedelta(hours=i)) for i in range(5)]
        features = compute_account_features(account, txs, t0 + timedelta(days=1))
        assert features.amount_deviation < 0.01

    def test_account_age_is_computed_from_opened_at(self):
        account = _account(opened_days_ago=45)
        features = compute_account_features(account, [], datetime(2026, 1, 1))
        assert features.account_age_days == 45.0

    def test_account_opened_after_as_of_does_not_go_negative(self):
        account = _account(opened_days_ago=-10)  # opened in the "future" relative to as_of
        features = compute_account_features(account, [], datetime(2026, 1, 1))
        assert features.account_age_days == 0.0
