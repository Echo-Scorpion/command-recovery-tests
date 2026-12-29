"""Behavior at the public boundary. Answers here are derived from the contract."""

import json
from pathlib import Path

import pytest

from recovery_kit import exercise

ROOT = Path(__file__).resolve().parents[1]


def packet(name):
    return json.loads((ROOT / "examples" / name / "input.json").read_text(encoding="utf-8"))


def test_commit_and_lost_reply():
    report = exercise(packet("01-lost-reply"))
    assert report.result() == {
        "outcomes": ["reply_lost", "restored", "replayed"],
        "state": "committed",
        "next_action": "done",
        "effects": 1,
        "units": 5,
    }
    assert [len(s.effects) for s in report.steps] == [1, 0, 0]
    assert report.steps[0].record == report.steps[-1].record
    assert report.steps[1].generation > report.steps[0].generation


def test_indistinguishable_print_histories():
    sent = exercise(packet("05-sent-no-ack"))
    unsent = exercise(packet("06-intent-before-send"))
    assert [s.record for s in sent.steps] == [s.record for s in unsent.steps]
    assert len(sent.effects) == 1
    assert not unsent.effects
    for report in (sent, unsent):
        assert report.result()["outcomes"] == ["uncertain", "restored", "blocked"]
        assert all(s.next_action == "reconcile" for s in report.steps)


@pytest.mark.parametrize("name", ["49-inconclusive-print", "50-inconclusive-label"])
def test_inconclusive_review_never_confirms_or_clears(name):
    report = exercise(packet(name))
    reviews = 0
    for index, step in enumerate(report.steps):
        if step.action.proof != "unknown":
            continue
        reviews += 1
        assert step.outcome == "ignored" and step.next_action == "reconcile"
        assert step.record == report.steps[index - 1].record
        assert not step.effects and not step.writes
    assert reviews == 2


@pytest.mark.parametrize("folder", sorted((ROOT / "examples").iterdir()), ids=lambda p: p.name)
def test_checked_examples(folder):
    expected = json.loads((ROOT / "expected" / f"{folder.name}.json").read_text(encoding="utf-8"))
    data = packet(folder.name)
    report = exercise(data)
    report.assert_recovery_decisions()
    report.assert_no_duplicate_effects()
    assert report.result() == expected
    assert report.packet.wire() == data
    assert packet(folder.name) == data
    assert exercise(data) == report
