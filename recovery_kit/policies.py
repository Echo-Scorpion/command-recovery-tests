"""Deterministic policies. Only the runner knows which checkpoint will interrupt."""

from dataclasses import dataclass, replace
from typing import ClassVar

from .model import Checkpoint, Decision, Evidence, PacketError, Record


class Adapter:
    """Subclass for a trusted local simulation. Instances do not survive restart."""

    points: ClassVar[tuple[str, ...]] = ()
    proofs: ClassVar[tuple[str, ...]] = ()
    followups: ClassVar[dict[str, tuple[str, ...]]] = {}
    remote: ClassVar[bool] = False
    stock_service: ClassVar[bool] = False
    replayable: ClassVar[frozenset[str]] = frozenset({"committed", "confirmed"})

    def __init__(self, intent: str) -> None:
        self.intent = intent

    def restore(self, saved: Record) -> Decision:
        return Decision("restored")

    def next_action(self, saved: Record) -> str:
        return {
            "pending": "retry_same",
            "uncertain": "reconcile",
            "committed": "done",
            "confirmed": "done",
        }[saved.state]

    def attempt(self, saved: Record | None, quantity: int) -> Decision:
        if saved is not None:
            if saved.quantity != quantity:
                return Decision("conflict")
            if saved.state in self.replayable:
                return Decision("replayed")
            if saved.state != "pending":
                return Decision("blocked")
        attempt = 1 if saved is None else saved.attempt + 1
        return self.begin(Record(self.intent, quantity, "pending", attempt))

    def begin(self, pending: Record) -> Decision:
        raise NotImplementedError

    def resolve(self, saved: Record, proof: str) -> Decision:
        raise PacketError("this adapter does not support resolution")

    def followup(self, saved: Record, operation: str) -> Decision:
        raise PacketError("this adapter has no follow-up operation")

    def reconcile(self, saved: Record, evidence: Evidence) -> Decision:
        if not evidence.matches(saved):
            return Decision("ignored")
        return self.resolve(saved, evidence.verdict)

    def review(self, saved: Record, evidence: Evidence) -> Decision:
        raise PacketError("this adapter has no external receipt ledger")


class Receipt(Adapter):
    points = ("before_commit", "after_commit", "none")

    def begin(self, pending: Record) -> Decision:
        committed = replace(pending, state="committed")
        return Decision(
            "recorded",
            (
                Checkpoint("before_commit", pending),
                Checkpoint("after_commit", committed, "receipt", "reply_lost"),
            ),
        )


@dataclass(frozen=True, slots=True)
class AcknowledgedWrite:
    """Shared interruption points only. The adapter specifies evidence and retry rules."""

    kind: str
    success: str
    before: str = "after_prepare"
    after: str = "after_send"

    def __post_init__(self) -> None:
        if not all(name.strip() for name in (self.kind, self.success, self.before, self.after)):
            raise ValueError("write and checkpoint names must be nonempty")
        if len(set(self.points)) != len(self.points):
            raise ValueError("checkpoint names must be distinct")

    @property
    def points(self) -> tuple[str, ...]:
        return (self.before, self.after, "before_record_ack", "after_ack", "none")

    def begin(
        self, pending: Record, *, waiting: str = "uncertain", complete: str = "confirmed"
    ) -> Decision:
        return Decision(
            self.success,
            (
                Checkpoint(self.before, replace(pending, state=waiting), interrupted="uncertain"),
                Checkpoint(self.after, effect=self.kind, interrupted="uncertain"),
                Checkpoint("before_record_ack", interrupted="uncertain"),
                Checkpoint("after_ack", replace(pending, state=complete), interrupted="reply_lost"),
            ),
        )


class SimulatedPrint(Adapter):
    job = AcknowledgedWrite("print", "printed")
    points = job.points
    proofs = ("sent", "not_sent", "unknown")

    def begin(self, pending: Record) -> Decision:
        return self.job.begin(pending)

    def resolve(self, saved: Record, proof: str) -> Decision:
        if saved.state != "uncertain" or proof not in {"sent", "not_sent"}:
            return Decision("ignored")
        state, result = ("confirmed", "confirmed") if proof == "sent" else ("pending", "cleared")
        return Decision(result, (Checkpoint("resolution", replace(saved, state=state)),))


