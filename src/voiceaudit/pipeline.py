"""Audit pipeline: exactly-once, deterministic, judge failures isolated.

Stage 1 (CPU-bound, process pool): deterministic rules + routing decision.
Stage 2 (I/O-bound, thread pool):  judge, only for routed calls.

Invariants (enforced by tests/test_invariants.py):
  I1 every distinct call_id is audited exactly once, however often it is delivered
  I2 output is identical for any input order and any worker count
  I3 a judge failure never loses a call or its rule verdicts (fail-open, flagged)
  I4 every reported violation points at a real turn of its own call
"""
from __future__ import annotations

import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from dataclasses import dataclass, field

from .judge import sampled, suspicion_score
from .models import Call, Violation
from .rules import ALL_RULES, run_rules


@dataclass(frozen=True)
class AuditResult:
    call_id: str
    violations: tuple
    judged: bool
    judge_error: bool
    rule_ms: float = field(compare=False)   # timing metadata is not part of the verdict


@dataclass
class PipelineStats:
    submitted: int = 0
    duplicates_skipped: int = 0
    audited: int = 0
    judged: int = 0
    judge_errors: int = 0


def _stage1_chunk(args):
    calls, rules, sample_rate = args
    out = []
    for c in calls:
        t0 = time.perf_counter()
        v = run_rules(c, rules)
        routed = bool(v) or suspicion_score(c) > 0 or sampled(c.call_id, sample_rate)
        out.append((v, (time.perf_counter() - t0) * 1000.0, routed))
    return out


def _sanitize(call: Call, violations) -> list:
    return [v for v in violations
            if isinstance(v, Violation) and v.call_id == call.call_id
            and 0 <= v.turn_idx < max(len(call.turns), 1)]


class AuditPipeline:
    def __init__(self, rules=ALL_RULES, judge=None, sample_rate: float = 0.02,
                 workers: int = 1, judge_workers: int = 8, chunk: int = 1000):
        self.rules, self.judge = tuple(rules), judge
        self.sample_rate, self.workers = sample_rate, max(1, workers)
        self.judge_workers, self.chunk = judge_workers, chunk
        self.stats = PipelineStats()
        self._done: dict = {}

    # -- stage 1 ---------------------------------------------------------
    def _stage1(self, calls: list) -> list:
        chunks = [(calls[i:i + self.chunk], self.rules, self.sample_rate)
                  for i in range(0, len(calls), self.chunk)]
        if self.workers == 1 or len(chunks) == 1:
            parts = [_stage1_chunk(c) for c in chunks]
        else:
            with ProcessPoolExecutor(max_workers=self.workers) as ex:
                parts = list(ex.map(_stage1_chunk, chunks))
        return [row for part in parts for row in part]

    # -- stage 2 ---------------------------------------------------------
    def _judge_one(self, call: Call):
        try:
            return _sanitize(call, self.judge.review(call)), False
        except Exception:                      # I3: isolate judge failures
            return [], True

    def run(self, calls) -> list:
        fresh, ids = [], set()
        for c in calls:
            self.stats.submitted += 1
            ids.add(c.call_id)
            if c.call_id in self._done:
                self.stats.duplicates_skipped += 1
                continue
            self._done[c.call_id] = None       # reserve: later duplicates are skipped (I1)
            fresh.append(c)
        fresh.sort(key=lambda c: c.call_id)    # I2: canonical order

        rows = self._stage1(fresh)
        routed_idx = [i for i, r in enumerate(rows) if r[2]] if self.judge else []
        judged: dict = {}
        if routed_idx:
            with ThreadPoolExecutor(max_workers=self.judge_workers) as ex:
                for i, res in zip(routed_idx, ex.map(lambda i: self._judge_one(fresh[i]), routed_idx)):
                    judged[i] = res

        for i, call in enumerate(fresh):
            v, ms, _ = rows[i]
            jv, jerr = judged.get(i, ([], False))
            have = {x.rule_id for x in v}
            merged = v + [x for x in jv if x.rule_id not in have]
            merged.sort(key=lambda x: (x.turn_idx, x.rule_id, x.source))
            self._done[call.call_id] = AuditResult(
                call.call_id, tuple(merged), i in judged, jerr, ms)
            self.stats.audited += 1
        self.stats.judged += len(judged)
        self.stats.judge_errors += sum(1 for _, e in judged.values() if e)
        return [self._done[k] for k in sorted(ids)]
