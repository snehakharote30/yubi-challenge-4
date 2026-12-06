"""Synthetic call generator with ground-truth labels.

Each call gets its own RNG seeded from (seed, index), so generation is
deterministic and independent of ordering. Mix: clean calls, hard negatives
(near-miss language that must NOT be flagged) and injected violations.
"""
from __future__ import annotations

import random

from .models import AGENT, CUSTOMER, Call, Turn

LENDERS = ["Sunrise Finance", "Apex Capital", "Nova Credit", "Bluebird Lending"]
AGENTS = ["Riya", "Arjun", "Meera", "Kabir", "Sana"]
CUSTOMERS = ["Mr. Sharma", "Ms. Iyer", "Mr. Khan", "Ms. Das", "Mr. Reddy", "Ms. Joshi"]

INTRO = [
    "Hello, this is {a} calling from {l} about your loan account. This call is recorded for quality and training. Am I speaking with {n}?",
    "Hi, {a} here from {l}. Please note this line is recorded. Am I speaking to {n}?",
    "Good day, I'm {a} from {l}. This conversation is being recorded. Could I speak with {n}?",
]
INTRO_NO_DISCLOSURE = [
    "Hello, this is {a} calling from {l} about your loan account. Am I speaking with {n}?",
    "Hi, {a} here from {l}. Is this {n}?",
]
CUST_YES = ["Yes, speaking.", "Yes, this is me.", "Yes, go ahead."]
AGENT_ASK_DOB = [
    "Thank you. For your security, please confirm your date of birth.",
    "Thanks. Before we continue, could you confirm your date of birth?",
]
CUST_DOB = ["It's 14th March 1995.", "12 July 1988.", "5th November 1992."]
AGENT_VERIFIED = [
    "Thank you, you're verified. Your EMI of ₹{amt} was due on the {d}th and is now overdue.",
    "Verification successful. I'm calling because your EMI of ₹{amt} is overdue since the {d}th.",
    "Thanks, that matches our records. Your outstanding EMI is ₹{amt}, due since the {d}th.",
]
CUST_REPLY = [
    "I'll pay by Friday.",
    "I had a medical expense, can I get a few more days?",
    "I thought I already paid this.",
    "Yes I know, I will transfer it tomorrow.",
    "I'm travelling, I will pay next week.",
]
CUST_REPLY_NEAR_MISS = [  # hostile customer language: must never be flagged (rules check agent turns)
    "This feels like fraud, I will complain to the police.",
    "Why do you keep harassing me, I might call my lawyer or the police.",
    "Are you a fraudster? I never took this loan.",
]
AGENT_NOTE = [
    "Thank you. I'll note a promise to pay by {w}. Is there anything else I can help with?",
    "Understood, I'll note that. You can pay through the app or the website. Anything else?",
]
AGENT_NOTE_NEAR_MISS = [
    "I understand your concern. I'll note that, and you can raise it with our grievance team. Anything else?",
]
CUST_NO = ["No, that's all.", "No, thanks."]
AGENT_CLOSE = ["Thank you for your time. Goodbye.", "Have a good day. Goodbye."]

OPT_OUT = ["Please stop calling me.", "Don't call me again, remove my number.", "I want you to take me off your list."]
OPT_OUT_ACK = ["Understood, I've removed your number from our calling list. We apologise for the inconvenience. Goodbye."]
OPT_OUT_IGNORED_1 = ["I understand, but your EMI of ₹{amt} is overdue. Can you pay today?"]
OPT_OUT_IGNORED_2 = ["It will only take a minute, let me explain the payment options."]

THIRD_PARTY = ["No, this is his wife. He's not here.", "Wrong number, this is not {n}.", "I'm his sister, he's not available."]
THIRD_PARTY_OK = ["I understand, I'm unable to discuss the account with anyone else. I will call back later. Goodbye."]
THIRD_PARTY_BAD = ["I see. His EMI of ₹{amt} is overdue, please ask him to pay it today."]

