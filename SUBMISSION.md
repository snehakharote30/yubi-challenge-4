# Problem 4 – AI Voice Agent Safety & Invariant Verification

**Candidate Name:** Sneha Bhushan Kharote
**Institution & Roll Identifier:** VIT Bhopal | 23BAI10389
**GitHub Repository Link:** https://github.com/snehakharote30/yubi-challenge-4
**Target Commit Hash:** the commit submitted in the form (latest commit on main)

## 1. Problem Definition
Autonomous voice agents place ~100,000 calls/day. We need a system that audits every call against policy and safety rules, reports violations with evidence (call, turn, severity), and stays correct under duplicates, failures and adversarial phrasing. I scoped it to a loan-repayment-reminder agent, where breaches (threats, disclosing debt to a third party, ignoring opt-outs) carry regulatory risk.

## 2. Solution Approach with use case
1. The platform delivers a finished call transcript (turns, platform events, local start hour).
2. Every call is deduplicated by `call_id`, then checked by 7 deterministic rules.
3. Calls that are flagged, look suspicious, or fall in a 2% hash sample go to a second-layer judge for violations the rules cannot express.
4. Compliance staff receive a violation list per call and per-type precision/recall.

Trade-offs: rules on 100% of calls (cheap, explainable, auditable) versus an LLM on ~7.5% (costly, probabilistic). Fail-open on judge errors (the call keeps its rule verdicts and is flagged for retry) rather than blocking the stream.

## 3. User Interface
CLI report only: per-type TP/FP/FN, precision, recall, throughput and latency; JSON in `results/`. A UI was out of scope for the time available.

## 4. System Architecture & Technical Approach
Each rule is a pure function `Call -> [Violation]`; a call is audited as a finite scan over its turns (e.g. a small state machine: `verified` flips on the platform's `ID_VERIFIED` event, `opt_out` starts a one-agent-turn budget). Pure functions make verdicts reproducible and process-pool safe. Stage 1 is CPU-bound (process pool, chunked); stage 2 is I/O-bound (thread pool). Routing uses a loose regex pre-filter (high recall) plus deterministic `blake2b(call_id)` sampling, which gives reproducible coverage of unknown unknowns. Judge output is untrusted and validated against the rule taxonomy and turn bounds.

## 5. Invariants, Concurrency & Edge Conditions
- **I1** every distinct call is audited exactly once, even under 50% redelivery (tested with a counting rule).
- **I2** results are identical for any input order and worker count (1 vs 2 processes).
- **I3** judge outage never loses a call or its rule verdicts.
- **I4** every violation references a real turn of its own call, even with a hostile judge.
- Edge cases tested: empty and customer-only calls, boundary hours (7/8/18/19), word-boundary false positives, customers saying "police"/"fraud" (must not flag), correctly handled opt-outs/third parties (hard negatives), 100k-character and null-byte inputs, malformed or hostile judge JSON.

## 6. Empirical Benchmarks
Environment: Windows 11, Python 3.13.3, 12 logical CPUs. Full-day figures use 100,000 synthetic calls (seed 7, 1% duplicate deliveries, 6% violation rate, 8% hard negatives); the default `make run` audits a 20,000-call sample.
- Throughput on 100,000 calls: 1,041 calls/s on 1 worker (96.1 s for a full day) and 2,644 calls/s on 12 workers (37.8 s). Stage-1 latency, 1 worker: p50 0.65 ms, p95 1.85 ms, p99 6.92 ms.
- Precision 1.000 on every type (0 false positives on 100k calls). Deterministic layer alone: recall 1.000 on five rule types, but ABUSIVE_LANGUAGE 0.746, UNAUTHORIZED_TERMS 0.713, PRESSURE_TACTIC 0.000. With the judge: micro-recall 0.828 to 0.960, PRESSURE_TACTIC 0.740.

**Caveat:** the data is synthetic and I wrote both the simulator and the mock judge, so these figures validate the pipeline, not real-world accuracy. I therefore added phrasings unseen by both layers, which stay undetected (remaining false negatives: 267). The live LLM judge was not run in the benchmark.

## 7. Trade-Off Analysis & Scalability Limits
Regex rules are fast and explainable but brittle to paraphrase and to ASR errors; the judge fixes recall at a cost in latency and money. At 10x (1M calls/day, ~12 calls/s average) the rules still use under 1% of one core; the bottleneck becomes (a) LLM judge throughput/cost, (b) ingestion and the in-memory dedupe set. Remediation: partition a queue (e.g. Kafka) by `call_id`, stateless workers, dedupe via a unique-key store (Redis/Postgres), async batched judge calls with rate limits and a daily budget, adaptive sampling when budget is tight.

## 8. AI Assistance Audit Log
Tools: Claude (Anthropic) was used only when I was not able to solve the error. I write the initial code and tests, and draft this document. I ran and verified everything on my own machine (Windows 11, Python 3.13), reviewed the code, and can explain each rule, the pipeline invariants and the trade-offs.
- **Flaw 1:** the first determinism test (I2) failed because the AI included wall-clock `rule_ms` in `AuditResult` equality. Diagnosis: timing differs per run. Fix: `field(compare=False)` since timing is metadata, not a verdict.
- **Flaw 2:** the first benchmark reported recall 1.000 because the judge's patterns and the simulator's phrases were identical (circular evaluation). Fix: added unseen paraphrases, which surfaced honest false negatives.
