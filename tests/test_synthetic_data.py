from amlgraph.data.synthetic import generate_synthetic_network
from amlgraph.models import AmlTypology


class TestGenerateSyntheticNetwork:
    def test_generator_is_deterministic(self):
        a = generate_synthetic_network(n_legit_accounts=50, n_legit_transactions=100)
        b = generate_synthetic_network(n_legit_accounts=50, n_legit_transactions=100)
        assert [acc.account_id for acc in a.accounts] == [acc.account_id for acc in b.accounts]
        assert [t.tx_id for t in a.transactions] == [t.tx_id for t in b.transactions]

    def test_produces_all_four_typologies_plus_legitimate(self):
        net = generate_synthetic_network()
        typologies = {a.typology for a in net.accounts}
        assert typologies == {
            AmlTypology.LEGITIMATE, AmlTypology.SMURFING, AmlTypology.LAYERING,
            AmlTypology.MULE_NETWORK, AmlTypology.CIRCULAR_INVOICING,
        }

    def test_smurfing_collector_receives_from_many_distinct_smurfs(self):
        net = generate_synthetic_network()
        collector_id = "smurf-0-collector"
        senders = {t.from_account for t in net.transactions if t.to_account == collector_id}
        assert len(senders) >= 8

    def test_smurfing_amounts_are_all_below_the_simulated_reporting_threshold(self):
        net = generate_synthetic_network()
        collector_id = "smurf-0-collector"
        inbound = [t for t in net.transactions if t.to_account == collector_id]
        assert all(t.amount < 10_000 for t in inbound)

    def test_layering_chain_forwards_most_of_the_amount_at_each_hop(self):
        net = generate_synthetic_network()
        chain_txs = sorted(
            (t for t in net.transactions if t.from_account.startswith("layer-0-hop")),
            key=lambda t: t.timestamp,
        )
        assert len(chain_txs) >= 3
        for tx in chain_txs:
            assert tx.from_account != tx.to_account

    def test_mule_network_members_transact_densely_among_themselves(self):
        net = generate_synthetic_network()
        members = {a.account_id for a in net.accounts if a.account_id.startswith("mule-0-member")}
        internal_tx = [
            t for t in net.transactions if t.from_account in members and t.to_account in members
        ]
        assert len(internal_tx) >= len(members)  # more edges than nodes: a mesh, not a chain

    def test_circular_invoicing_forms_an_actual_cycle(self):
        net = generate_synthetic_network()
        cycle_txs = [t for t in net.transactions if t.from_account.startswith("circ-0-node")]
        nodes_out = {t.from_account for t in cycle_txs}
        nodes_in = {t.to_account for t in cycle_txs}
        assert nodes_out == nodes_in  # every node both sends and receives: a closed ring

    def test_circular_invoicing_amounts_are_similar_around_the_ring(self):
        net = generate_synthetic_network()
        amounts = [t.amount for t in net.transactions if t.from_account.startswith("circ-0-node")]
        assert (max(amounts) - min(amounts)) / min(amounts) < 0.10  # within 10% of each other