class Label(Adapter):
    """Buying a label and dispatching that label have distinct acknowledgements."""

    purchase = AcknowledgedWrite("label", "purchased", "before_buy", "after_buy")
    dispatch = AcknowledgedWrite("dispatch", "dispatched")
    points = purchase.points
    proofs = ("bought", "not_bought", "sent", "not_sent", "unknown")
    followups: ClassVar[dict[str, tuple[str, ...]]] = {"dispatch": dispatch.points}
    replayable = frozenset({"confirmed", "dispatch_uncertain", "dispatch_pending", "dispatched"})

    def begin(self, pending: Record) -> Decision:
        return self.purchase.begin(pending)

    def next_action(self, saved: Record) -> str:
        actions = {
            "dispatch_pending": "retry_dispatch",
            "dispatch_uncertain": "reconcile",
            "dispatched": "done",
        }
        return actions[saved.state] if saved.state in actions else super().next_action(saved)

    def followup(self, saved: Record, operation: str) -> Decision:
        if saved.state == "dispatched":
            return Decision("replayed")
        if saved.state not in {"confirmed", "dispatch_pending"}:
            return Decision("blocked")
        prepared = replace(saved, dispatch_attempt=saved.dispatch_attempt + 1)
        return self.dispatch.begin(prepared, waiting="dispatch_uncertain", complete="dispatched")

    def reconcile(self, saved: Record, evidence: Evidence) -> Decision:
        if evidence.verdict in {"sent", "not_sent"}:
            if not evidence.matches(replace(saved, attempt=saved.dispatch_attempt)):
                return Decision("ignored")
            return self.resolve(saved, evidence.verdict)
        return super().reconcile(saved, evidence)

    def resolve(self, saved: Record, proof: str) -> Decision:
        if saved.state == "uncertain" and proof in {"bought", "not_bought"}:
            state = "confirmed" if proof == "bought" else "pending"
        elif saved.state == "dispatch_uncertain" and proof in {"sent", "not_sent"}:
            state = "dispatched" if proof == "sent" else "dispatch_pending"
        else:
            return Decision("ignored")
        outcome = "cleared" if proof.startswith("not_") else "confirmed"
        return Decision(outcome, (Checkpoint("resolution", replace(saved, state=state)),))


class Transfer(Adapter):
    """Move one fixed lot from the source, through transit, to its destination."""

    points = ("before_ship", "after_ship", "none")
    followups: ClassVar[dict[str, tuple[str, ...]]] = {
        "receive": ("before_receive", "after_receive", "none")
    }
    replayable = frozenset({"in_transit", "received"})

    def next_action(self, saved: Record) -> str:
        if saved.state == "in_transit":
            return "receive"
        if saved.state == "received":
            return "done"
        return super().next_action(saved)

    def begin(self, pending: Record) -> Decision:
        shipped = replace(pending, state="in_transit")
        return Decision(
            "shipped",
            (
                Checkpoint("before_ship", pending),
                Checkpoint("after_ship", shipped, "ship", "reply_lost"),
            ),
        )

    def followup(self, saved: Record, operation: str) -> Decision:
        if saved.state == "received":
            return Decision("replayed")
        if saved.state != "in_transit":
            return Decision("blocked")
        received = replace(saved, state="received")
        return Decision(
            "received",
            (
                Checkpoint("before_receive"),
                Checkpoint("after_receive", received, "receive", "reply_lost"),
            ),
        )


class _RemoteCommand(Adapter):
    """A write owner can report completion or irreversibly refuse a delivery."""

    remote = True
    effect_kind: ClassVar[str]
    success: ClassVar[str]
    points = (
        "before_connect",
        "after_prepare",
        "in_flight",
        "after_send",
        "before_record_ack",
        "after_ack",
        "none",
    )

    def begin(self, pending: Record) -> Decision:
        return Decision(
            self.success,
            (
                Checkpoint("before_connect", pending),
                Checkpoint(
                    "after_prepare", replace(pending, state="uncertain"), interrupted="uncertain"
                ),
                Checkpoint("in_flight", interrupted="uncertain"),
                Checkpoint("after_send", effect=self.effect_kind, interrupted="uncertain"),
                Checkpoint("before_record_ack", interrupted="uncertain"),
                Checkpoint(
                    "after_ack", replace(pending, state="confirmed"), interrupted="reply_lost"
                ),
            ),
        )

    def review(self, saved: Record, evidence: Evidence) -> Decision:
        if saved.state != "uncertain" or not evidence.matches(saved):
            return Decision("ignored")
        if evidence.verdict == "applied":
            result, state = "confirmed", "confirmed"
        elif evidence.verdict == "fenced":
            result, state = "cleared", "pending"
        else:
            return Decision("unknown")
        return Decision(result, (Checkpoint("proof", replace(saved, state=state)),))


class RemoteReceipt(_RemoteCommand):
    """A separate authority owns the stock change."""

    stock_service = True
    effect_kind = "remote_receipt"
    success = "recorded"


class QueuedPrint(_RemoteCommand):
    """A simulated queue that can both check and irrevocably refuse a job."""

    effect_kind = "queued_print"
    success = "printed"


BUILTINS: dict[str, type[Adapter]] = {
    "queued_print": QueuedPrint,
    "transfer": Transfer,
    "label": Label,
    "receipt": Receipt,
    "print": SimulatedPrint,
    "remote_receipt": RemoteReceipt,
}
