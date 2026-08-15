from datetime import datetime, timedelta

from amlgraph.graph.analysis import (
    compute_centrality,
    detect_communities,
    detect_cycles,
    filter_cycles_by_amount_similarity,
)
from amlgraph.graph.builder import build_weighted_digraph
from amlgraph.models import Account, AmlTypology, Transaction


def _account(account_id: str, typology: AmlTypology = AmlTypology.LEGITIMATE) -> Account:
    return Account(account_id, datetime(2020, 1, 1), "IT", typology)


def _tx(tx_id: str, src: str, dst: str, amount: float, when: datetime) -> Transaction:
    return Transaction(tx_id, src, dst, amount, "EUR", when)


class TestDetectCommunities:
    def test_two_disconnected_clusters_are_two_communities(self):
        t0 = datetime(2026, 1, 1)
        txs = [
            _tx("t1", "a", "b", 100, t0), _tx("t2", "b", "a", 100, t0),
            _tx("t3", "c", "d", 100, t0), _tx("t4", "d", "c", 100, t0),
        ]
        graph = build_weighted_digraph(txs)
        accounts = {aid: _account(aid) for aid in ["a", "b", "c", "d"]}
        communities = detect_communities(graph, accounts)
        cluster_ab = next(c for c in communities if "a" in c.account_ids)
        cluster_cd = next(c for c in communities if "c" in c.account_ids)
        assert set(cluster_ab.account_ids) == {"a", "b"}
        assert set(cluster_cd.account_ids) == {"c", "d"}

    def test_dominant_typology_is_the_majority_ground_truth_label(self):
        t0 = datetime(2026, 1, 1)
        txs = [_tx("t1", "m1", "m2", 100, t0), _tx("t2", "m2", "m3", 100, t0)]
        graph = build_weighted_digraph(txs)
        accounts = {
            "m1": _account("m1", AmlTypology.MULE_NETWORK),
            "m2": _account("m2", AmlTypology.MULE_NETWORK),
            "m3": _account("m3", AmlTypology.LEGITIMATE),
        }
        [community] = detect_communities(graph, accounts)
        assert community.dominant_typology == AmlTypology.MULE_NETWORK

    def test_empty_graph_yields_no_communities(self):
        graph = build_weighted_digraph([])
        assert detect_communities(graph, {}) == []


class TestComputeCentrality:
    def test_a_bridge_node_has_higher_centrality_than_leaf_nodes(self):
        t0 = datetime(2026, 1, 1)
        # a -> bridge -> b, bridge -> c : bridge sits on the only path from a to b
        txs = [
            _tx("t1", "a", "bridge", 100, t0), _tx("t2", "bridge", "b", 100, t0),
            _tx("t3", "bridge", "c", 100, t0),
        ]
        graph = build_weighted_digraph(txs)
        centrality = compute_centrality(graph)
        assert centrality["bridge"] > centrality["a"]
        assert centrality["bridge"] > centrality["b"]

    def test_empty_graph_yields_empty_centrality(self):
        graph = build_weighted_digraph([])
        assert compute_centrality(graph) == {}


class TestDetectCycles:
    def test_finds_a_simple_three_node_cycle(self):
        t0 = datetime(2026, 1, 1)
        txs = [_tx("t1", "a", "b", 100, t0), _tx("t2", "b", "c", 100, t0), _tx("t3", "c", "a", 100, t0)]
        graph = build_weighted_digraph(txs)
        cycles = detect_cycles(graph)
        assert any(set(c) == {"a", "b", "c"} for c in cycles)

    def test_no_cycle_in_a_pure_chain(self):
        t0 = datetime(2026, 1, 1)
        txs = [_tx("t1", "a", "b", 100, t0), _tx("t2", "b", "c", 100, t0)]
        graph = build_weighted_digraph(txs)
        assert detect_cycles(graph) == []

    def test_cycles_longer_than_max_length_are_excluded(self):
        t0 = datetime(2026, 1, 1)
        nodes = ["a", "b", "c", "d", "e", "f"]
        txs = [_tx(f"t{i}", nodes[i], nodes[(i + 1) % 6], 100, t0) for i in range(6)]
        graph = build_weighted_digraph(txs)
        assert detect_cycles(graph, max_length=4) == []
        assert len(detect_cycles(graph, max_length=6)) == 1


class TestFilterCyclesByAmountSimilarity:
    def test_cycle_with_similar_amounts_survives_the_filter(self):
        t0 = datetime(2026, 1, 1)
        txs = [
            _tx("t1", "a", "b", 1000, t0), _tx("t2", "b", "c", 1020, t0 + timedelta(days=1)),
            _tx("t3", "c", "a", 990, t0 + timedelta(days=2)),
        ]
        graph = build_weighted_digraph(txs)
        cycles = detect_cycles(graph)
        filtered = filter_cycles_by_amount_similarity(graph, cycles)
        assert len(filtered) == 1

    def test_cycle_with_wildly_different_amounts_is_filtered_out(self):
        t0 = datetime(2026, 1, 1)
        txs = [
            _tx("t1", "a", "b", 100, t0), _tx("t2", "b", "c", 50000, t0 + timedelta(days=1)),
            _tx("t3", "c", "a", 10, t0 + timedelta(days=2)),
        ]
        graph = build_weighted_digraph(txs)
        cycles = detect_cycles(graph)
        filtered = filter_cycles_by_amount_similarity(graph, cycles)
        assert filtered == []
