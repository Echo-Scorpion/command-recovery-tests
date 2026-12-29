from dataclasses import replace

import pytest

from recovery_kit import exercise
from tests.faults import DoubleReceipt


def case(*actions, adapter="receipt"):
    return {"intent": "demo", "adapter": adapter, "actions": list(actions)}


def test_observer_reports_real_duplicate_even_when_outcomes_look_good():
    data = case(["attempt", 5, "after_commit"], ["restart"], ["attempt", 5, "none"])
    exercise(data).assert_recovery_decisions()
    report = exercise(data, adapter_factory=DoubleReceipt)
    assert report.result()["units"] == 10
    assert report.result()["outcomes"] == ["reply_lost", "restored", "replayed"]
    with pytest.raises(AssertionError, match="duplicate_effect"):
        report.assert_no_duplicate_effects()


def test_wrong_state_and_right_count_still_fails():
    report = exercise(case(["attempt", 4, "after_send"], adapter="print"))
    bad = replace(report.steps[0], next_action="retry_same")
    with pytest.raises(AssertionError, match="unsafe_retry"):
        replace(report, steps=(bad,)).assert_recovery_decisions()
