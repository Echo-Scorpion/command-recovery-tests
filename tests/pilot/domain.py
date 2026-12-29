"""In-memory single shipping purchase. Restarts discard the working session."""

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Purchase:
    intent: str
    quantity: int
    state: str


class Session:
    def __init__(self, saved):
        self.record = saved

    def attempt(self, intent, qty, cut, purchase):
        if self.record:
            if qty != self.record.quantity:
                return "conflict"
            if self.record.state == "confirmed":
                return "replayed"
            if self.record.state == "uncertain":
                return "blocked"
        self.record = Purchase(intent, qty, "uncertain")
        if cut == "before_buy":
            return "uncertain"
        purchase(qty)
        if cut in ("after_buy", "before_record_ack"):
            return "uncertain"
        self.record = replace(self.record, state="confirmed")
        return "reply_lost" if cut == "after_ack" else "purchased"

    def resolve(self, evidence):
        if self.record.state != "uncertain":
            return "ignored"
        bought = evidence == "bought"
        self.record = replace(self.record, state="confirmed" if bought else "pending")
        return "confirmed" if bought else "cleared"


def run(packet):
    if not isinstance(packet, dict) or packet.keys() != {"adapter", "intent", "actions"}:
        raise ValueError("bad packet")
    ident, actions = packet["intent"], packet["actions"]
    if packet["adapter"] != "label" or not isinstance(ident, str) or not ident.strip():
        raise ValueError("expected label and intent")
    if not isinstance(actions, list) or not actions:
        raise ValueError("expected actions")
    effects, outcomes = [], []
    session = Session(None)
    for action in actions:
        if not isinstance(action, list):
            raise ValueError("expected action array")
        match action:
            case ["attempt", q, cut] if type(q) is int and q > 0:
                if cut not in ("before_buy", "after_buy", "before_record_ack", "after_ack", "none"):
                    raise ValueError("bad checkpoint")
                result = session.attempt(ident, q, cut, effects.append)
            case ["restart"] if session.record:
                session = Session(replace(session.record))
                result = "restored"
            case ["resolve", proof] if session.record and proof in ("bought", "not_bought"):
                result = session.resolve(proof)
            case _:
                raise ValueError("bad action")
        outcomes.append(result)
    state = session.record.state
    next_action = {"pending": "retry_same", "confirmed": "done", "uncertain": "reconcile"}
    return dict(
        outcomes=outcomes,
        state=state,
        effects=len(effects),
        units=sum(effects),
        next_action=next_action[state],
    )
