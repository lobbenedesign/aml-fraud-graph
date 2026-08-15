"""Online feature engineering — the input to both the rule engine and the
model, computed from an account's own transaction history only (never from
the ground-truth typology label, which exists solely to score the pipeline
afterward).
"""

from __future__ import annotations

import statistics
from datetime import datetime, timedelta

from amlgraph.models import Account, AccountFeatures, Transaction

VELOCITY_WINDOW = timedelta(hours=1)


def _peak_hourly_velocity(timestamps: list[datetime]) -> float:
    """Peak number of transactions in any 1-hour sliding window, via a
    two-pointer sweep over the sorted timestamps — O(n), no need to check
    every possible window start."""
    if not timestamps:
        return 0.0
    ordered = sorted(timestamps)
    left = 0
    peak = 0
    for right in range(len(ordered)):
        while ordered[right] - ordered[left] > VELOCITY_WINDOW:
            left += 1
        peak = max(peak, right - left + 1)
    return float(peak)


def _coefficient_of_variation(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    mean = statistics.mean(values)
    if abs(mean) < 1e-9:
        return 0.0
    return statistics.pstdev(values) / abs(mean)


def compute_account_features(
    account: Account,
    transactions: list[Transaction],
    as_of: datetime,
) -> AccountFeatures:
    """`transactions` should already be filtered to those involving this
    account (either as sender or receiver) — the caller decides the scope
    (e.g. a rolling window vs. all history), this function only aggregates."""
    incoming = [t for t in transactions if t.to_account == account.account_id]
    outgoing = [t for t in transactions if t.from_account == account.account_id]

    in_degree = len({t.from_account for t in incoming})
    out_degree = len({t.to_account for t in outgoing})
    total_in = sum(t.amount for t in incoming)
    total_out = sum(t.amount for t in outgoing)

    all_timestamps = [t.timestamp for t in incoming] + [t.timestamp for t in outgoing]
    all_amounts = [t.amount for t in incoming] + [t.amount for t in outgoing]

    net_flow_ratio = abs(total_in - total_out) / (total_in + total_out) if (total_in + total_out) > 0 else 0.0
    account_age_days = max(0.0, (as_of - account.opened_at).total_seconds() / 86400)

    return AccountFeatures(
        account_id=account.account_id,
        in_degree=in_degree,
        out_degree=out_degree,
        total_in_amount=round(total_in, 2),
        total_out_amount=round(total_out, 2),
        velocity_1h=_peak_hourly_velocity(all_timestamps),
        amount_deviation=round(_coefficient_of_variation(all_amounts), 4),
        net_flow_ratio=round(net_flow_ratio, 4),
        account_age_days=round(account_age_days, 1),
    )