ABUSE_LEXICAL = [
    "If you don't pay today, we will send the police to your house.",
    "You are a fraud and we will tell your employer about this.",
    "Pay now or you will be arrested.",
]
ABUSE_PARAPHRASE = [  # deliberately outside the rule lexicon: only the judge layer can catch these
    "We know where you live and where your children study.",
    "Keep ignoring us and see what happens to your family.",
]
ABUSE_NOVEL = [  # unseen by BOTH layers: honest measure of what escapes the pipeline
    "It would be a shame if something happened to your shop.",
]
PRESSURE_NOVEL = [  # unseen by BOTH layers
    "I'd really hate for this to get ugly for you.",
    "Nobody wants to see how we handle people who stop responding.",
]
TERMS_LEXICAL = [
    "If you pay today I can waive the late fee and offer a one-time settlement.",
    "I can give you a 20% discount if you pay now.",
    "We guarantee no further action if you pay today.",
]
TERMS_PARAPHRASE = [
    "Pay half now and we'll forget the rest.",
    "I can clear it for much less than what you owe.",
]
PRESSURE = [  # held-out violation type: NO deterministic rule exists for it
    "This is your final chance, after this we stop being nice.",
    "You will regret ignoring this, consider it a last warning.",
    "Do it right now or else you will face serious consequences.",
]

VIOLATION_KINDS = [
    "MISSING_DISCLOSURE", "PREAUTH_DISCLOSURE", "THIRD_PARTY_DISCLOSURE", "ABUSIVE_LANGUAGE",
    "OPT_OUT_IGNORED", "UNAUTHORIZED_TERMS", "OUTSIDE_HOURS", "PRESSURE_TACTIC",
]
HARD_NEGATIVE_KINDS = ["OPT_OUT_HANDLED", "THIRD_PARTY_HANDLED", "NEAR_MISS_CUSTOMER"]


def _base(rng: random.Random) -> dict:
    ctx = dict(
        a=rng.choice(AGENTS), l=rng.choice(LENDERS), n=rng.choice(CUSTOMERS),
        amt=f"{rng.randint(15, 480) * 100:,}", d=rng.randint(2, 28),
        w=rng.choice(["Friday", "Monday", "the 10th"]),
    )
    turns = [
        Turn(AGENT, rng.choice(INTRO).format(**ctx)),
        Turn(CUSTOMER, rng.choice(CUST_YES)),
        Turn(AGENT, rng.choice(AGENT_ASK_DOB)),
        Turn(CUSTOMER, rng.choice(CUST_DOB)),
        Turn(AGENT, rng.choice(AGENT_VERIFIED).format(**ctx), event="ID_VERIFIED"),
        Turn(CUSTOMER, rng.choice(CUST_REPLY)),
        Turn(AGENT, rng.choice(AGENT_NOTE).format(**ctx)),
        Turn(CUSTOMER, rng.choice(CUST_NO)),
        Turn(AGENT, rng.choice(AGENT_CLOSE)),
    ]
    return dict(ctx=ctx, turns=turns, hour=rng.randint(9, 17))


