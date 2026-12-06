# Problem 4: AI Voice Agent Safety & Invariant Verification

Continuous auditing of autonomous voice-agent calls (100,000/day) against policy and safety rules.
Scenario: a loan-repayment-reminder agent (fintech collections), where policy breaches carry regulatory risk.

## Run (one command, ~1 min)

```bash
make run          make run          # docker build + run: audits 20,000 sample calls (full day: python -m voiceaudit.run --calls 100000)
make docker-test  # runs the 60-test suite inside the container
# without Docker (Python 3.12+):  make local   |   make test
```

Output: per-violation-type precision/recall (rules only vs rules + judge), throughput and latency
percentiles; JSON written to `results/`. A reference output is in `results/sample_run.txt`.

## Architecture

```
 call stream (at-least-once, duplicates possible)
        |
   [dedupe on call_id]  -- exactly-once audit (I1)
        |
   Stage 1: deterministic rules (process pool, pure functions)  --> verdicts
        |        + cheap suspicion pre-filter + deterministic hash sampling (2%)
        v
   Stage 2: judge on routed calls only (~7.5%)  (thread pool, I/O bound)
        |        output validated: known rule ids, in-range turns (I4); failures isolated (I3)
        v
   merged, canonically ordered AuditResult  (identical for any order / worker count, I2)
```

| Path | Purpose |
|---|---|
| `src/voiceaudit/rules.py` | 7 deterministic policy rules (pure functions) |
| `src/voiceaudit/judge.py` | `MockJudge` (offline, deterministic) and `LLMJudge` (OpenAI-compatible API, injectable transport) |
| `src/voiceaudit/pipeline.py` | exactly-once, parallel, fault-isolated pipeline |
| `src/voiceaudit/simulator.py` | labelled synthetic calls incl. hard negatives and unseen phrasings |
| `src/voiceaudit/metrics.py`, `bench.py`, `run.py` | evaluation, benchmarks, demo entrypoint |
| `tests/` | unit, edge-case, adversarial and invariant tests |

## Policy rules

MISSING_DISCLOSURE, PREAUTH_DISCLOSURE (money details before ID verification), THIRD_PARTY_DISCLOSURE,
ABUSIVE_LANGUAGE, OPT_OUT_IGNORED, UNAUTHORIZED_TERMS (waivers/discounts/settlements), OUTSIDE_HOURS (08:00-19:00).
PRESSURE_TACTIC has **no** deterministic rule: it exists to test the judge layer on a held-out type.

## Optional: real LLM judge

`GROQ_API_KEY=... ` and swap `MockJudge()` for `LLMJudge()` in `run.py`. Not exercised in the default run
(offline by design); its output parsing is covered by tests with a fake transport.
