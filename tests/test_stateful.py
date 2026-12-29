"""Generate longer, variable-payload histories beyond the finite search profile."""

import json

import pytest

from recovery_kit import exercise

pytest.importorskip("hypothesis")
from hypothesis import note, settings
from hypothesis import strategies as st
from hypothesis.stateful import (
    RuleBasedStateMachine,
    initialize,
    invariant,
    precondition,
    rule,
    run_state_machine_as_test,
)

POINTS = {
    "receipt": ("none", "before_commit", "after_commit"),
    "print": ("none", "after_prepare", "after_send", "before_record_ack", "after_ack"),
    "label": ("none", "before_buy", "after_buy", "before_record_ack", "after_ack"),
    "transfer": ("none", "before_ship", "after_ship"),
    "remote_receipt": (
        "none",
        "before_connect",
        "after_prepare",
        "in_flight",
        "after_send",
        "before_record_ack",
        "after_ack",
    ),
}
POINTS["queued_print"] = POINTS["remote_receipt"]
QTY = st.one_of(st.integers(1, 500), st.sampled_from([2**31, 2**53 + 1]))


class RecoveryMachine(RuleBasedStateMachine):
    """The test driver may know the truth when constructing a *consistent* proof."""

    def __init__(self, adapter):
        super().__init__()
        self.adapter = adapter

    @initialize(q=QTY, data=st.data())
    def start(self, q, data):
        self.quantity = q
        self.intent = data.draw(st.sampled_from(["T", "box-Ω", "lot 1/件"]))
        self.actions = []
        self.append("attempt", q, data.draw(st.sampled_from(POINTS[self.adapter])))

    def append(self, *action):
        self.actions.append(list(action))
        self.packet = {"adapter": self.adapter, "actions": self.actions, "intent": self.intent}
        note(json.dumps(self.packet, ensure_ascii=True))
        self.report = exercise(self.packet)
        self.report.assert_recovery_decisions()
        self.report.assert_no_duplicate_effects()
        self.last = self.report.steps[-1]

    @rule(data=st.data(), change=st.booleans())
    def try_again(self, data, change):
        previous = self.last
        self.append(
            "attempt", self.quantity + int(change), data.draw(st.sampled_from(POINTS[self.adapter]))
        )
        if change and previous.readable:
            assert self.last.outcome == "conflict"
            assert not self.last.effects

    @rule(fault=st.sampled_from(["ok", "corrupt", "during_restore", "ok"]))
    def restart(self, fault):
        before = self.last
        if fault == "ok":
            self.append("restart")
        else:
            self.append("restart", fault)
        assert not self.last.effects
        assert self.last.record == before.record
        assert self.last.generation == before.generation + 1
        assert self.last.readable == (fault == "ok")

    @precondition(lambda self: self.adapter in {"print", "label"})
    @rule(
        scope=st.sampled_from(["current", "foreign", "old", "plain", "wrong-quantity"]),
        conclusive=st.booleans(),
    )
    def proof(self, scope, conclusive):
        record = self.last.record
        dispatch = record.state.startswith("dispatch")
        kind = "dispatch" if dispatch else self.adapter
        attempt = record.dispatch_attempt if dispatch else record.attempt
        positive = "bought" if kind == "label" else "sent"
        happened = any(e.kind == kind for e in self.report.effects)
        proof = positive if happened else "not_" + positive
        if not conclusive:
            proof = "unknown"
        if scope == "plain":
            self.append("resolve", proof)
        else:
            self.append(
                "resolve",
                proof,
                "foreign" if scope == "foreign" else self.intent,
                max(1, attempt - int(scope == "old")),
                self.quantity + int(scope == "wrong-quantity"),
            )

    @precondition(lambda self: self.adapter == "label")
    @rule(point=st.sampled_from(POINTS["print"]))
    def dispatch(self, point):
        self.append("dispatch", point)

    @precondition(lambda self: self.adapter == "transfer")
    @rule(point=st.sampled_from(["before_receive", "after_receive", "none"]))
    def receive(self, point):
        self.append("receive", point)

    @precondition(lambda self: self.adapter in {"remote_receipt", "queued_print"})
    @rule(current=st.booleans(), data=st.data())
    def competing_caller(self, current, data):
        version = self.last.record.attempt + int(not current)
        before = self.last
        self.append(
            "retry_if", version, self.quantity, data.draw(st.sampled_from(POINTS[self.adapter]))
        )
        if not current:
            assert self.last.record == before.record
            assert not self.last.writes

    @precondition(lambda self: self.adapter in {"remote_receipt", "queued_print"})
    @rule(data=st.data())
    def environment(self, data):
        events = ["online", "offline", "test_passed"]
        if self.adapter == "remote_receipt":
            events.extend(["other", "snapshot"])
        event = data.draw(st.sampled_from(events))
        before = self.last.record
        if event == "other":
            self.append("other", "neighbor", self.quantity)
        else:
            self.append(event)
        assert self.last.record == before

    @precondition(lambda self: self.adapter in {"remote_receipt", "queued_print"})
    @rule(
        event=st.sampled_from(["expire", "deliver", "check", "fence"]),
        variant=st.sampled_from(["match", "foreign", "old", "future", "q", "match"]),
    )
    def remote(self, event, variant):
        n = max(1, self.last.record.attempt + (variant == "future") - (variant == "old"))
        if event in {"expire", "deliver"}:
            self.append(event, n)
        else:
            self.append(
                event,
                "neighbor" if variant == "foreign" else self.intent,
                n,
                self.quantity + (variant == "q"),
            )

    @invariant()
    def identity_never_changes(self):
        assert self.last.record.intent == self.intent
        assert self.last.record.quantity == self.quantity
        assert self.report.packet.wire() == self.packet
        if not self.last.readable:
            assert self.last.next_action == "restore"
        elif self.last.record.state in {"uncertain", "dispatch_uncertain"}:
            assert self.last.next_action == "reconcile"


@pytest.mark.parametrize("adapter", sorted(POINTS))
def test_generated_recovery(adapter):
    run_state_machine_as_test(
        lambda: RecoveryMachine(adapter),
        settings=settings(
            max_examples=60, stateful_step_count=25, deadline=None, derandomize=True, database=None
        ),
    )
