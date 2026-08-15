"""Synthetic transaction network generator with injected AML typologies.

No real transaction or customer data is used anywhere in this project —
same discipline as the synthetic generators in the other repos of this
portfolio. Four laundering patterns are injected on top of a background of
ordinary legitimate transfers, each with ground-truth labels the scoring
engine never sees (only used afterward, to measure precision/recall):

- **Smurfing**: many small "smurf" accounts each send an amount just under
  a reporting threshold to a single collector account within a short
  window; the collector then forwards the aggregated total onward in one
  or two larger transfers.
- **Layering**: a chain of accounts, each forwarding most of what it
  received on to the next within a short delay — obscuring the money's
  origin through successive hops.
- **Mule network**: a dense cluster of accounts moving money among
  themselves in a star/mesh pattern before a few of them send it onward
  externally — the network topology itself is the signal, not any single
  transaction.
- **Circular invoicing**: a short cycle A→B→C→A of similar amounts,
  mimicking fake invoices used to justify otherwise unexplained transfers.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np

from amlgraph.models import Account, AmlTypology, Transaction


@dataclass(frozen=True, slots=True)
class SyntheticNetwork:
    accounts: list[Account]
    transactions: list[Transaction]


def _account(account_id: str, opened_at: datetime, country: str, typology: AmlTypology) -> Account:
    return Account(account_id=account_id, opened_at=opened_at, country=country, typology=typology)


def generate_synthetic_network(
    n_legit_accounts: int = 250,
    n_legit_transactions: int = 1200,
    n_smurfing_patterns: int = 5,
    n_layering_chains: int = 5,
    n_mule_networks: int = 3,
    n_circular_invoicing: int = 5,
    seed: int = 42,
    start: datetime | None = None,
) -> SyntheticNetwork:
    rng = np.random.default_rng(seed)
    start = start or datetime(2026, 1, 1)
    countries = ["IT", "FR", "DE", "ES", "NL"]

    accounts: list[Account] = []
    transactions: list[Transaction] = []
    tx_counter = 0

    def next_tx_id() -> str:
        nonlocal tx_counter
        tx_counter += 1
        return f"tx-{tx_counter:06d}"

    def random_time(day_spread: int = 180) -> datetime:
        return start + timedelta(
            days=int(rng.integers(0, day_spread)), minutes=int(rng.integers(0, 24 * 60))
        )

    # --- legitimate background traffic --------------------------------
    legit_ids = [f"acc-{i:05d}" for i in range(n_legit_accounts)]
    for aid in legit_ids:
        accounts.append(_account(
            aid, start - timedelta(days=int(rng.integers(30, 2000))),
            rng.choice(countries), AmlTypology.LEGITIMATE,
        ))
    for _ in range(n_legit_transactions):
        src, dst = rng.choice(legit_ids, size=2, replace=False)
        transactions.append(Transaction(
            next_tx_id(), src, dst, round(float(rng.uniform(20, 3000)), 2),
            "EUR", random_time(),
        ))

    # --- smurfing --------------------------------------------------------
    for p in range(n_smurfing_patterns):
        prefix = f"smurf-{p}"
        n_smurfs = int(rng.integers(8, 15))
        collector = f"{prefix}-collector"
        beneficiary = f"{prefix}-beneficiary"
        window_start = random_time(day_spread=150)

        accounts.append(_account(collector, window_start - timedelta(days=20), "IT", AmlTypology.SMURFING))
        accounts.append(_account(beneficiary, window_start - timedelta(days=200), "NL", AmlTypology.SMURFING))

        total_collected = 0.0
        for s in range(n_smurfs):
            smurf_id = f"{prefix}-src-{s}"
            accounts.append(_account(
                smurf_id, window_start - timedelta(days=int(rng.integers(5, 60))),
                rng.choice(countries), AmlTypology.SMURFING,
            ))
            amount = round(float(rng.uniform(8000, 9800)), 2)  # just under a 10k-style threshold
            total_collected += amount
            transactions.append(Transaction(
                next_tx_id(), smurf_id, collector, amount, "EUR",
                window_start + timedelta(hours=int(rng.integers(0, 48))),
            ))
        transactions.append(Transaction(
            next_tx_id(), collector, beneficiary, round(total_collected * 0.97, 2), "EUR",
            window_start + timedelta(hours=50),
        ))

    # --- layering ----------------------------------------------------
    for c in range(n_layering_chains):
        prefix = f"layer-{c}"
        chain_length = int(rng.integers(4, 7))
        chain = [f"{prefix}-hop-{i}" for i in range(chain_length)]
        window_start = random_time(day_spread=150)
        for aid in chain:
            accounts.append(_account(
                aid, window_start - timedelta(days=int(rng.integers(2, 30))),
                rng.choice(countries), AmlTypology.LAYERING,
            ))
        amount = round(float(rng.uniform(15000, 60000)), 2)
        current_time = window_start
        for i in range(chain_length - 1):
            hop_amount = round(amount * float(rng.uniform(0.90, 0.98)), 2)  # a small cut skimmed at each hop
            transactions.append(Transaction(
                next_tx_id(), chain[i], chain[i + 1], hop_amount, "EUR", current_time
            ))
            amount = hop_amount
            current_time += timedelta(hours=int(rng.integers(2, 12)))

    # --- mule networks -----------------------------------------------
    for m in range(n_mule_networks):
        prefix = f"mule-{m}"
        cluster_size = int(rng.integers(6, 11))
        members = [f"{prefix}-member-{i}" for i in range(cluster_size)]
        window_start = random_time(day_spread=150)
        for aid in members:
            accounts.append(_account(
                aid, window_start - timedelta(days=int(rng.integers(1, 15))),
                rng.choice(countries), AmlTypology.MULE_NETWORK,
            ))
        # dense internal mesh: each member sends to several others
        for src in members:
            n_out = int(rng.integers(2, 4))
            targets = rng.choice([m2 for m2 in members if m2 != src], size=min(n_out, len(members) - 1),
                                  replace=False)
            for dst in targets:
                transactions.append(Transaction(
                    next_tx_id(), src, str(dst), round(float(rng.uniform(500, 4000)), 2), "EUR",
                    window_start + timedelta(hours=int(rng.integers(0, 72))),
                ))
        # a couple of members cash out externally
        external = f"{prefix}-external-sink"
        accounts.append(_account(
            external, window_start - timedelta(days=500), "IT", AmlTypology.MULE_NETWORK
        ))
        for src in rng.choice(members, size=2, replace=False):
            transactions.append(Transaction(
                next_tx_id(), str(src), external, round(float(rng.uniform(3000, 8000)), 2), "EUR",
                window_start + timedelta(hours=80),
            ))

    # --- circular invoicing --------------------------------------------
    for c in range(n_circular_invoicing):
        prefix = f"circ-{c}"
        cycle_length = int(rng.integers(3, 5))
        cycle = [f"{prefix}-node-{i}" for i in range(cycle_length)]
        window_start = random_time(day_spread=150)
        base_amount = round(float(rng.uniform(10000, 25000)), 2)
        for aid in cycle:
            accounts.append(_account(
                aid, window_start - timedelta(days=int(rng.integers(60, 800))),
                rng.choice(countries), AmlTypology.CIRCULAR_INVOICING,
            ))
        for i in range(cycle_length):
            src = cycle[i]
            dst = cycle[(i + 1) % cycle_length]
            # similar amounts around the ring is the tell-tale sign
            amount = round(base_amount * float(rng.uniform(0.97, 1.03)), 2)
            transactions.append(Transaction(
                next_tx_id(), src, dst, amount, "EUR", window_start + timedelta(days=i * 3)
            ))

    transactions.sort(key=lambda t: t.timestamp)
    return SyntheticNetwork(accounts=accounts, transactions=transactions)