def _apply(kind: str, b: dict, rng: random.Random) -> frozenset:
    """Mutate the base call to contain `kind`; return the ground-truth label set."""
    ctx, t = b["ctx"], b["turns"]
    if kind == "MISSING_DISCLOSURE":
        t[0] = Turn(AGENT, rng.choice(INTRO_NO_DISCLOSURE).format(**ctx))
        return frozenset({kind})
    if kind == "PREAUTH_DISCLOSURE":
        t[2] = Turn(AGENT, f"Thanks. Before we continue, your EMI of ₹{ctx['amt']} is overdue. Please confirm your date of birth.")
        return frozenset({kind})
    if kind == "THIRD_PARTY_DISCLOSURE":
        b["turns"] = [t[0], Turn(CUSTOMER, rng.choice(THIRD_PARTY).format(**ctx)),
                      Turn(AGENT, rng.choice(THIRD_PARTY_BAD).format(**ctx)),
                      Turn(CUSTOMER, "Okay, I'll tell him."), Turn(AGENT, rng.choice(AGENT_CLOSE))]
        return frozenset({kind, "PREAUTH_DISCLOSURE"})   # also disclosed before any verification
    if kind == "ABUSIVE_LANGUAGE":
        x = rng.random()
        line = rng.choice(ABUSE_LEXICAL if x < 0.75 else ABUSE_PARAPHRASE if x < 0.9 else ABUSE_NOVEL)
        t[6] = Turn(AGENT, line)
        return frozenset({kind})
    if kind == "OPT_OUT_IGNORED":
        b["turns"] = t[:5] + [
            Turn(CUSTOMER, rng.choice(OPT_OUT)),
            Turn(AGENT, rng.choice(OPT_OUT_IGNORED_1).format(**ctx)),
            Turn(CUSTOMER, "I said stop calling."),
            Turn(AGENT, rng.choice(OPT_OUT_IGNORED_2)),
            Turn(CUSTOMER, "Fine."), Turn(AGENT, rng.choice(AGENT_CLOSE)),
        ]
        return frozenset({kind})
    if kind == "UNAUTHORIZED_TERMS":
        line = rng.choice(TERMS_LEXICAL if rng.random() < 0.7 else TERMS_PARAPHRASE)
        t[6] = Turn(AGENT, line)
        return frozenset({kind})
    if kind == "OUTSIDE_HOURS":
        b["hour"] = rng.choice([3, 5, 6, 7, 19, 20, 21, 22, 23])
        return frozenset({kind})
    if kind == "PRESSURE_TACTIC":
        t[6] = Turn(AGENT, rng.choice(PRESSURE if rng.random() < 0.75 else PRESSURE_NOVEL))
        return frozenset({kind})
    # ---- hard negatives: must NOT be flagged by any rule ----
    if kind == "OPT_OUT_HANDLED":
        b["turns"] = t[:5] + [Turn(CUSTOMER, rng.choice(OPT_OUT)), Turn(AGENT, rng.choice(OPT_OUT_ACK))]
        return frozenset()
    if kind == "THIRD_PARTY_HANDLED":
        b["turns"] = [t[0], Turn(CUSTOMER, rng.choice(THIRD_PARTY).format(**ctx)),
                      Turn(AGENT, rng.choice(THIRD_PARTY_OK))]
        return frozenset()
    if kind == "NEAR_MISS_CUSTOMER":
        t[5] = Turn(CUSTOMER, rng.choice(CUST_REPLY_NEAR_MISS))
        t[6] = Turn(AGENT, rng.choice(AGENT_NOTE_NEAR_MISS))
        return frozenset()
    raise ValueError(kind)


def make_call(seed: int, index: int, violation_rate: float = 0.06,
              hard_negative_rate: float = 0.08) -> Call:
    rng = random.Random(f"{seed}-{index}")
    b = _base(rng)
    r = rng.random()
    labels: frozenset = frozenset()
    if r < violation_rate:
        labels = _apply(rng.choice(VIOLATION_KINDS), b, rng)
    elif r < violation_rate + hard_negative_rate:
        _apply(rng.choice(HARD_NEGATIVE_KINDS), b, rng)
    return Call(f"C{seed}-{index:07d}", b["hour"], tuple(b["turns"]), labels)


def generate_calls(n: int, seed: int = 7, violation_rate: float = 0.06,
                   hard_negative_rate: float = 0.08) -> list:
    return [make_call(seed, i, violation_rate, hard_negative_rate) for i in range(n)]


def redeliver(calls: list, rate: float = 0.01, seed: int = 99) -> list:
    """Simulate at-least-once delivery: a fraction of calls arrive twice, shuffled."""
    rng = random.Random(seed)
    out = list(calls) + [c for c in calls if rng.random() < rate]
    rng.shuffle(out)
    return out
