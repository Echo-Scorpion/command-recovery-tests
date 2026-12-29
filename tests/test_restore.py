import pytest

from recovery_kit import exercise, explain
from tests.test_recovery import packet


@pytest.mark.parametrize(
    "name", ["23-crash-during-restore", "24-invalid-read", "25-delivery-during-restore"]
)
def test_a_bad_read_never_becomes_a_new_intent(name):
    report = exercise(packet(name))
    missing = report.steps[1]
    assert not missing.readable
    assert missing.next_action == "restore"
    assert missing.record == report.steps[0].record
    assert explain(report)["steps"][1]["journal"] is None
    for step in report.steps:
        if not step.readable and step.action.name != "deliver":
            assert not step.effects


def test_restart_rebuilds_an_equal_value_after_interrupted_reads():
    report = exercise(packet("26-failed-restore-after-clear"))
    before = report.steps[1]
    after = report.steps[4]
    assert after.record == before.record
    assert after.record is not before.record
    assert after.generation == 3
    assert after.next_action == "retry_same"
    assert report.effects[0].attempt == 2
