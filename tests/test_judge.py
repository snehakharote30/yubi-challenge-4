import json

from helpers import A, C, call
from voiceaudit.judge import LLMJudge, MockJudge, sampled, suspicion_score

DISC = A("Hello, this call is recorded.")


def test_mock_judge_catches_held_out_pressure():
    c = call(DISC, A("This is your final chance."))
    assert [v.rule_id for v in MockJudge().review(c)] == ["PRESSURE_TACTIC"]
    assert suspicion_score(c) >= 1


def test_llm_judge_valid_output_parsed():
    c = call(DISC, A("Do it or else."))
    j = LLMJudge(transport=lambda p: json.dumps([{"rule_id": "PRESSURE_TACTIC", "turn_idx": 1}]))
    out = j.review(c)
    assert len(out) == 1 and out[0].source == "judge" and out[0].turn_idx == 1


def test_llm_judge_output_is_never_trusted():
    c = call(DISC, A("hello"))
    hostile = [
        "not json at all", "null", "{}", "[1, 2]",
        json.dumps([{"rule_id": "MADE_UP_RULE", "turn_idx": 0}]),     # unknown rule
        json.dumps([{"rule_id": "ABUSIVE_LANGUAGE", "turn_idx": 99}]),  # out of range
        json.dumps([{"rule_id": "ABUSIVE_LANGUAGE", "turn_idx": -1}]),
        json.dumps([{"rule_id": "ABUSIVE_LANGUAGE", "turn_idx": True}]),
        json.dumps([{"rule_id": "ABUSIVE_LANGUAGE"}]),
    ]
    for raw in hostile:
        assert LLMJudge(transport=lambda p, r=raw: r).review(c) == []


def test_sampling_is_deterministic_and_near_rate():
    ids = [f"C-{i}" for i in range(20000)]
    first = [sampled(i, 0.05) for i in ids]
    assert first == [sampled(i, 0.05) for i in ids]
    assert 0.04 < sum(first) / len(ids) < 0.06
    assert not any(sampled(i, 0.0) for i in ids[:500])
