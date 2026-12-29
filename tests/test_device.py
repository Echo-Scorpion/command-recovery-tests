"""Count what the simulated device applied, including deviations from its request."""

import pytest

from recovery_kit import MemoryOutput, Violation, exercise
from tests.test_audit import case


@pytest.mark.parametrize("adapter", ["print", "label"])
@pytest.mark.parametrize("copies,violation", [(0, "false_confirmation"), (2, "duplicate_effect")])
def test_one_request_can_produce_zero_or_two_applications(adapter, copies, violation):
    class FaultyOutput(MemoryOutput):
        def submit(self, request):
            self.applied.extend([request] * copies)

    report = exercise(case(["attempt", 3, "none"], adapter=adapter), output=FaultyOutput())
    assert report.result()["effects"] == copies
    assert report.result()["units"] == 3 * copies
    assert len(report.steps[0].writes) == 1
    with pytest.raises(Violation, match=violation):
        report.assert_recovery_decisions()


def test_output_devices_cannot_carry_work_across_runs():
    device = MemoryOutput()
    data = case(["attempt", 3, "none"], adapter="label")
    exercise(data, output=device)
    with pytest.raises(ValueError, match="empty output"):
        exercise(data, output=device)
    with pytest.raises(ValueError, match="own stock"):
        exercise(case(["attempt", 3, "none"]), output=MemoryOutput())
