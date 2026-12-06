from helpers import call
from voiceaudit.metrics import evaluate
from voiceaudit.models import Violation
from voiceaudit.pipeline import AuditResult


def res(cid, *rids, src="rule"):
    return AuditResult(cid, tuple(Violation(cid, r, 0, 1, src) for r in rids), False, False, 0.0)


def test_precision_recall_math():
    calls = [call(cid="a", labels={"X"}), call(cid="b", labels={"X"}), call(cid="c")]
    m = evaluate(calls, [res("a", "X"), res("b"), res("c", "X")])
    assert (m["X"]["tp"], m["X"]["fp"], m["X"]["fn"]) == (1, 1, 1)
    assert m["X"]["precision"] == 0.5 and m["X"]["recall"] == 0.5


def test_source_filter():
    calls = [call(cid="a", labels={"X"})]
    r = [res("a", "X", src="judge")]
    assert evaluate(calls, r, sources=("rule",))["X"]["recall"] == 0.0
    assert evaluate(calls, r)["X"]["recall"] == 1.0
