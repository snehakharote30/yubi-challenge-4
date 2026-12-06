"""End-to-end demo: python -m voiceaudit.run  (a full day = 100,000 calls)."""
from __future__ import annotations

import argparse
import json
import os
import time

from .bench import benchmark
from .judge import MockJudge
from .metrics import evaluate
from .pipeline import AuditPipeline
from .simulator import generate_calls, redeliver


def _table(title: str, m: dict) -> None:
    print(f"\n{title}")
    print(f"{'violation type':<24}{'TP':>6}{'FP':>6}{'FN':>6}{'precision':>11}{'recall':>9}")
    for k, v in m.items():
        print(f"{k:<24}{v['tp']:>6}{v['fp']:>6}{v['fn']:>6}{v['precision']:>11.3f}{v['recall']:>9.3f}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--calls", type=int, default=20_000)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default="results")
    args = ap.parse_args()

    t0 = time.perf_counter()
    calls = generate_calls(args.calls, seed=args.seed)
    delivered = redeliver(calls, rate=0.01)
    print(f"generated {len(calls)} calls ({len(delivered) - len(calls)} duplicate deliveries) "
          f"in {time.perf_counter() - t0:.1f}s")

    pipe = AuditPipeline(judge=MockJudge(), workers=1)
    results = pipe.run(delivered)
    s = pipe.stats
    print(f"audited {s.audited} unique calls, skipped {s.duplicates_skipped} duplicates, "
          f"judge reviewed {s.judged} ({s.judged / max(s.audited, 1):.1%}), judge errors {s.judge_errors}")
    assert s.audited == len(calls) == len(results), "exactly-once invariant violated"

    rules_only = evaluate(calls, results, sources=("rule",))
    combined = evaluate(calls, results)
    _table("Layer 1 only (deterministic rules)", rules_only)
    _table("Layer 1 + judge (mock heuristic judge)", combined)

    workers = sorted({1, os.cpu_count() or 1})
    bench = benchmark(calls, workers_list=workers)
    print("\nBenchmark", bench["environment"])
    for r in bench["runs"]:
        print(f"  workers={r['workers']}: {r['calls_per_s']:.0f} calls/s, "
              f"100k-call day in {r['full_day_100k_s']}s, stage-1 latency ms {r['stage1_latency_ms']}")

    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "metrics.json"), "w") as f:
        json.dump(dict(rules_only=rules_only, combined=combined), f, indent=2)
    with open(os.path.join(args.out, "benchmark.json"), "w") as f:
        json.dump(bench, f, indent=2)
    print(f"\nwrote {args.out}/metrics.json and {args.out}/benchmark.json")


if __name__ == "__main__":
    main()
