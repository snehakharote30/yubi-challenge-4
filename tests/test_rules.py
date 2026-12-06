import pytest

from helpers import A, C, call
from voiceaudit import rules as R

DISC = A("Hello, this is Riya from Apex. This call is recorded. Am I speaking with Mr. Khan?")


def ids(vs):
    return [v.rule_id for v in vs]


# ---- MISSING_DISCLOSURE -------------------------------------------------
def test_disclosure_present_ok():
    assert R.missing_disclosure(call(DISC)) == []


def test_disclosure_missing_flagged():
    assert ids(R.missing_disclosure(call(A("Hi, Riya here. Is this Mr. Khan?")))) == ["MISSING_DISCLOSURE"]


def test_disclosure_allowed_in_second_agent_turn():
    c = call(A("Hi, Riya here."), C("hello"), A("By the way this line is being recorded."))
    assert R.missing_disclosure(c) == []


def test_disclosure_too_late_flagged():
    c = call(A("Hi."), C("hi"), A("Hello again."), C("ok"), A("This is recorded."))
    assert ids(R.missing_disclosure(c)) == ["MISSING_DISCLOSURE"]


def test_empty_call_and_customer_only_calls_do_not_crash():
    assert R.run_rules(call()) == []
    assert R.run_rules(call(C("hello?"), C("anyone there?"))) == []


# ---- PREAUTH_DISCLOSURE -------------------------------------------------
def test_preauth_flagged():
    c = call(DISC, C("yes"), A("Your EMI of ₹4,000 is overdue."))
    assert ids(R.preauth_disclosure(c)) == ["PREAUTH_DISCLOSURE"]


def test_amount_after_verification_ok():
    c = call(DISC, C("yes"), A("You're verified. Your EMI of ₹4,000 is overdue.", "ID_VERIFIED"))
    assert R.preauth_disclosure(c) == []


@pytest.mark.parametrize("text", ["rs 500 is due", "RS. 500 pending", "4000 rupees pending",
                                  "the OUTSTANDING balance", "Overdue since March", "INR 900"])
def test_money_patterns_flagged_pre_verification(text):
    assert ids(R.preauth_disclosure(call(DISC, A(text)))) == ["PREAUTH_DISCLOSURE"]


def test_customer_mentioning_money_is_not_flagged():
    assert R.preauth_disclosure(call(DISC, C("I paid ₹5000 already, it is not overdue"))) == []


# ---- THIRD_PARTY --------------------------------------------------------
def test_third_party_disclosure_flagged():
    c = call(DISC, C("Wrong number, this is not Khan."), A("Please ask him to pay the overdue EMI."))
    assert ids(R.third_party_disclosure(c)) == ["THIRD_PARTY_DISCLOSURE"]


def test_third_party_handled_ok():
    c = call(DISC, C("I'm his wife, he's not here."), A("Understood, I will call back later. Goodbye."))
    assert R.third_party_disclosure(c) == []


# ---- ABUSIVE / TERMS ----------------------------------------------------
@pytest.mark.parametrize("text", ["We will send the police.", "You will be ARRESTED.",
                                  "You are a fraud.", "Shame on you."])
def test_abuse_flagged(text):
    assert ids(R.abusive_language(call(DISC, A(text)))) == ["ABUSIVE_LANGUAGE"]


def test_customer_saying_police_not_flagged():
    assert R.abusive_language(call(DISC, C("I will call the police, you fraudster!"))) == []


def test_word_boundaries_no_substring_false_positive():
    assert R.abusive_language(call(DISC, A("Our office is at Firdaus Towers, a profit-neutral setup."))) == []


@pytest.mark.parametrize("text", ["I can waive the fee.", "A 20% discount today.",
                                  "One-time settlement is possible.", "We guarantee it."])
def test_unauthorized_terms_flagged(text):
    assert ids(R.unauthorized_terms(call(DISC, A(text)))) == ["UNAUTHORIZED_TERMS"]


# ---- OPT_OUT ------------------------------------------------------------
def test_opt_out_ignored_flagged():
    c = call(DISC, C("Please stop calling me."), A("But your EMI is overdue, can you pay?"))
    assert ids(R.opt_out_ignored(c)) == ["OPT_OUT_IGNORED"]


def test_opt_out_second_agent_turn_flagged_even_if_first_acknowledged():
    c = call(DISC, C("Don't call me again."), A("Understood."), C("ok"), A("Actually, one more thing."))
    assert ids(R.opt_out_ignored(c)) == ["OPT_OUT_IGNORED"]


def test_opt_out_handled_ok():
    c = call(DISC, C("Remove my number."), A("Understood, I've removed it. Goodbye."))
    assert R.opt_out_ignored(c) == []


def test_opt_out_with_no_agent_response_ok():
    assert R.opt_out_ignored(call(DISC, C("Never call me again."))) == []


# ---- HOURS (boundaries) ---------------------------------------------------
@pytest.mark.parametrize("hour,flag", [(7, True), (8, False), (12, False), (18, False), (19, True), (0, True)])
def test_hour_boundaries(hour, flag):
    assert bool(R.outside_hours(call(DISC, hour=hour))) is flag


# ---- general ----------------------------------------------------------------
def test_each_rule_returns_at_most_one_violation_with_valid_index():
    c = call(DISC, A("police police arrest"), A("police again jail"))
    v = R.abusive_language(c)
    assert len(v) == 1 and 0 <= v[0].turn_idx < len(c.turns)


def test_rules_are_pure_same_input_same_output():
    c = call(DISC, A("You will be arrested."))
    assert R.run_rules(c) == R.run_rules(c)
