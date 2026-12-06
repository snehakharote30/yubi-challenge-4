from voiceaudit.models import AGENT, CUSTOMER, Call, Turn


def call(*turns, hour=10, cid="T1", labels=frozenset()):
    ts = tuple(Turn(s, t, e) if e else Turn(s, t) for s, t, e in
               ((x + (None,))[:3] for x in turns))
    return Call(cid, hour, ts, frozenset(labels))


def A(text, event=None):
    return (AGENT, text, event)


def C(text):
    return (CUSTOMER, text, None)
