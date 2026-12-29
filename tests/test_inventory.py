from dataclasses import replace

import pytest

from recovery_kit import Violation, exercise
from tests.test_recovery import packet


def test_no_double_debit_or_credit_across_transfer_recovery():
    report = exercise(packet("35-transfer-receive"))
    assert [e.kind for e in report.effects] == ["ship", "receive"]
    assert [e.quantity for e in report.effects] == [5, 5]
    for step in report.steps:
        stock = step.inventory
        assert stock.source + stock.in_transit + stock.destination == 5
        assert min(stock.source, stock.in_transit, stock.destination) >= 0
    assert report.steps[0].inventory.source == 5
    assert report.steps[3].inventory.in_transit == 5
    assert report.steps[4].next_action == "receive"
    assert report.steps[6].inventory.destination == 5
    assert report.steps[7].inventory == report.steps[6].inventory


def test_conservation_alone_cannot_prove_credit():
    report = exercise(packet("37-same-total-wrong-transfer"))
    step = report.steps[-1]
    swapped = replace(step.inventory, in_transit=0, destination=5)
    bad = replace(step, inventory=swapped)
    with pytest.raises(Violation, match="stock_mismatch"):
        replace(report, steps=(*report.steps[:-1], bad)).assert_recovery_decisions()


def test_local_receipt_commits_balance_and_record_together():
    for name in ("01-lost-reply", "02-crash-before-commit"):
        report = exercise(packet(name))
        for step in report.steps:
            assert step.stock == (step.record.quantity if step.record.state == "committed" else 0)
    bad = replace(report.steps[0], stock=5)
    with pytest.raises(Violation, match="stock_mismatch"):
        replace(report, steps=(bad, *report.steps[1:])).assert_recovery_decisions()
