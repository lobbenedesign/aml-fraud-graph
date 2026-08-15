"""Deterministic rule engine — the explainable half of the hybrid scorer.

Each rule is a named, auditable condition on `AccountFeatures`; an analyst
reading an alert sees exactly which rules fired, not a single opaque
number. `rule_score` is the fraction of rules triggered — simple on
purpose, so the reasoning stays inspectable at a glance (same principle as
`transaction-intelligence-agent`'s keyword-based categorizer: cheap, fast,
auditable, and the model layer is what adds what rules alone cannot).
"""

from __future__ import annotations

from dataclasses import dataclass

from amlgraph.models import AccountFeatures

MANY_SENDERS_THRESHOLD = 6
PASSTHROUGH_NET_FLOW_CEILING = 0.10
PASSTHROUGH_VOLUME_FLOOR = 10_000.0
HIGH_VELOCITY_THRESHOLD = 4.0
NEW_ACCOUNT_AGE_DAYS = 30.0
NEW_ACCOUNT_VOLUME_FLOOR = 5_000.0


@dataclass(frozen=True, slots=True)
class Rule:
    name: str
    description: str


RULES: list[Rule] = [
    Rule("many_senders", f"{MANY_SENDERS_THRESHOLD}+ distinct senders — smurfing collector pattern"),
    Rule(
        "passthrough_high_value",
        f"net flow ratio <= {PASSTHROUGH_NET_FLOW_CEILING:.0%} on >= €{PASSTHROUGH_VOLUME_FLOOR:,.0f} "
        "— layering/pass-through pattern",
    ),
    Rule("high_velocity", f">= {HIGH_VELOCITY_THRESHOLD:.0f} transactions in a 1-hour window"),
    Rule(
        "new_account_high_volume",
        f"account opened <= {NEW_ACCOUNT_AGE_DAYS:.0f} days ago with "
        f">= €{NEW_ACCOUNT_VOLUME_FLOOR:,.0f} moved",
    ),
]


def evaluate_rules(features: AccountFeatures) -> list[str]:
    """Returns the names of every rule that fired — not just a count, so
    the caller (and eventually an analyst) can see exactly why."""
    triggered = []

    if features.in_degree >= MANY_SENDERS_THRESHOLD:
        triggered.append("many_senders")

    total_volume = features.total_in_amount + features.total_out_amount
    if features.net_flow_ratio <= PASSTHROUGH_NET_FLOW_CEILING and total_volume >= PASSTHROUGH_VOLUME_FLOOR:
        triggered.append("passthrough_high_value")

    if features.velocity_1h >= HIGH_VELOCITY_THRESHOLD:
        triggered.append("high_velocity")

    if features.account_age_days <= NEW_ACCOUNT_AGE_DAYS and total_volume >= NEW_ACCOUNT_VOLUME_FLOOR:
        triggered.append("new_account_high_volume")

    return triggered


def rule_score(features: AccountFeatures) -> tuple[float, list[str]]:
    triggered = evaluate_rules(features)
    return len(triggered) / len(RULES), triggered
