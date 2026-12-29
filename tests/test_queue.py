import pytest

from recovery_kit import PacketError, exercise
from tests.test_recovery import packet


def test_an_empty_queue_lookup_cannot_authorize_a_second_send():
    delayed = exercise(packet("45-print-delayed"))
    refused = exercise(packet("46-print-refused"))
    assert delayed.steps[2].evidence.verdict == "unknown"
    assert delayed.steps[2].next_action == "reconcile"
    assert not delayed.steps[3].writes
    assert refused.steps[2].evidence.verdict == "fenced"
    assert refused.steps[2].next_action == "retry_same"
    assert delayed.effects[0].attempt == 1
    assert refused.effects[0].attempt == 2
    for trace in (delayed, refused):
        assert trace.effects[0].kind == "queued_print"
        assert len(trace.effects) == 1
        trace.assert_recovery_decisions()


def test_two_owners_one_durable_version_and_late_cleanup():
    result = exercise(packet("47-competing-retries"))
    winner, loser = result.steps[1:3]
    assert winner.record.attempt == 2
    assert winner.record == loser.record
    assert len(winner.writes) == 1 and not loser.writes
    assert result.steps[4].record == winner.record
    assert result.steps[5].evidence.attempt == 2


def test_losing_the_race_before_connect_does_not_authorize_a_stale_writer():
    result = exercise(packet("48-retry-version-and-quantity"))
    assert result.steps[3].outcome == "stale"
    assert result.steps[4].outcome == "conflict"
    assert not any(s.writes for s in result.steps[1:6])
    assert result.steps[6].writes[0].attempt == 3


@pytest.mark.parametrize("extra", [["snapshot"], ["other", "x", 2], ["resolve", "not_sent"]])
def test_a_queue_proof_cannot_be_supplied_as_a_balance_or_assumed_operator_fact(extra):
    data = packet("45-print-delayed")
    data["actions"].append(extra)
    with pytest.raises(PacketError, match="unknown action"):
        exercise(data)
