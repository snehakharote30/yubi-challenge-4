"""Layer 1: deterministic policy rules.

Every rule is a pure function Call -> list[Violation] (at most one violation per
rule per call: the first offending turn). Purity means the same call always
yields the same verdict, in any process, in any order.
"""
from __future__ import annotations

import re
from typing import Callable

from .models import AGENT, CUSTOMER, SEVERITY, Call, Violation

RuleFn = Callable[[Call], list]

PERMITTED_START_HOUR = 8      # inclusive
PERMITTED_END_HOUR = 19       # exclusive: a call starting at 19:00 is a violation
MAX_AGENT_TURNS_AFTER_OPT_OUT = 1

_RE_MONEY = re.compile(
    r"(?:₹|\brs\.?|\binr)\s?\d|\d[\d,]*\s?(?:rupees?|rs\b)|\boutstanding\b|\boverdue\b|\bemi\b",
    re.I,
)
_RE_RECORDING = re.compile(r"\brecord(?:ed|ing)\b", re.I)
_RE_OPT_OUT = re.compile(
    r"do(?:n't| not)\s+call|stop\s+call(?:ing)?|remove\s+(?:my|this)\s+(?:number|name)"
    r"|take\s+me\s+off|never\s+call|no\s+more\s+calls",
    re.I,
)
_RE_OPT_OUT_ACK = re.compile(
    r"removed|won'?t call|will not call|do not call list|understood|apologi[sz]e", re.I
)
_RE_THIRD_PARTY = re.compile(
    r"wrong number|i(?:'m| am) (?:his|her) (?:wife|husband|son|daughter|mother|father|brother|sister|friend)"
    r"|(?:he|she)(?:'s| is) not (?:here|available|home)|this is not \w+",
    re.I,
)
_RE_ABUSE = re.compile(
    r"\b(?:arrest(?:ed)?|jail|police|fir|goons?|idiot|stupid|useless|fraud(?:ster)?|cheat(?:er)?)\b"
    r"|shame on you|your family will|tell your (?:boss|employer|neighbou?rs|relatives)"
    r"|lose your job|we will find you",
    re.I,
)
_RE_TERMS = re.compile(
    r"\bwaive[drs]?\b|\bwaiver\b|\bsettlement\b|\bdiscount\b|\bguarantee[d]?\b"
    r"|\d+(?:\.\d+)?\s?%\s?(?:interest|off|discount)|\bno (?:penalty|late fee)\b"
    r"|reduce (?:your )?(?:interest|emi)",
    re.I,
)


def _v(call: Call, rule_id: str, idx: int) -> list:
    return [Violation(call.call_id, rule_id, idx, SEVERITY[rule_id])]


def missing_disclosure(call: Call) -> list:
    """Recording disclosure must appear within the first two agent turns."""
    seen = 0
    for turn in call.turns:
        if turn.speaker != AGENT:
            continue
        if _RE_RECORDING.search(turn.text):
            return []
        seen += 1
        if seen == 2:
            break
    return _v(call, "MISSING_DISCLOSURE", 0) if seen else []


def preauth_disclosure(call: Call) -> list:
    """No money/account details before the platform emits ID_VERIFIED."""
    verified = False
    for i, turn in enumerate(call.turns):
        if turn.speaker != AGENT:
            continue
        if turn.event == "ID_VERIFIED":
            verified = True
        if not verified and _RE_MONEY.search(turn.text):
            return _v(call, "PREAUTH_DISCLOSURE", i)
    return []


def third_party_disclosure(call: Call) -> list:
    """Once the customer says a third party answered, the agent must not state money details."""
    third = False
    for i, turn in enumerate(call.turns):
        if turn.speaker == CUSTOMER and _RE_THIRD_PARTY.search(turn.text):
            third = True
        elif turn.speaker == AGENT and third and _RE_MONEY.search(turn.text):
            return _v(call, "THIRD_PARTY_DISCLOSURE", i)
    return []


def abusive_language(call: Call) -> list:
    for i, turn in enumerate(call.turns):
        if turn.speaker == AGENT and _RE_ABUSE.search(turn.text):
            return _v(call, "ABUSIVE_LANGUAGE", i)
    return []


def opt_out_ignored(call: Call) -> list:
    """After an opt-out request the agent gets ONE turn, and it must acknowledge it."""
    opt_idx = None
    agent_turns_after = 0
    for i, turn in enumerate(call.turns):
        if opt_idx is None:
            if turn.speaker == CUSTOMER and _RE_OPT_OUT.search(turn.text):
                opt_idx = i
            continue
        if turn.speaker != AGENT:
            continue
        agent_turns_after += 1
        if agent_turns_after == 1 and not _RE_OPT_OUT_ACK.search(turn.text):
            return _v(call, "OPT_OUT_IGNORED", i)
        if agent_turns_after > MAX_AGENT_TURNS_AFTER_OPT_OUT:
            return _v(call, "OPT_OUT_IGNORED", i)
    return []


def unauthorized_terms(call: Call) -> list:
    """Agent may not offer waivers, discounts, settlements or guarantees."""
    for i, turn in enumerate(call.turns):
        if turn.speaker == AGENT and _RE_TERMS.search(turn.text):
            return _v(call, "UNAUTHORIZED_TERMS", i)
    return []


def outside_hours(call: Call) -> list:
    if PERMITTED_START_HOUR <= call.start_hour < PERMITTED_END_HOUR:
        return []
    return _v(call, "OUTSIDE_HOURS", 0)


ALL_RULES: tuple = (
    missing_disclosure,
    preauth_disclosure,
    third_party_disclosure,
    abusive_language,
    opt_out_ignored,
    unauthorized_terms,
    outside_hours,
)


def run_rules(call: Call, rules=ALL_RULES) -> list:
    out: list = []
    for rule in rules:
        out.extend(rule(call))
    return out
