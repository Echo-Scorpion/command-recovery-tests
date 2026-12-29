import json
import subprocess
import sys

import pytest

from recovery_kit import exercise, explain
from tests.faults import DoubleReceipt, EarlyCommit, RetryUnknown
from tests.test_recovery import ROOT, packet


@pytest.mark.parametrize(
    "name,elapsed,unresolved",
    [
        ("01-lost-reply", 2, False),
        ("05-sent-no-ack", None, True),
        ("06-intent-before-send", None, True),
        ("17-late-delivery", 6, False),
        ("24-invalid-read", None, True),
        ("32-stale-dispatch-proof", 6, False),
        ("34-transfer-in-transit", 2, False),
        ("49-inconclusive-print", None, True),
        ("50-inconclusive-label", 3, False),
    ],
)
def test_recovery_counts_actions_until_the_proper_stage_is_visible(name, elapsed, unresolved):
    report = exercise(packet(name))
    values = explain(report)["metrics"]
    assert values["actions_to_recovery"] == elapsed
    assert values["unresolved"] is unresolved
    assert values["lost_work"] == values["duplicates"] == values["unsafe_retries"] == 0


@pytest.mark.parametrize(
    "name,policy,metric",
    [
        ("01-lost-reply", DoubleReceipt, "duplicates"),
        ("02-crash-before-commit", EarlyCommit, "lost_work"),
        ("06-intent-before-send", RetryUnknown, "unsafe_retries"),
    ],
)
def test_failing_policy_does_not_get_a_free_zero(name, policy, metric):
    report = exercise(packet(name), adapter_factory=policy)
    assert explain(report)["metrics"][metric] == 1


def test_demo_works_outside_the_source_directory(tmp_path):
    result = subprocess.run(
        [sys.executable, str(ROOT / "demo.py")], capture_output=True, cwd=tmp_path, timeout=30
    )
    assert result.returncode == 0, result.stderr
    assert b"lost-reply" in result.stdout and b"sent-no-ack" in result.stdout
    assert b"duplicate_effect" in result.stdout and b"reconcile" in result.stdout
    assert b"50 cases, 304 actions, 53 writes, 50 effects" in result.stdout
    assert b"63 restarts, 31 blocked operations" in result.stdout
    assert b"33 first interruptions answered in 2 to 9 more actions, 14 still open" in result.stdout
    assert b"0 duplicates, 0 unsafe retries, 0 falsely completed stages" in result.stdout
    assert b"34 done, 2 retry_same, 2 receive, 11 reconcile, 1 restore" in result.stdout
    assert result.stderr == b""


def test_fault_demo_is_replayable_json():
    result = subprocess.run(
        [sys.executable, "-m", "tests.faults"], capture_output=True, cwd=ROOT, timeout=30
    )
    assert result.returncode == 0, result.stderr
    proofs = json.loads(result.stdout)
    assert len(proofs) == 10
    assert proofs["DoubleReceipt"]["violation"] == "duplicate_effect"
    assert len(proofs["DoubleReceipt"]["packet"]["actions"]) == 2
