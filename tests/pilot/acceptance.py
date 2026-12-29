"""Black-box trial. Supply exactly one run function, never another implementation."""

import copy
import runpy
import sys
from pathlib import Path


def buy(point="none", n=3):
    return ["attempt", n, point]


restart = ["restart"]
yes, no = ["resolve", "bought"], ["resolve", "not_bought"]
cases = [
    ([buy("before_buy")], "uncertain", "uncertain", 0, "reconcile"),
    ([buy("after_buy")], "uncertain", "uncertain", 1, "reconcile"),
    (
        [buy("before_buy"), restart, buy()],
        "uncertain restored blocked",
        "uncertain",
        0,
        "reconcile",
    ),
    ([buy("after_buy"), restart, buy()], "uncertain restored blocked", "uncertain", 1, "reconcile"),
    (
        [buy("after_ack"), restart, buy(), buy()],
        "reply_lost restored replayed replayed",
        "confirmed",
        1,
        "done",
    ),
    (
        [buy(), buy(), restart, buy()],
        "purchased replayed restored replayed",
        "confirmed",
        1,
        "done",
    ),
    ([buy("before_buy"), buy(n=8)], "uncertain conflict", "uncertain", 0, "reconcile"),
    ([buy(), buy(n=8)], "purchased conflict", "confirmed", 1, "done"),
    (
        [buy("after_buy"), yes, restart, buy()],
        "uncertain confirmed restored replayed",
        "confirmed",
        1,
        "done",
    ),
    ([buy("before_buy"), no, restart], "uncertain cleared restored", "pending", 0, "retry_same"),
    (
        [buy("before_buy"), no, restart, buy(n=8), buy(), buy()],
        "uncertain cleared restored conflict purchased replayed",
        "confirmed",
        1,
        "done",
    ),
    ([buy(), no, yes], "purchased ignored ignored", "confirmed", 1, "done"),
    ([buy("before_buy"), no, yes], "uncertain cleared ignored", "pending", 0, "retry_same"),
    ([buy(n=17), restart, buy(n=17)], "purchased restored replayed", "confirmed", 1, "done"),
]
extra = [
    (
        [buy("before_record_ack"), restart, restart, buy()],
        "uncertain restored restored blocked",
        "uncertain",
        1,
        "reconcile",
    ),
    (
        [buy("before_record_ack"), restart, restart, buy(), yes, restart, buy()],
        "uncertain restored restored blocked confirmed restored replayed",
        "confirmed",
        1,
        "done",
    ),
    ([buy("before_record_ack"), buy(n=8)], "uncertain conflict", "uncertain", 1, "reconcile"),
]


def test(run, extended):
    histories = cases + (extra if extended else [])
    for i, (actions, outcomes, state, effects, next_action) in enumerate(histories, 1):
        packet = {"intent": "BOX-07", "adapter": "label", "actions": copy.deepcopy(actions)}
        got = run(packet)
        assert set(got) == {"outcomes", "state", "effects", "units", "next_action"}
        assert got["outcomes"] == outcomes.split(), (i, got)
        assert got["state"] == state and got["next_action"] == next_action, (i, got)
        assert type(got["effects"]) is int and got["effects"] == effects, (i, got)
        assert type(got["units"]) is int and got["units"] == actions[0][1] * effects, (i, got)
        assert packet["actions"] == actions
    for invalid in [0, -1, True, 3.0, "3"]:
        try:
            run({"intent": "BOX-07", "adapter": "label", "actions": [buy(n=invalid)]})
        except ValueError:
            continue
        raise AssertionError(invalid)
    print(len(histories), "histories and 5 invalid quantities passed")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without optimization")
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    path = Path(__file__).with_name({"domain": "domain.py", "kit": "kit.py"}[sys.argv[1]])
    test(runpy.run_path(str(path))["run"], "--extended" in sys.argv)
