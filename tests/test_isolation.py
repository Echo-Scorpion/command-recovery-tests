"""Boundary tests do not give an adapter access to the real observer."""

from dataclasses import fields, replace
from typing import ClassVar

import pytest

from recovery_kit import IndependentEffects, Record, SimulatedPrint, Violation, exercise
from tests.test_recovery import packet


class RecordingPrint(SimulatedPrint):
    calls: ClassVar[list] = []
    instances: ClassVar[list] = []

    def __init__(self, intent):
        super().__init__(intent)
        self.instances.append(self)
        self.calls.append(("open", intent))

    def attempt(self, saved, quantity):
        self.calls.append(("try", saved, quantity))
        return super().attempt(saved, quantity)

    def restore(self, saved):
        self.calls.append(("read", saved))
        return super().restore(saved)

    def next_action(self, saved):
        self.calls.append(("next", saved))
        return super().next_action(saved)


def test_unknown_prints_expose_the_same_policy_inputs_and_different_effects():
    inputs = []
    for fixture in ["05-sent-no-ack", "06-intent-before-send"]:
        RecordingPrint.calls.clear()
        RecordingPrint.instances.clear()
        sink = IndependentEffects()
        report = exercise(packet(fixture), adapter_factory=RecordingPrint, observer=sink)
        report.assert_recovery_decisions()
        assert len(RecordingPrint.instances) == 2
        old, new = RecordingPrint.instances
        assert old is not new
        assert vars(old) == vars(new) == {"intent": report.packet.intent}
        assert sink.events == report.effects
        inputs.append(tuple(RecordingPrint.calls))
    assert inputs[0] == inputs[1]
    assert {f.name for f in fields(Record)} == {
        "intent",
        "quantity",
        "state",
        "attempt",
        "dispatch_attempt",
    }


def test_observer_can_only_corrupt_a_report_and_cannot_drive_a_policy():
    class BrokenSink(IndependentEffects):
        def observe(self, event):
            pass

    packet_data = packet("05-sent-no-ack")
    control = exercise(packet_data)
    report = exercise(packet_data, observer=BrokenSink())
    assert report.steps == control.steps
    assert not report.effects
    with pytest.raises(Violation, match="observer_mismatch"):
        report.assert_recovery_decisions()
    with pytest.raises(Violation, match="observer_mismatch"):
        report.assert_no_duplicate_effects()


def test_paired_assertion_catches_an_observer_dependent_decision_after_execution():
    left = exercise(packet("05-sent-no-ack"))
    right = exercise(packet("06-intent-before-send"))
    left.assert_same_recovery(right)

    def leak(report):
        # Test-side mutant only. Neither production policy receives an extra input.
        choice = "done" if report.effects else "retry_same"
        return replace(
            report, steps=(replace(report.steps[0], next_action=choice), *report.steps[1:])
        )

    with pytest.raises(Violation, match="different_recovery at action 1"):
        leak(left).assert_same_recovery(leak(right))
    with pytest.raises(ValueError, match="comparable"):
        left.assert_same_recovery(exercise(packet("01-lost-reply")))


def test_stale_confirmation_cannot_turn_a_lucky_guess_into_proof():
    from recovery_kit import explain

    applied = packet("43-stale-confirmation")
    applied["actions"].pop()
    left = exercise(applied)
    right = exercise(packet("44-stale-confirmation-no-send"))
    left.assert_same_recovery(right)
    assert len(left.effects) == 1 and not right.effects
    for report in (left, right):
        assert report.steps[-1].next_action == "reconcile"
        assert "earlier attempt" in explain(report)["steps"][4]["why"]


def test_no_observations_from_another_run():
    sink = IndependentEffects()
    exercise(packet("01-lost-reply"), observer=sink)
    with pytest.raises(ValueError, match="empty observer"):
        exercise(packet("06-intent-before-send"), observer=sink)
