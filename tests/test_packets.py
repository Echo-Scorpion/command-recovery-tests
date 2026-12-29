import pytest

from recovery_kit import IndependentEffects, PacketError, exercise, parse
from tests.test_audit import case


@pytest.mark.parametrize(
    "invalid",
    [
        None,
        [],
        {},
        {"adapter": "receipt", "intent": "X", "actions": []},
        {"adapter": "print", "intent": " \t", "actions": [["attempt", 1, "none"]]},
        {"adapter": "print", "intent": "\udfff", "actions": [["attempt", 1, "none"]]},
        {"adapter": " ", "intent": "X", "actions": [["attempt", 1, "none"]]},
        {"adapter": 0, "intent": "X", "actions": [["attempt", 1, "none"]]},
        {"adapter": "receipt", "intent": "X", "actions": [["attempt", 1, "none"]], "extra": True},
        case(["attempt", 1, "none"], adapter="unknown"),
        case(["restart"]),
        case(["attempt", 4, "none"], "restart"),
        case(["attempt", 1, "none"], ["dispatch", "none"]),
        case(["attempt", 1, "none"], ["restart", "none"]),
        case(["attempt", 1, "none"], ["resolve", "sent"]),
        case(["attempt", 1, "none"], ["deliver", False], adapter="remote_receipt"),
        case(["attempt", 1, "none"], ["other", "demo", 1], adapter="remote_receipt"),
        case(["attempt", 1, "none"], ["resolve", "sent", "X", 0, 1], adapter="print"),
        *[case(["attempt", value, "none"]) for value in [None, 0, -7, True, False, "5", 5.0]],
    ],
)
def test_reject_entire_invalid_packet_before_any_effect(invalid):
    observer = IndependentEffects()
    with pytest.raises(PacketError):
        exercise(invalid, observer=observer)
    assert observer.events == ()


def test_packet_is_detached_and_exact_for_large_quantities():
    data = case(["attempt", 2**54 + 1, "none"], ["restart"])
    parsed = parse(data)
    data["actions"][0][1] = 1
    assert parsed.wire()["actions"][0][1] == 2**54 + 1
    assert exercise(parsed.wire()).result()["units"] == 2**54 + 1


def test_inconsistent_proof_cannot_make_it_as_far_as_the_mock_device():
    observer = IndependentEffects()
    data = case(
        ["attempt", 1, "after_send"],
        ["resolve", "not_sent"],
        ["attempt", 1, "none"],
        adapter="print",
    )
    with pytest.raises(PacketError, match="inconsistent"):
        exercise(data, observer=observer)
    assert observer.events == ()
