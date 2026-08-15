"""Core domain types.

Kept dependency-free (stdlib dataclasses only) so the graph-analysis and
scoring logic is unit-testable without pulling in networkx or FastAPI —
same discipline as models.py in the other repos of this portfolio.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum


class AmlTypology(StrEnum):
    """Ground-truth label for accounts injected into the synthetic network
    as part of a specific laundering pattern — never seen by the scoring
    engine, only used to measure precision/recall (docs/adr/0001)."""

    SMURFING = "smurfing"
    LAYERING = "layering"
    MULE_NETWORK = "mule_network"
    CIRCULAR_INVOICING = "circular_invoicing"
    LEGITIMATE = "legitimate"


@dataclass(frozen=True, slots=True)
class Account:
    account_id: str
    opened_at: datetime
    country: str
    typology: AmlTypology  # ground truth, not a feature the scorer sees


@dataclass(frozen=True, slots=True)
class Transaction:
    tx_id: str
    from_account: str
    to_account: str
    amount: float
    currency: str
    timestamp: datetime


@dataclass(frozen=True, slots=True)
class AccountFeatures:
    """Online features computed per account from its transaction history —
    the input to both the rule engine and the model, never the raw ground
    truth typology."""

    account_id: str
    in_degree: int
    out_degree: int
    total_in_amount: float
    total_out_amount: float
    velocity_1h: float  # peak transaction count observed in any 1-hour sliding window
    amount_deviation: float  # coefficient of variation of this account's own transaction amounts
    net_flow_ratio: float  # abs(in - out) / (in + out); near 0 means "pure pass-through"
    account_age_days: float


@dataclass(frozen=True, slots=True)
class RiskScore:
    account_id: str
    rule_score: float  # 0-1, deterministic rules
    model_score: float  # 0-1, learned model
    combined_score: float
    triggered_rules: list[str]


@dataclass(frozen=True, slots=True)
class NetworkCommunity:
    community_id: int
    account_ids: list[str]
    density: float
    dominant_typology: AmlTypology | None  # majority ground-truth label, for evaluation only


@dataclass(frozen=True, slots=True)
class CaseFile:
    account_id: str
    generated_at: datetime
    risk_score: RiskScore
    community: NetworkCommunity | None
    centrality: float
    cycle_membership: list[list[str]]  # cycles (circular invoicing candidates) this account is part of
    recent_transactions: list[Transaction]
    narrative: str
    metadata: dict = field(default_factory=dict)
