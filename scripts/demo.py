#!/usr/bin/env python3
"""End-to-end CLI demo — no server, no Neo4j needed (networkx is a plain
Python library, no external graph database required).

Generates a synthetic transaction network with four injected AML
typologies, runs community detection / centrality / cycle detection,
trains the hybrid scorer, evaluates it against a rules-only baseline, and
prints a case file for one flagged account.

Run with: `python scripts/demo.py` or `make demo`.
"""

from __future__ import annotations

import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from amlgraph.casefile.generator import generate_case_file, render_sar_export
from amlgraph.data.synthetic import generate_synthetic_network
from amlgraph.graph.analysis import (
    compute_centrality,
    detect_communities,
    detect_cycles,
    filter_cycles_by_amount_similarity,
)
from amlgraph.graph.builder import build_weighted_digraph
from amlgraph.models import AmlTypology
from amlgraph.scoring.evaluation import evaluate_scoring
from amlgraph.scoring.features import compute_account_features
from amlgraph.scoring.hybrid import compute_risk_score
from amlgraph.scoring.model import AnomalyModel


def main() -> None:
    print("=" * 72)
    print("AML Fraud Graph — demo end-to-end")
    print("=" * 72)

    t0 = time.perf_counter()
    network = generate_synthetic_network()
    gen_ms = (time.perf_counter() - t0) * 1000
    accounts_by_id = {a.account_id: a for a in network.accounts}
    as_of = max(t.timestamp for t in network.transactions) + timedelta(days=1)

    print(
        f"\nRete generata: {len(network.accounts)} conti, {len(network.transactions)} "
        f"transazioni ({gen_ms:.1f} ms)"
    )
    from collections import Counter
    counts = Counter(a.typology for a in network.accounts)
    for typology, n in counts.items():
        print(f"  {typology.value}: {n} conti")

    tx_by_account: dict[str, list] = {}
    for tx in network.transactions:
        tx_by_account.setdefault(tx.from_account, []).append(tx)
        tx_by_account.setdefault(tx.to_account, []).append(tx)

    print("\n" + "-" * 72)
    print("Analisi a grafo")
    print("-" * 72)
    graph = build_weighted_digraph(network.transactions)
    print(f"  nodi={graph.number_of_nodes()}  archi={graph.number_of_edges()}")

    t0 = time.perf_counter()
    communities = detect_communities(graph, accounts_by_id)
    community_ms = (time.perf_counter() - t0) * 1000
    mule_communities = [
        c for c in communities
        if c.dominant_typology == AmlTypology.MULE_NETWORK and len(c.account_ids) > 1
    ]
    print(
        f"  community detection: {len(communities)} community totali "
        f"({community_ms:.1f} ms), {len(mule_communities)} a dominanza mule-network"
    )
    for c in mule_communities:
        print(f"    community {c.community_id}: {len(c.account_ids)} conti, densità {c.density:.2f}")

    t0 = time.perf_counter()
    raw_cycles = detect_cycles(graph)
    cycles = filter_cycles_by_amount_similarity(graph, raw_cycles)
    cycle_ms = (time.perf_counter() - t0) * 1000
    circ_accounts = {a.account_id for a in network.accounts if a.typology == AmlTypology.CIRCULAR_INVOICING}
    true_positive_cycles = [c for c in cycles if any(a in circ_accounts for a in c)]
    print(
        f"  rilevamento cicli: {len(raw_cycles)} cicli grezzi -> {len(cycles)} dopo filtro "
        f"per similarità importi ({cycle_ms:.1f} ms)"
    )
    print(f"    di cui {len(true_positive_cycles)} coinvolgono un conto circular_invoicing reale")

    t0 = time.perf_counter()
    centrality = compute_centrality(graph)
    centrality_ms = (time.perf_counter() - t0) * 1000
    print(f"  centralità di intermediazione: calcolata per {len(centrality)} conti ({centrality_ms:.1f} ms)")

    print("\n" + "-" * 72)
    print("Scoring ibrido: regole + modello, confrontato con baseline a sole regole")
    print("-" * 72)
    features_by_account = {
        a.account_id: compute_account_features(a, tx_by_account.get(a.account_id, []), as_of)
        for a in network.accounts
    }
    labels = [0 if a.typology == AmlTypology.LEGITIMATE else 1 for a in network.accounts]

    eval_result = evaluate_scoring(list(features_by_account.values()), labels)
    print(f"  set di test: {eval_result.n_test} conti ({eval_result.n_positive} realmente coinvolti in AML)")
    print(
        f"  baseline (sole regole)  precision={eval_result.baseline_precision:.1%}  "
        f"recall={eval_result.baseline_recall:.1%}"
    )
    print(
        f"  ibrido (regole+modello) precision={eval_result.hybrid_precision:.1%}  "
        f"recall={eval_result.hybrid_recall:.1%}"
    )

    model = AnomalyModel().fit(list(features_by_account.values()), labels)

    print("\n" + "-" * 72)
    print("Case file di esempio (collector di smurfing)")
    print("-" * 72)
    target = accounts_by_id["smurf-0-collector"]
    features = features_by_account[target.account_id]
    risk_score = compute_risk_score(features, model)
    case_file = generate_case_file(
        target, risk_score, communities, centrality, cycles,
        tx_by_account.get(target.account_id, []), datetime.now(UTC),
    )
    print(render_sar_export(case_file))

    print("\n" + "=" * 72)
    print("Demo completata. Avvia il servizio con: uvicorn amlgraph.api.main:app --reload")
    print("=" * 72)


if __name__ == "__main__":
    main()
