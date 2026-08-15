from amlgraph.models import AccountFeatures
from amlgraph.scoring.rules import RULES, evaluate_rules, rule_score


def _features(**overrides) -> AccountFeatures:
    defaults = dict(
        account_id="acc-1", in_degree=1, out_degree=1, total_in_amount=0.0, total_out_amount=0.0,
        velocity_1h=0.0, amount_deviation=0.0, net_flow_ratio=1.0, account_age_days=1000.0,
    )
    defaults.update(overrides)
    return AccountFeatures(**defaults)


class TestEvaluateRules:
    def test_no_rules_trigger_on_a_quiet_old_account(self):
        assert evaluate_rules(_features()) == []

    def test_many_senders_rule_triggers_at_threshold(self):
        assert "many_senders" in evaluate_rules(_features(in_degree=6))
        assert "many_senders" not in evaluate_rules(_features(in_degree=5))

    def test_passthrough_rule_needs_both_low_net_flow_and_high_volume(self):
        low_flow_low_volume = _features(net_flow_ratio=0.05, total_in_amount=100, total_out_amount=100)
        assert "passthrough_high_value" not in evaluate_rules(low_flow_low_volume)

        low_flow_high_volume = _features(net_flow_ratio=0.05, total_in_amount=6000, total_out_amount=6000)
        assert "passthrough_high_value" in evaluate_rules(low_flow_high_volume)

        high_flow_high_volume = _features(net_flow_ratio=0.9, total_in_amount=12000, total_out_amount=0)
        assert "passthrough_high_value" not in evaluate_rules(high_flow_high_volume)

    def test_high_velocity_rule_triggers_at_threshold(self):
        assert "high_velocity" in evaluate_rules(_features(velocity_1h=4.0))
        assert "high_velocity" not in evaluate_rules(_features(velocity_1h=3.0))

    def test_new_account_high_volume_rule_needs_both_conditions(self):
        new_low_volume = _features(account_age_days=5, total_in_amount=100, total_out_amount=100)
        assert "new_account_high_volume" not in evaluate_rules(new_low_volume)

        old_high_volume = _features(account_age_days=1000, total_in_amount=6000, total_out_amount=0)
        assert "new_account_high_volume" not in evaluate_rules(old_high_volume)

        new_high_volume = _features(account_age_days=5, total_in_amount=6000, total_out_amount=0)
        assert "new_account_high_volume" in evaluate_rules(new_high_volume)


class TestRuleScore:
    def test_score_is_fraction_of_rules_triggered(self):
        smurfing_like = _features(in_degree=8, net_flow_ratio=0.02, total_in_amount=50000)
        score, triggered = rule_score(smurfing_like)
        assert score == len(triggered) / len(RULES)
        assert score > 0

    def test_score_is_zero_when_nothing_triggers(self):
        score, triggered = rule_score(_features())
        assert score == 0.0
        assert triggered == []

    def test_score_is_one_when_everything_triggers(self):
        everything = _features(
            in_degree=10, net_flow_ratio=0.0, total_in_amount=50000, total_out_amount=50000,
            velocity_1h=10, account_age_days=1,
        )
        score, triggered = rule_score(everything)
        assert score == 1.0
        assert len(triggered) == len(RULES)
