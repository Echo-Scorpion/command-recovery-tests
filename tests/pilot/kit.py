"""Shipping policy for the local interruption runner."""

from dataclasses import replace

from recovery_kit import Adapter, Checkpoint, Decision, exercise


class Label(Adapter):
    points = ("before_buy", "after_buy", "before_record_ack", "after_ack", "none")
    proofs = ("bought", "not_bought")

    def begin(self, pending):
        return Decision(
            "purchased",
            (
                Checkpoint(
                    "before_buy", replace(pending, state="uncertain"), interrupted="uncertain"
                ),
                Checkpoint("after_buy", effect="label", interrupted="uncertain"),
                Checkpoint("before_record_ack", interrupted="uncertain"),
                Checkpoint(
                    "after_ack", replace(pending, state="confirmed"), interrupted="reply_lost"
                ),
            ),
        )

    def resolve(self, saved, proof):
        if saved.state != "uncertain":
            return Decision("ignored")
        state, result = ("confirmed", "confirmed") if proof == "bought" else ("pending", "cleared")
        return Decision(result, (Checkpoint("resolution", replace(saved, state=state)),))


def run(packet):
    if not isinstance(packet, dict) or packet.get("adapter") != "label":
        raise ValueError("expected label")
    return exercise(packet, adapter_factory=Label).result()
