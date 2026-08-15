from datetime import UTC, datetime

from amlgraph.casefile.generator import generate_case_file, render_sar_export
from amlgraph.models import Account, AmlTypology, NetworkCommunity, RiskScore, Transaction


def _account() -> Account:
    return Account("acc-1", datetime(2026, 1, 1), "IT", AmlTypology.SMURFING)


def _risk_score(triggered: list[str] | None = None) -> RiskScore:
    if triggered is None:
        triggered = ["many_senders", "high_velocity"]
    return RiskScore("acc-1", rule_score=0.75, model_score=0.9, combined_score=0.84,
                      triggered_rules=triggered)


class TestGenerateCaseFile:
    def test_narrative_mentions_triggered_rules(self):
        case_file = generate_case_file(
            _account(), _risk_score(), [], {}, [], [], datetime.now(UTC)
        )
        assert "many_senders" in case_file.narrative

    def test_no_signals_produces_a_fallback_narrative(self):
        case_file = generate_case_file(
            _account(), _risk_score(triggered=[]), [], {}, [], [], datetime.now(UTC)
        )
        assert "Nessun segnale strutturale" in case_file.narrative

    def test_finds_the_community_this_account_belongs_to(self):
        community = NetworkCommunity(
            0, ["acc-1", "acc-2"], density=0.5, dominant_typology=AmlTypology.MULE_NETWORK
        )
        other_community = NetworkCommunity(1, ["acc-9"], density=0.0, dominant_typology=None)
        case_file = generate_case_file(
            _account(), _risk_score(), [community, other_community], {}, [], [], datetime.now(UTC)
        )
        assert case_file.community is community

    def test_filters_cycles_to_only_those_containing_this_account(self):
        cycles = [["acc-1", "x", "y"], ["z", "w"]]
        case_file = generate_case_file(
            _account(), _risk_score(), [], {}, cycles, [], datetime.now(UTC)
        )
        assert case_file.cycle_membership == [["acc-1", "x", "y"]]

    def test_recent_transactions_are_capped_and_sorted_newest_first(self):
        txs = [
            Transaction(f"t{i}", "acc-1", "x", 10.0, "EUR", datetime(2026, 1, i + 1))
            for i in range(15)
        ]
        case_file = generate_case_file(
            _account(), _risk_score(), [], {}, [], txs, datetime.now(UTC)
        )
        assert len(case_file.recent_transactions) == 10
        assert case_file.recent_transactions[0].timestamp > case_file.recent_transactions[-1].timestamp

    def test_high_centrality_is_reflected_in_narrative(self):
        case_file = generate_case_file(
            _account(), _risk_score(), [], {"acc-1": 0.05}, [], [], datetime.now(UTC)
        )
        assert "Centralità" in case_file.narrative


class TestRenderSarExport:
    def test_export_includes_score_breakdown_and_narrative(self):
        case_file = generate_case_file(
            _account(), _risk_score(), [], {}, [], [], datetime.now(UTC)
        )
        text = render_sar_export(case_file)
        assert "## Punteggio di rischio" in text
        assert "## Analisi strutturale" in text
        assert case_file.narrative in text

    def test_export_lists_cycle_membership_when_present(self):
        cycles = [["acc-1", "x", "y"]]
        case_file = generate_case_file(
            _account(), _risk_score(), [], {}, cycles, [], datetime.now(UTC)
        )
        text = render_sar_export(case_file)
        assert "## Cicli di transazioni coinvolgenti questo conto" in text
        assert "acc-1 → x → y → acc-1" in text
