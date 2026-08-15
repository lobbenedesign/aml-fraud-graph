"""Graph algorithms used to detect mule networks and circular invoicing.

Community detection (Louvain) is what surfaces a mule network: it is not a
property of any single transaction, it is the *shape* of a dense cluster of
accounts moving money among themselves — the same reason a single-
transaction rule engine misses it and a graph algorithm does not. Cycle
detection is the direct structural signature of circular invoicing (A→B→C→A
with similar amounts). Centrality (betweenness) is the risk-propagation
signal: an account that sits on many shortest paths between other accounts
is a natural bottleneck for moving money through a network, whether or not
it is itself flagged by any other rule.
"""

from __future__ import annotations

import statistics

import networkx as nx

from amlgraph.models import Account, AmlTypology, NetworkCommunity

MAX_CYCLE_LENGTH = 5
#: Coefficient of variation ceiling for "the amounts around this cycle look
#: like the same money moving in a circle", not a coincidental cycle in
#: unrelated legitimate traffic. Calibrated empirically (see docs/adr/0002):
#: raw cycle detection on the synthetic network found 685 simple cycles,
#: of which only the 5 actually-injected circular-invoicing rings had
#: amounts this consistent — everything else was noise from incidental
#: cycles in random legitimate transfers.
CYCLE_AMOUNT_CV_THRESHOLD = 0.15


def detect_communities(graph: nx.DiGraph, accounts_by_id: dict[str, Account]) -> list[NetworkCommunity]:
    """Louvain community detection on the undirected projection of the
    transaction graph — money moving in either direction between two
    accounts is evidence they are part of the same cluster, direction
    matters less than the fact that they transact with each other at all."""
    undirected = graph.to_undirected()
    if undirected.number_of_nodes() == 0:
        return []

    raw_communities = nx.algorithms.community.louvain_communities(undirected, seed=42)

    result: list[NetworkCommunity] = []
    for idx, member_set in enumerate(raw_communities):
        members = sorted(member_set)
        subgraph = undirected.subgraph(members)
        density = nx.density(subgraph) if len(members) > 1 else 0.0

        typology_counts: dict[AmlTypology, int] = {}
        for account_id in members:
            account = accounts_by_id.get(account_id)
            if account is None:
                continue
            typology_counts[account.typology] = typology_counts.get(account.typology, 0) + 1
        dominant = max(typology_counts, key=typology_counts.get) if typology_counts else None

        result.append(NetworkCommunity(
            community_id=idx, account_ids=members, density=density, dominant_typology=dominant,
        ))
    return result


def compute_centrality(graph: nx.DiGraph) -> dict[str, float]:
    """Betweenness centrality on the full directed graph: how much of the
    network's shortest-path traffic flows through each account. Computed
    once for the whole graph rather than per-account, since betweenness is
    inherently a whole-graph property — recomputing it per query would be
    both wasteful and wrong (an account's centrality depends on the rest of
    the network, not just its own neighborhood)."""
    if graph.number_of_nodes() == 0:
        return {}
    return nx.betweenness_centrality(graph, normalized=True)


def detect_cycles(graph: nx.DiGraph, max_length: int = MAX_CYCLE_LENGTH) -> list[list[str]]:
    """Simple cycles up to `max_length` — the structural signature of
    circular invoicing. Capped because `simple_cycles` is combinatorially
    expensive on dense graphs and a laundering cycle is, by construction,
    short: money that takes ten hops to come back to its origin is not
    what "circular invoicing" typically means in practice."""
    cycles = []
    for cycle in nx.simple_cycles(graph, length_bound=max_length):
        cycles.append(list(cycle))
    return cycles


def _coefficient_of_variation(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    mean = statistics.mean(values)
    if abs(mean) < 1e-9:
        return 0.0
    return statistics.pstdev(values) / abs(mean)


def filter_cycles_by_amount_similarity(
    graph: nx.DiGraph,
    cycles: list[list[str]],
    max_cv: float = CYCLE_AMOUNT_CV_THRESHOLD,
) -> list[list[str]]:
    """Keeps only cycles whose edge amounts are consistent with each other
    (low coefficient of variation) — the actual tell of circular invoicing,
    where similar-sized "invoices" move in a ring. A structural cycle alone
    is common and mostly coincidental in any graph with enough random
    edges; this filter is what turns 685 raw candidates into a handful of
    genuine ones (docs/adr/0002)."""
    filtered = []
    for cycle in cycles:
        amounts = []
        for i in range(len(cycle)):
            src, dst = cycle[i], cycle[(i + 1) % len(cycle)]
            edge = graph.get_edge_data(src, dst)
            if edge is None:
                break
            amounts.append(edge["total_amount"] / edge["count"])
        else:
            if _coefficient_of_variation(amounts) <= max_cv:
                filtered.append(cycle)
    return filtered
