"""Independent specification for local workflows.

The enumerator and the auditor use this module. No policy or runner imports are
needed to predict what a history should do. The distinction between waiting
before and after a send exists only in the test model.
"""

from __future__ import annotations

from typing import NamedTuple

from .model import Action, PacketError

RECEIPT_POINTS = ("before_commit", "after_commit", "none")
PRINT_POINTS = ("after_prepare", "after_send", "after_ack", "none")

type Mutation = tuple[str | None, str | None]


def execution_path(adapter: str, action: Action) -> tuple[Mutation, ...]:
    """Durable state changes and issued writes, in order, for an executing action.

    A single pair means one indivisible mutation. A send must have a separate,
    earlier durable preparation. Read-only boundaries do not appear here.
    """
    cut = action.point
    if adapter == "receipt":
        if cut == "before_commit":
            return (("pending", None),)
        return (("pending", None), ("committed", "receipt"))
    if adapter == "transfer":
        if action.name == "receive":
            return () if cut == "before_receive" else (("received", "receive"),)
        if cut == "before_ship":
            return (("pending", None),)
        return (("pending", None), ("in_transit", "ship"))

    dispatch = action.name == "dispatch"
    path: list[Mutation] = []
    if adapter in {"remote_receipt", "queued_print"}:
        path.append(("pending", None))
        if cut == "before_connect":
            return tuple(path)
    path.append(("dispatch_uncertain" if dispatch else "uncertain", None))
    if cut not in {"after_prepare", "before_buy"}:
        path.append((None, "dispatch" if dispatch else adapter))
    if cut in {"after_ack", "none"}:
        path.append(("dispatched" if dispatch else "confirmed", None))
    return tuple(path)


class Truth(NamedTuple):
    state: str = "new"
    quantity: int = 0
    effects: int = 0
    attempt: int = 0
    dispatch_attempt: int = 0

    @property
    def next_action(self) -> str:
        if self.state == "in_transit":
            return "receive"
        if self.state in {"uncertain", "dispatch_uncertain"}:
            return "reconcile"
        if self.state == "dispatch_pending":
            return "retry_dispatch"
        if self.state == "pending":
            return "retry_same"
        return "done"

    def advance(self, adapter: str, action: Action, intent: str = "") -> tuple[Truth, str]:
        if action.name == "restart":
            return self, "restored"
        if action.name == "receive":
            if self.effects != 1:
                return self, "blocked" if not self.effects else "replayed"
            if action.point == "before_receive":
                return self, "interrupted"
            outcome = "received" if action.point == "none" else "reply_lost"
            return self._replace(state="received", effects=2), outcome
        if action.name == "dispatch":
            if self.state == "dispatched":
                return self, "replayed"
            if self.state not in {"confirmed", "dispatch_pending"}:
                return self, "blocked"
            new = self._replace(dispatch_attempt=self.dispatch_attempt + 1)
            if action.point in {"after_ack", "none"}:
                result = "dispatched" if action.point == "none" else "reply_lost"
                return new._replace(state="dispatched", effects=2), result
            count = 1 if action.point == "after_prepare" else 2
            return new._replace(state="dispatch_uncertain", effects=count), "uncertain"
        if action.name == "resolve":
            dispatch = self.state == "dispatch_uncertain"
            if not dispatch and self.state != "uncertain":
                return self, "ignored"
            if action.target and (
                action.target != intent
                or action.quantity != self.quantity
                or action.attempt != (self.dispatch_attempt if dispatch else self.attempt)
            ):
                return self, "ignored"
            positive = "bought" if adapter == "label" and not dispatch else "sent"
            if action.proof not in {positive, "not_" + positive}:
                return self, "ignored"
            applied = self.effects > int(dispatch)
            if applied != (action.proof == positive):
                raise PacketError("inconsistent fixture proof for this simulated send")
            if applied:
                return self._replace(state="dispatched" if dispatch else "confirmed"), "confirmed"
            return self._replace(state="dispatch_pending" if dispatch else "pending"), "cleared"
        qty = action.quantity
        if self.quantity and qty != self.quantity:
            return self, "conflict"
        if self.state == "uncertain":
            return self, "blocked"
        if self.effects:
            return self, "replayed"

        n = self.attempt + 1
        if adapter == "transfer":
            if action.point == "before_ship":
                return Truth("pending", qty, 0, n), "interrupted"
            outcome = "shipped" if action.point == "none" else "reply_lost"
            return Truth("in_transit", qty, 1, n), outcome
        if adapter == "receipt":
            if action.point == "before_commit":
                return Truth("pending", qty, 0, n), "interrupted"
            outcome = "recorded" if action.point == "none" else "reply_lost"
            return Truth("committed", qty, 1, n), outcome
        if action.point in {"none", "after_ack"}:
            outcome = "purchased" if adapter == "label" else "printed"
            if action.point == "after_ack":
                outcome = "reply_lost"
            return Truth("confirmed", qty, 1, n), outcome
        sent = int(action.point not in {"after_prepare", "before_buy"})
        return Truth("uncertain", qty, sent, n), "uncertain"
