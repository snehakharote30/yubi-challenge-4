from voiceaudit.rules import run_rules
from voiceaudit.simulator import generate_calls, make_call, redeliver


def test_generation_is_deterministic_and_order_independent():
    a = generate_calls(300, seed=1)
    b = generate_calls(300, seed=1)
    assert a == b
    assert make_call(1, 123) == a[123]


def test_different_seeds_differ():
    assert generate_calls(50, seed=1) != generate_calls(50, seed=2)


def test_violation_rate_close_to_target():
    calls = generate_calls(5000, seed=3, violation_rate=0.06, hard_negative_rate=0.0)
    rate = sum(1 for c in calls if c.labels) / len(calls)
    assert 0.045 < rate < 0.075


def test_clean_and_hard_negative_calls_have_zero_rule_false_positives():
    calls = generate_calls(5000, seed=5, violation_rate=0.0, hard_negative_rate=0.5)
    assert all(not c.labels for c in calls)
    assert [c.call_id for c in calls if run_rules(c)] == []


def test_redelivery_duplicates_calls_but_keeps_ids_valid():
    calls = generate_calls(500, seed=2)
    out = redeliver(calls, rate=0.2)
    assert len(out) > len(calls)
    assert {c.call_id for c in out} == {c.call_id for c in calls}
