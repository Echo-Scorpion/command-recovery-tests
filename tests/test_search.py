import pytest

from recovery_kit import exercise, search
from tests.faults import DoubleReceipt
from tests.test_audit import case


def test_exact_history_counts_and_breadth_first_order():
    result = search.explore(3)
    assert result["by_length"] == {"receipt": [3, 21, 147], "print": [4, 38, 360]}
    assert result["checked"] == 573
    assert result["failure"] is None
    assert sum(result["decisions"].values()) == result["checked"]


@pytest.mark.parametrize("depth", [True, 0, 1.5, 7, "2"])
def test_history_lengths_are_bounded_integers(depth):
    with pytest.raises(ValueError):
        next(search.histories("print", depth))
    with pytest.raises(ValueError):
        search.explore(depth)


def test_no_unverified_adapter_in_the_exhaustive_profile():
    with pytest.raises(ValueError):
        next(search.histories("label", 1))
    with pytest.raises(ValueError):
        search.explore(1, factories={"transfer": DoubleReceipt})


@pytest.mark.parametrize("budget", [True, -1, 1.5, "2"])
def test_bad_reduction_budget_rejected_before_a_search(budget):
    data = case(["attempt", 5, "after_commit"], ["attempt", 5, "none"])
    with pytest.raises(ValueError, match="budget"):
        search.reduce_failure(data, DoubleReceipt, budget=budget)


def test_search_returns_a_shortest_replayable_counterexample():
    result = search.explore(3, factories={"receipt": DoubleReceipt})
    first = result["failure"]
    assert first["code"] == "duplicate_effect"
    assert len(first["packet"]["actions"]) == 2
    with pytest.raises(AssertionError, match="duplicate_effect"):
        exercise(first["packet"], adapter_factory=DoubleReceipt).assert_recovery_decisions()


def test_reduction_removes_distractors_and_preserves_the_failure():
    data = case(
        ["attempt", 5, "after_commit"],
        ["restart"],
        ["restart"],
        ["attempt", 6, "none"],
        ["attempt", 5, "none"],
    )
    reduced = search.reduce_failure(data, DoubleReceipt)
    assert reduced["actions"] == [["attempt", 5, "after_commit"], ["attempt", 5, "none"]]
    with pytest.raises(ValueError, match="does not fail"):
        search.reduce_failure(data)
    with pytest.raises(search.ReductionLimit):
        search.reduce_failure(data, DoubleReceipt, budget=1)
