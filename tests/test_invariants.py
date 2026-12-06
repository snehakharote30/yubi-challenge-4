"""System invariants I1-I4 (see pipeline.py) plus end-to-end properties."""
import random

from helpers import A, call
from voiceaudit.judge import MockJudge
from voiceaudit.metrics import evaluate
from voiceaudit.models import Call
from voiceaudit.pipeline import AuditPipeline
from voiceaudit.rules import ALL_RULES
from voiceaudit.simulator import generate_calls, redeliver

CALLS = generate_calls(1500, seed=11)


def test_I1_each_call_audited_exactly_once_despite_duplicates():
    counter = {}

    def counting_rule(c: Call):
        counter[c.call_id] = counter.get(c.call_id, 0) + 1
        return []

    delivered = redeliver(CALLS, rate=0.5)             # heavy redelivery
    pipe = AuditPipeline(rules=(counting_rule,), workers=1)
    results = pipe.run(delivered)
    assert len(results) == len(CALLS)
    assert set(counter) == {c.call_id for c in CALLS}
    assert max(counter.values()) == 1                  # never audited twice
    assert pipe.stats.duplicates_skipped == len(delivered) - len(CALLS)


def test_I1_idempotent_across_separate_runs():
    pipe = AuditPipeline(judge=MockJudge())
    r1 = pipe.run(CALLS[:300])
    r2 = pipe.run(CALLS[:300])
    assert r1 == r2 and pipe.stats.audited == 300


def test_I2_order_independent():
    shuffled = list(CALLS)
    random.Random(1).shuffle(shuffled)
    a = AuditPipeline(judge=MockJudge()).run(CALLS)
    b = AuditPipeline(judge=MockJudge()).run(shuffled)
    assert a == b


def test_I2_worker_count_independent():
    a = AuditPipeline(judge=MockJudge(), workers=1, chunk=200).run(CALLS)
    b = AuditPipeline(judge=MockJudge(), workers=2, chunk=200).run(CALLS)
    assert a == b


class ExplodingJudge:
    def review(self, c):
        raise RuntimeError("LLM provider down")


def test_I3_judge_failure_does_not_lose_calls_or_rule_verdicts():
    base = AuditPipeline().run(CALLS)
    pipe = AuditPipeline(judge=ExplodingJudge())
    out = pipe.run(CALLS)
    assert len(out) == len(CALLS)
    assert [r.violations for r in out] == [r.violations for r in base]   # rule verdicts intact
    assert pipe.stats.judge_errors == pipe.stats.judged > 0
    assert all(r.judge_error for r in out if r.judged)


class LyingJudge:
    """Returns violations for the wrong call and with out-of-range indices."""
    def review(self, c):
        from voiceaudit.models import Violation
        return [Violation("SOMEONE-ELSE", "ABUSIVE_LANGUAGE", 0, 3, "judge"),
                Violation(c.call_id, "ABUSIVE_LANGUAGE", 10_000, 3, "judge")]


def test_I4_violations_always_point_at_real_turns_of_their_own_call():
    out = AuditPipeline(judge=LyingJudge(), sample_rate=1.0).run(CALLS)
    by_id = {c.call_id: c for c in CALLS}
    for r in out:
        for v in r.violations:
            assert v.call_id == r.call_id
            assert 0 <= v.turn_idx < len(by_id[r.call_id].turns)


def test_no_false_positives_on_unflagged_ground_truth_calls():
    out = AuditPipeline(judge=MockJudge()).run(CALLS)
    truth = {c.call_id: c.labels for c in CALLS}
    for r in out:
        if not truth[r.call_id]:
            assert r.violations == ()


def test_deterministic_layer_has_perfect_precision_and_high_recall_on_covered_types():
    out = AuditPipeline().run(CALLS)
    m = evaluate(CALLS, out, sources=("rule",))
    for k in ("MISSING_DISCLOSURE", "PREAUTH_DISCLOSURE", "THIRD_PARTY_DISCLOSURE",
              "OPT_OUT_IGNORED", "OUTSIDE_HOURS"):
        assert m[k]["precision"] == 1.0 and m[k]["recall"] == 1.0, k


def test_judge_layer_adds_recall_on_held_out_violation_type():
    out = AuditPipeline(judge=MockJudge()).run(CALLS)
    rules_only = evaluate(CALLS, out, sources=("rule",))["PRESSURE_TACTIC"]
    combined = evaluate(CALLS, out)["PRESSURE_TACTIC"]
    assert rules_only["recall"] == 0.0            # no deterministic rule exists for it
    assert combined["recall"] > 0.5 and combined["precision"] == 1.0


def test_unknown_unknowns_are_reported_honestly_not_hidden():
    """Novel phrasing unseen by both layers must show up as false negatives."""
    c = call(A("Hello, this is a recorded line."), A("I'd really hate for this to get ugly for you."),
             labels={"PRESSURE_TACTIC"})
    out = AuditPipeline(judge=MockJudge(), sample_rate=1.0).run([c])
    assert evaluate([c], out)["PRESSURE_TACTIC"]["fn"] == 1


def test_all_rules_survive_adversarial_inputs():
    weird = ["", " ", "\x00\x00", "₹" * 5000, "a" * 100_000, "🙂 " * 500, "ARREST\n\tpolice", "DO NOT CALL"]
    for w in weird:
        c = call(A(w), A(w))
        for rule in ALL_RULES:
            rule(c)       # must not raise
