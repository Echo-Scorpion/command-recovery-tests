from dataclasses import replace

import pytest

from recovery_kit import Violation, exercise
from tests.test_recovery import packet


def test_equal_balance_revision_and_green_report_cannot_identify_the_writer():
    own = exercise(packet("15-original-movement"))
    other = exercise(packet("16-other-movement"))
    left = next(s for s in own.steps if s.reading)
    right = next(s for s in other.steps if s.reading)
    assert left.reading == right.reading
    assert (left.reading.balance, left.reading.revision) == (5, 1)
    assert left.record == right.record
    for report in (own, other):
        for step in report.steps:
            if step.action.name in {"test_passed", "snapshot"}:
                assert step.next_action == "reconcile"
                assert step.evidence is None
    assert own.result()["next_action"] == "done"
    assert other.result()["next_action"] == "reconcile"
    assert len(own.effects) == 1
    assert len(other.effects) == 0
    assert other.steps[5].evidence.verdict == "applied"
    assert other.steps[5].evidence.intent != other.packet.intent


def test_reject_premature_confirmation_even_if_the_writer_was_lucky():
    report = exercise(packet("15-original-movement"))
    snapshot = report.steps[2]
    lie = replace(
        snapshot,
        record=replace(snapshot.record, state="confirmed"),
        outcome="confirmed",
        next_action="done",
    )
    with pytest.raises(Violation, match="false_confirmation"):
        replace(
            report, steps=(*report.steps[:2], lie, *report.steps[3:])
        ).assert_recovery_decisions()


def test_late_receipt_and_fence_cannot_both_win():
    late = exercise(packet("17-late-delivery"))
    fenced = exercise(packet("18-fenced-retry"))
    assert late.steps[2].evidence.verdict == "unknown"
    assert late.steps[4].effects[0].attempt == 1
    assert late.steps[4].next_action == "reconcile"
    assert fenced.steps[1].evidence.verdict == "fenced"
    assert not fenced.steps[3].effects
    assert fenced.effects[0].attempt == 2
    assert len(late.effects) == len(fenced.effects) == 1


def test_old_negative_proof_does_not_clear_new_attempt():
    report = exercise(packet("19-stale-proof"))
    assert report.steps[4].evidence.attempt == 1
    assert report.steps[4].evidence.verdict == "fenced"
    assert report.steps[4].record.attempt == 2
    assert report.steps[4].next_action == "reconcile"


def test_late_delivery_after_a_misleading_read_and_a_green_test():
    report = exercise(packet("42-late-other-same-total"))
    assert report.steps[3].reading.balance == 5
    assert report.steps[5].next_action == "reconcile"
    assert report.steps[8].reading.balance == 10
    assert report.steps[8].next_action == "reconcile"
    assert report.result()["units"] == 5


@pytest.mark.parametrize(
    "at, change",
    [
        (1, {"outcome": "online"}),
        (2, {"outcome": "suppressed"}),
        (5, {"outcome": "offline"}),
        (6, {"outcome": "unknown"}),
        (7, {"outcome": "delivered"}),
    ],
)
def test_an_incorrect_external_event_cannot_hide_in_a_good_final_result(at, change):
    report = exercise(packet("39-duplicate-delivery"))
    steps = list(report.steps)
    steps[at] = replace(steps[at], **change)
    with pytest.raises(Violation, match="decision_mismatch"):
        replace(report, steps=tuple(steps)).assert_recovery_decisions()


def test_queued_intent_requires_an_explicit_online_attempt():
    report = exercise(packet("38-offline-queue"))
    assert all(not step.effects for step in report.steps[:6])
    assert report.effects[0].attempt == 2
    assert report.steps[8].next_action == "reconcile"


def test_report_cannot_invent_the_scope_or_verdict_of_a_reply():
    report = exercise(packet("17-late-delivery"))
    queried = report.steps[2]
    forged = replace(queried, evidence=replace(queried.evidence, verdict="applied"))
    broken = replace(report, steps=(*report.steps[:2], forged, *report.steps[3:]))
    with pytest.raises(Violation, match="evidence_mismatch"):
        broken.assert_recovery_decisions()
