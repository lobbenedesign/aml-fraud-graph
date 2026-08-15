"""Builds a networkx graph from the transaction list.

A directed, weighted multigraph would keep every individual transaction as
its own edge — accurate, but community detection and centrality algorithms
in networkx expect a simple graph with aggregated edge weights. This module
keeps both views: `build_multigraph` for anything that needs the raw
transaction-level detail (the case file's recent-transactions list), and
`build_weighted_digraph` (aggregated count + total amount per account pair)
for the graph algorithms in `analysis.py`.
"""

from __future__ import annotations

import networkx as nx

from amlgraph.models import Transaction


def build_multigraph(transactions: list[Transaction]) -> nx.MultiDiGraph:
    graph = nx.MultiDiGraph()
    for tx in transactions:
        graph.add_edge(tx.from_account, tx.to_account, key=tx.tx_id, amount=tx.amount, timestamp=tx.timestamp)
    return graph


def build_weighted_digraph(transactions: list[Transaction]) -> nx.DiGraph:
    graph = nx.DiGraph()
    for tx in transactions:
        if graph.has_edge(tx.from_account, tx.to_account):
            graph[tx.from_account][tx.to_account]["count"] += 1
            graph[tx.from_account][tx.to_account]["total_amount"] += tx.amount
        else:
            graph.add_edge(tx.from_account, tx.to_account, count=1, total_amount=tx.amount)
    return graph
