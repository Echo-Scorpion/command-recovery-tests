"""Exercise the documented Python adapter boundary without registering a CLI plugin."""

from dataclasses import replace
from typing import ClassVar

import pytest

from recovery_kit import Adapter, Checkpoint, Decision, PacketError, exercise


class Reservation(Adapter):
    points = ("before_hold", "after_hold", "none")
    followups: ClassVar = {"inspect": ("none", "after_read")}

    def begin(self, pending):
        committed = replace(pending, state="committed")
        return Decision(
            "held",
            (
                Checkpoint("before_hold", pending),
                Checkpoint("after_hold", committed, "hold", "reply_lost"),
            ),
        )

    def followup(self, saved, operation):
        return Decision("observed", (Checkpoint("after_read"),))


def test_python_policy_uses_private_registration_and_owns_completion():
    data = {
        "adapter": "reservation",
        "intent": "hold-8",
        "actions": [
            ["attempt", 3, "after_hold"],
            ["restart"],
            ["inspect", "none"],
            ["inspect", "after_read"],
            ["attempt", 3, "none"],
        ],
    }
    report = exercise(data, adapter_factory=Reservation)
    report.assert_recovery_decisions()
    assert report.result() == {
        "effects": 1,
        "units": 3,
        "state": "committed",
        "next_action": "done",
        "outcomes": ["reply_lost", "restored", "observed", "interrupted", "replayed"],
    }
    assert report.packet.wire() == data
    assert report.effects[0].kind == "hold"
    with pytest.raises(PacketError, match="unknown adapter"):
        exercise(data)


def test_external_write_reuses_only_the_cut_points_and_the_workflow_owns_proof():
    from recovery_kit import AcknowledgedWrite

    plan = AcknowledgedWrite("reservation", "reserved", "before_hold", "after_hold")

    class Hold(Adapter):
        points = plan.points
        proofs = ("accepted", "unavailable")

        def begin(self, pending):
            return plan.begin(pending)

        def resolve(self, saved, proof):
            if saved.state != "uncertain" or proof != "accepted":
                return Decision("ignored")
            return Decision("confirmed", (Checkpoint("proof", replace(saved, state="confirmed")),))

    data = {
        "adapter": "hold",
        "intent": "lot",
        "actions": [
            ["attempt", 2, "before_record_ack"],
            ["restart"],
            ["resolve", "unavailable"],
            ["attempt", 2, "none"],
            ["resolve", "accepted"],
            ["attempt", 2, "none"],
        ],
    }
    report = exercise(data, adapter_factory=Hold)
    report.assert_recovery_decisions()
    assert report.result()["outcomes"] == [
        "uncertain",
        "restored",
        "ignored",
        "blocked",
        "confirmed",
        "replayed",
    ]
    assert len(report.effects) == 1


def test_duplicate_checkpoint_labels_cannot_hide_an_interruption():
    from recovery_kit import AcknowledgedWrite

    with pytest.raises(ValueError, match="distinct"):
        AcknowledgedWrite("write", "saved", "before", "before")
