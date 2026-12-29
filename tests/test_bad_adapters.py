"""A faulty adapter must not make a requested interruption silently disappear."""

import pytest

from recovery_kit import (
    Checkpoint,
    Decision,
    IndependentEffects,
    Receipt,
    Violation,
    exercise,
    explore,
    reduce_failure,
)
from tests.test_audit import case


class LostCheckpoint(Receipt):
    def begin(self, pending):
        success = super().begin(pending)
        return Decision(success.outcome, success.steps[1:])


class BeforeRegistration(Receipt):
    def begin(self, pending):
        ordinary = super().begin(pending)
        return Decision("recorded", (Checkpoint("unregistered", effect="receipt"), *ordinary.steps))


@pytest.mark.parametrize(
    "adapter,code",
    [
        (LostCheckpoint, "missing_checkpoint"),
        (BeforeRegistration, "missing_intent"),
    ],
)
def test_driver_error_has_a_shortest_reproduction_without_false_success(adapter, code):
    observer = IndependentEffects()
    data = case(["attempt", 5, "before_commit"], ["restart"])
    with pytest.raises(Violation, match=code) as problem:
        exercise(data, observer=observer, adapter_factory=adapter)
    assert problem.value.at == 1 and not observer.events
    result = explore(2, factories={"receipt": adapter})
    assert result["checked"] == 1
    assert result["failure"]["code"] == code
    assert result["failure"]["observed"] is None
    assert reduce_failure(data, adapter) == result["failure"]["packet"] | {"intent": "demo"}
    exercise(result["failure"]["packet"]).assert_recovery_decisions()


def test_guarded_attempt_need_not_offer_a_cut():
    data = case(
        ["attempt", 5, "none"], ["attempt", 5, "before_commit"], ["attempt", 6, "after_commit"]
    )
    report = exercise(data)
    report.assert_recovery_decisions()
    assert [s.outcome for s in report.steps] == ["recorded", "replayed", "conflict"]
