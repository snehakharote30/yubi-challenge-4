from __future__ import annotations

import os
import platform
import sys
import time

from .judge import MockJudge
from .pipeline import AuditPipeline


def percentile(sorted_vals: list, p: float) -> float:
    if not sorted_vals:
        return 0.0
    k = min(len(sorted_vals) - 1, max(0, round(p / 100 * (len(sorted_vals) - 1))))
    return sorted_vals[k]


def environment() -> dict:
    return dict(python=sys.version.split()[0], platform=platform.platform(),
                cpu_count=os.cpu_count())


def benchmark(calls: list, workers_list=(1,), sample_rate: float = 0.02) -> dict:
    out = {"environment": environment(), "calls": len(calls), "runs": []}
    for w in workers_list:
        pipe = AuditPipeline(judge=MockJudge(), workers=w, sample_rate=sample_rate)
        t0 = time.perf_counter()
        results = pipe.run(calls)
        wall = time.perf_counter() - t0
        ms = sorted(r.rule_ms for r in results)
        out["runs"].append(dict(
            workers=w, wall_s=round(wall, 3),
            calls_per_s=round(len(results) / wall, 1),
            full_day_100k_s=round(100_000 / (len(results) / wall), 1),
            stage1_latency_ms=dict(p50=round(percentile(ms, 50), 4),
                                   p95=round(percentile(ms, 95), 4),
                                   p99=round(percentile(ms, 99), 4),
                                   max=round(ms[-1], 4)),
            judged=pipe.stats.judged, judged_share=round(pipe.stats.judged / len(results), 4),
        ))
    return out
