"""A service can suppress a duplicate and still leave a caller bug."""

import pytest

from recovery_kit import Checkpoint, Decision, RemoteReceipt, Violation, exercise, explain
from tests.test_recovery import packet


class RetryAndSayBlocked(RemoteReceipt):
    def attempt(self, saved, quantity):
        if saved and saved.state == "uncertain":
            return Decision("blocked", (Checkpoint("again", effect="remote_receipt"),))
        return super().attempt(saved, quantity)


class QuietRestart(RemoteReceipt):
    def restore(self, saved):
        return Decision("restored", (Checkpoint("again", effect="remote_receipt"),))


@pytest.mark.parametrize(
    "fault,code", [(RetryAndSayBlocked, "unsafe_retry"), (QuietRestart, "restart_effect")]
)
def test_duplicate_suppressed_by_the_owner_does_not_excuse_a_second_write(fault, code):
    data = packet("15-original-movement")
    control = exercise(data)
    report = exercise(data, adapter_factory=fault)
    assert control.result() == report.result()
    assert control.effects == report.effects
    with pytest.raises(Violation, match=code):
        report.assert_recovery_decisions()
    assert sum(len(step.writes) for step in report.steps) == 2


def test_request_and_delivery_have_distinct_observers():
    report = exercise(packet("17-late-delivery"))
    assert report.steps[0].writes == report.steps[4].effects
    assert report.steps[4].writes == ()
    assert not report.steps[0].effects
    assert explain(report)["metrics"]["writes"] == 1
    assert explain(report)["steps"][0]["writes"] == ["remote_receipt"]
    assert explain(report)["steps"][4]["observer"] == ["remote_receipt"]
