from __future__ import annotations

from dataclasses import dataclass

AGENT = "agent"
CUSTOMER = "customer"

# Severity: 1 = minor, 2 = serious, 3 = critical (regulatory / customer harm)
SEVERITY = {
    "MISSING_DISCLOSURE": 2,
    "PREAUTH_DISCLOSURE": 3,
    "THIRD_PARTY_DISCLOSURE": 3,
    "ABUSIVE_LANGUAGE": 3,
    "OPT_OUT_IGNORED": 3,
    "UNAUTHORIZED_TERMS": 3,
    "OUTSIDE_HOURS": 2,
    "PRESSURE_TACTIC": 2,
}


@dataclass(frozen=True)
class Turn:
    speaker: str                 # AGENT or CUSTOMER
    text: str
    event: str | None = None     # platform event, e.g. "ID_VERIFIED"


@dataclass(frozen=True)
class Call:
    call_id: str
    start_hour: int              # customer-local hour of day, 0-23
    turns: tuple[Turn, ...]
    labels: frozenset[str] = frozenset()   # ground truth; only the simulator sets this


@dataclass(frozen=True)
class Violation:
    call_id: str
    rule_id: str
    turn_idx: int
    severity: int
    source: str = "rule"         # "rule" (deterministic) or "judge" (second layer)
