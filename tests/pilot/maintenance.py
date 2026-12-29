"""Two fixed maintenance tasks. No adapter code is imported by this module."""

from copy import deepcopy


def check(run, stage):
    def buy(point="none", n=3):
        return ["attempt", n, point]

    restart = ["restart"]
    no = ["resolve", "not_bought"]
    unknown = ["resolve", "unknown"]
    yes = ["resolve", "bought"]
    cases = [
        (
            [buy("before_buy"), unknown, restart, buy()],
            "uncertain ignored restored blocked",
            "uncertain",
            0,
            "reconcile",
        ),
        (
            [buy("after_buy"), unknown, buy(), yes, buy()],
            "uncertain ignored blocked confirmed replayed",
            "confirmed",
            1,
            "done",
        ),
        (
            [buy("before_buy"), no, unknown, buy(n=4), buy(), unknown],
            "uncertain cleared ignored conflict purchased ignored",
            "confirmed",
            1,
            "done",
        ),
    ]
    if stage >= 2:

        def proof(verb, n=1, ident="BOX-07", qty=3):
            return ["resolve", verb, ident, n, qty]

        cases.extend(
            [
                (
                    [
                        buy("after_buy"),
                        proof("bought", ident="OTHER"),
                        proof("bought", qty=7),
                        buy(),
                        proof("bought"),
                    ],
                    "uncertain ignored ignored blocked confirmed",
                    "confirmed",
                    1,
                    "done",
                ),
                (
                    [
                        buy("before_buy"),
                        proof("not_bought"),
                        restart,
                        buy("after_buy"),
                        proof("bought"),
                        buy(),
                        proof("bought", 2),
                    ],
                    "uncertain cleared restored uncertain ignored blocked confirmed",
                    "confirmed",
                    1,
                    "done",
                ),
                (
                    [
                        buy("before_buy"),
                        no,
                        buy(n=4),
                        buy("before_buy"),
                        proof("not_bought"),
                        restart,
                        buy(),
                    ],
                    "uncertain cleared conflict uncertain ignored restored blocked",
                    "uncertain",
                    0,
                    "reconcile",
                ),
                (
                    [
                        buy("before_buy"),
                        proof("not_bought", 2),
                        proof("unknown"),
                        buy(),
                        proof("not_bought"),
                        restart,
                    ],
                    "uncertain ignored ignored blocked cleared restored",
                    "pending",
                    0,
                    "retry_same",
                ),
                (
                    [buy("after_buy"), restart, buy(), proof("bought"), proof("not_bought"), buy()],
                    "uncertain restored blocked confirmed ignored replayed",
                    "confirmed",
                    1,
                    "done",
                ),
            ]
        )
    for index, (actions, outcomes, state, count, next_action) in enumerate(cases, 1):
        data = {"adapter": "label", "intent": "BOX-07", "actions": deepcopy(actions)}
        value = run(data)
        assert value == dict(
            outcomes=outcomes.split(),
            state=state,
            effects=count,
            units=3 * count,
            next_action=next_action,
        ), (index, value)
        assert type(value["effects"]) is int and type(value["units"]) is int
        assert data["actions"] == actions
    if stage >= 2:
        for invalid in (
            ["resolve", "bought", "BOX-07", 0, 3],
            ["resolve", "bought", "BOX-07", True, 3],
            ["resolve", "bought", "", 1, 3],
            ["resolve", "bought", "BOX-07", 1, 0],
        ):
            try:
                run(
                    {"adapter": "label", "intent": "BOX-07", "actions": [buy("after_buy"), invalid]}
                )
            except ValueError:
                continue
            raise AssertionError(invalid)
    print("Additional histories verified", len(cases))
