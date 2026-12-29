"""Single-purchase policy using the local kit's shared checkpoint plan."""

from dataclasses import replace

from recovery_kit import AcknowledgedWrite, Adapter, Checkpoint, Decision, exercise


class Label(Adapter):
    purchase = AcknowledgedWrite("label", "purchased", "before_buy", "after_buy")
    points = purchase.points
    proofs = ("bought", "not_bought", "unknown")

    def begin(self, pending):
        return self.purchase.begin(pending)

    def resolve(self, saved, proof):
        if saved.state != "uncertain" or proof == "unknown":
            return Decision("ignored")
        state, result = ("confirmed", "confirmed") if proof == "bought" else ("pending", "cleared")
        return Decision(result, (Checkpoint("resolution", replace(saved, state=state)),))


def run(packet):
    if not isinstance(packet, dict) or packet.get("adapter") != "label":
        raise ValueError("expected label")
    return exercise(packet, adapter_factory=Label).result()
