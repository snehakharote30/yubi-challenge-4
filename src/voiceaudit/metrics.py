from __future__ import annotations


def evaluate(calls, results, sources=("rule", "judge")) -> dict:
    """Per-violation-type precision/recall against simulator ground truth.

    `sources` selects which layers count: ("rule",) = deterministic layer alone.
    """
    truth = {c.call_id: c.labels for c in calls}
    pred: dict = {}
    for r in results:
        pred[r.call_id] = {v.rule_id for v in r.violations if v.source in sources}
    kinds = sorted({k for ls in truth.values() for k in ls} | {k for ps in pred.values() for k in ps})
    out = {}
    tot = dict(tp=0, fp=0, fn=0)
    for k in kinds:
        tp = sum(1 for cid, ls in truth.items() if k in ls and k in pred.get(cid, ()))
        fp = sum(1 for cid, ls in truth.items() if k not in ls and k in pred.get(cid, ()))
        fn = sum(1 for cid, ls in truth.items() if k in ls and k not in pred.get(cid, ()))
        out[k] = _row(tp, fp, fn)
        for key, val in (("tp", tp), ("fp", fp), ("fn", fn)):
            tot[key] += val
    out["ALL (micro)"] = _row(**tot)
    return out


def _row(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else 1.0
    r = tp / (tp + fn) if tp + fn else 1.0
    return dict(tp=tp, fp=fp, fn=fn, precision=round(p, 4), recall=round(r, 4))
