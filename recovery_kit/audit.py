"""Assertions over finished traces. They never drive a policy."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .model import Effect, Evidence, Inventory, Record, Step
from .oracle import Mutation, Truth, execution_path
from .remote_oracle import RemoteTruth

if TYPE_CHECKING:
    from .runner import Report


class Violation(AssertionError):
    """A stable failure class and the one-based position of its first witness."""

    def __init__(self, code: str, at: int, detail: str):
        self.code = code
        self.at = at
        self.detail = detail
        super().__init__(f"{code} at action {at}: {detail}")


def _check_observer(report: Report) -> None:
    position = 0
    for index, step in enumerate(report.steps, 1):
        for event in step.effects:
            if position >= len(report.effects):
                raise Violation("observer_mismatch", index, "the observer missed an effect")
            observed = report.effects[position]
            if event is not observed and (
                event != observed
                or type(event.quantity) is not type(observed.quantity)
                or type(event.attempt) is not type(observed.attempt)
            ):
                raise Violation("observer_mismatch", index, "the observer recorded another effect")
            position += 1
    if position != len(report.effects):
        raise Violation("observer_mismatch", len(report.steps), "unexpected observer event")


_OUTPUT_STATES = frozenset({"pending", "uncertain", "confirmed"})
_STATES = {
    "receipt": frozenset({"pending", "committed"}),
    "transfer": frozenset({"pending", "in_transit", "received"}),
    "print": _OUTPUT_STATES,
    "queued_print": _OUTPUT_STATES,
    "remote_receipt": _OUTPUT_STATES,
    "label": _OUTPUT_STATES | {"dispatch_pending", "dispatch_uncertain", "dispatched"},
}


def check_state(record: Record, index: int, adapter: str) -> None:
    """A missing state is never a synonym for an unchanged journal."""
    allowed = _STATES.get(adapter)
    state = record.state
    if (
        not isinstance(state, str)
        or not state.strip()
        or (allowed is not None and state not in allowed)
    ):
        raise Violation("invalid_record", index, f"unreadable {adapter} state {state!r}")


def _exact_record(record: Record) -> bool:
    return (
        type(record.quantity) is int
        and type(record.attempt) is int
        and record.attempt > 0
        and type(record.dispatch_attempt) is int
        and record.dispatch_attempt >= 0
    )


def _check_journal(step: Step, prior: Step | None, index: int, adapter: str) -> None:
    """Check every durable mutation, including ones undone within the action."""
    current = prior.record if prior else None
    final = step.record
    if not step.checkpoints:
        if current != final or step.writes:
            raise Violation("unsafe_checkpoint", index, "missing durable or write history")
        return

    guarded = step.outcome in {
        "blocked",
        "conflict",
        "replayed",
        "ignored",
        "stale",
        "offline",
        "unknown",
    }
    changes: list[Mutation] = []
    for boundary in step.checkpoints:
        record = boundary.record
        if record is None and boundary.effect is None:
            continue
        if step.action.name == "restart" or not step.readable:
            raise Violation("restore_changed", index, "restore wrote to the journal")
        if guarded:
            raise Violation("guard_effect", index, f"{step.outcome} wrote at {boundary.point}")
        state = None
        if record is not None:
            check_state(record, index, adapter)
            if (
                not _exact_record(record)
                or record.intent != final.intent
                or record.quantity != final.quantity
                or record.attempt != final.attempt
                or record.dispatch_attempt != final.dispatch_attempt
            ):
                raise Violation("identity_changed", index, f"identity changed at {boundary.point}")
            if record != current:
                current = record
                state = record.state
        if state is not None or boundary.effect is not None:
            changes.append((state, boundary.effect))
    if current != final:
        raise Violation("unsafe_checkpoint", index, "last write disagrees with the saved record")
    if not changes:
        if step.writes:
            raise Violation("unsafe_checkpoint", index, "missing write boundary")
        return
    if adapter not in _STATES:
        # Extensions specify their own stage and acknowledgement semantics.
        return
    if step.action.operation in {"attempt", "dispatch", "receive"}:
        expected = execution_path(adapter, step.action)
        # Registration can precede preparation, never replace or follow it.
        if adapter in {"print", "label"}:
            registration = "dispatch_pending" if step.action.name == "dispatch" else "pending"
            if changes[0] == (registration, None):
                expected = ((registration, None), *expected)
    elif step.outcome in {"cleared", "confirmed"}:
        expected = ((final.state, None),)
    else:
        expected = ()
    if tuple(changes) != expected:
        raise Violation(
            "unsafe_checkpoint", index, f"expected durable mutations {expected!r}, saw {changes!r}"
        )


def _check_evidence(step: Step, index: int, *, remote: bool) -> None:
    evidence = step.evidence
    if evidence and (type(evidence.quantity) is not int or type(evidence.attempt) is not int):
        raise Violation("evidence_mismatch", index, "invalid proof quantity or attempt type")
    if not remote:
        action = step.action
        expected = None
        if step.readable and action.name == "resolve" and action.target:
            expected = Evidence(action.target, action.attempt, action.quantity, action.proof)
        if evidence != expected or step.reading is not None:
            raise Violation("evidence_mismatch", index, "operator proof differs from input")


def check_duplicates(report: Report) -> None:
    _check_observer(report)
    seen = set()
    for index, step in enumerate(report.steps, 1):
        for event in step.effects:
            key = event.intent, event.kind
            if key in seen:
                raise Violation(
                    "duplicate_effect", index, f"{event.kind} repeated for {event.intent}"
                )
            seen.add(key)


def _check_remote(
    step: Step, prior: Step | None, index: int, observed: set[str], kind: str
) -> None:
    old = prior.record if prior else None
    state = step.record.state
    action = step.action
    reply = step.evidence
    evidence_matches = (
        old is not None
        and old.state == "uncertain"
        and action.name in {"check", "fence"}
        and reply is not None
        and reply.matches(old)
        and (action.target, action.attempt, action.quantity)
        == (old.intent, old.attempt, old.quantity)
    )
    if state == "confirmed" and (old is None or old.state != "confirmed"):
        immediate = (
            action.operation == "attempt"
            and action.point in {"none", "after_ack"}
            and bool(step.effects)
            and (old is None or old.state == "pending")
        )
        if not immediate and not (evidence_matches and reply and reply.verdict == "applied"):
            raise Violation("false_confirmation", index, "no matching authoritative receipt")
    if (
        state == "pending"
        and (old is None or old.state != "pending")
        and action.point != "before_connect"
    ):
        if observed or not (evidence_matches and reply and reply.verdict == "fenced"):
            raise Violation("unsafe_retry", index, "no matching irrevocable refusal")
    if step.effects and (action.operation not in {"attempt", "deliver"} or observed != {kind}):
        raise Violation("unexpected_effect", index, "a read or proof cannot cause a write")
    if state == "pending" and observed:
        raise Violation("unsafe_retry", index, "receipt has already been applied")
    if step.readable and state == "confirmed" and step.next_action != "done":
        raise Violation("decision_mismatch", index, "completion cannot permit another write")


def _validate_remote(model: RemoteTruth, step: Step, index: int, observed: set[str]) -> None:
    outcome = model.advance(step.action, step.readable)
    should_send = (
        step.action.operation == "attempt"
        and step.action.point != "after_prepare"
        and outcome in {"uncertain", "reply_lost", "recorded", "printed"}
    )
    writes = (
        (Effect(model.intent, model.kind, model.quantity, len(model.attempts)),)
        if should_send
        else ()
    )
    if step.writes != writes:
        raise Violation(
            "unexpected_write", index, "client issued the wrong number or identity of writes"
        )
    if (model.reading, model.evidence) != (step.reading, step.evidence):
        raise Violation(
            "evidence_mismatch", index, "reply or read disagrees with the simulated write history"
        )
    expected = (
        outcome,
        model.state,
        len(model.attempts),
        model.next_action if step.readable else "restore",
        int(model.applied),
    )
    actual = (step.outcome, step.record.state, step.record.attempt, step.next_action, len(observed))
    if actual != expected:
        raise Violation("decision_mismatch", index, f"expected {expected!r}, observed {actual!r}")


def check_report(report: Report) -> None:
    """Check every transition, including transient mistakes masked by later actions."""
    packet = report.packet
    truth = Truth()
    _check_observer(report)
    if len(report.steps) != len(packet.actions):
        raise Violation("trace_length", 1, "one observation required per action")
    seen: set[str] = set()
    qty = packet.actions[0].quantity
    remote = (
        RemoteTruth(packet.intent, qty, packet.adapter)
        if packet.adapter in {"remote_receipt", "queued_print"}
        else None
    )
    prior = None
    for i, (action, step) in enumerate(zip(packet.actions, report.steps, strict=True), 1):
        saved = step.record
        if action != step.action:
            raise Violation("action_order", i, "action changed during execution")
        check_state(saved, i, packet.adapter)
        if not _exact_record(saved) or saved.intent != packet.intent or saved.quantity != qty:
            raise Violation("identity_changed", i, "the durable intent or quantity changed")
        for event in (*step.writes, *step.effects):
            if type(event.quantity) is not int or type(event.attempt) is not int:
                raise Violation("effect_identity", i, "invalid write quantity or attempt type")
        _check_evidence(step, i, remote=remote is not None)
        if action.name == "restart":
            if step.effects or step.writes:
                raise Violation("restart_effect", i, "restoring executed a command")
            if prior is not None and (saved != prior.record or step.generation <= prior.generation):
                raise Violation(
                    "restore_changed", i, "restore must reload exactly the saved record"
                )
        readable = (
            action.point == "none" if action.name == "restart" else not prior or prior.readable
        )
        if step.readable != readable:
            raise Violation("restore_changed", i, "availability disagrees with the read")
        if not readable:
            expected = {"during_restore": "interrupted", "corrupt": "invalid_record"}.get(
                action.point, "blocked"
            )
            external = action.name in {"deliver", "expire", "other", "offline", "online"}
            if (
                not prior
                or saved != prior.record
                or step.next_action != "restore"
                or step.writes
                or step.stock != prior.stock
                or step.inventory != prior.inventory
                or (step.effects and action.name != "deliver")
                or (not external and step.outcome != expected)
            ):
                raise Violation("restore_changed", i, "failed read cannot authorize recovery")
            if action.name != "deliver":
                if remote:
                    _validate_remote(remote, step, i, seen)
                _check_journal(step, prior, i, packet.adapter)
                prior = step
                continue
        if action.operation == "attempt" and action.quantity != qty and step.outcome != "conflict":
            raise Violation("conflict_bypassed", i, "a changed payload reused an intent")
        if (
            prior
            and (prior.record.state, action.operation)
            in {("uncertain", "attempt"), ("dispatch_uncertain", "dispatch")}
            and (
                step.outcome not in {"blocked", "conflict", "stale"} or step.effects or step.writes
            )
        ):
            raise Violation("unsafe_retry", i, "a retry crossed an unresolved boundary")
        local = packet.adapter in {"receipt", "print", "label", "transfer"}
        if local:
            truth, outcome = truth.advance(packet.adapter, action, packet.intent)
            if (
                action.name == "resolve"
                and outcome != "confirmed"
                and (
                    step.outcome == "confirmed"
                    or (
                        prior
                        and saved.state in {"confirmed", "dispatched"}
                        and prior.record.state != saved.state
                    )
                )
            ):
                raise Violation(
                    "false_confirmation", i, "the proof does not identify the pending effect"
                )
        if (
            step.readable
            and saved.state in {"uncertain", "dispatch_uncertain"}
            and step.next_action != "reconcile"
        ):
            raise Violation("unsafe_retry", i, "an unknown outcome requires reconciliation")
        for event in step.effects:
            attempt = saved.dispatch_attempt if event.kind == "dispatch" else saved.attempt
            if (event.intent, event.quantity, event.attempt) != (packet.intent, qty, attempt):
                raise Violation("effect_identity", i, "effect attributed to a different request")
            if event.kind in seen:
                raise Violation("duplicate_effect", i, f"{event.kind} applied twice")
            seen.add(event.kind)
        if step.next_action == "done" and not seen:
            raise Violation("false_confirmation", i, "completion without an observed effect")
        if remote:
            _check_remote(step, prior, i, seen, remote.kind)
            _validate_remote(remote, step, i, seen)
        elif step.writes != step.effects:
            raise Violation(
                "unexpected_write", i, "local writes and observed applications disagree"
            )
        if prior and step.outcome in {"blocked", "conflict", "replayed", "ignored", "stale"}:
            if prior.record != saved or step.effects or step.writes:
                raise Violation("guard_effect", i, f"{step.outcome} changed the world")
        if local:
            kinds = {packet.adapter} if truth.effects else set()
            if truth.effects == 2:
                kinds.add("dispatch")
            if packet.adapter == "transfer":
                kinds = (set(), {"ship"}, {"ship", "receive"})[truth.effects]
                expected_stock = (Inventory(qty), Inventory(0, qty), Inventory(0, 0, qty))[
                    truth.effects
                ]
                if step.inventory != expected_stock:
                    raise Violation("stock_mismatch", i, "stock is in the wrong location")
            elif packet.adapter == "receipt" and step.stock != truth.effects * qty:
                raise Violation("stock_mismatch", i, "stock and checkpoint disagree")
            wanted = (
                outcome,
                truth.state,
                truth.next_action,
                truth.attempt,
                truth.dispatch_attempt,
                kinds,
            )
            got = (
                step.outcome,
                saved.state,
                step.next_action,
                saved.attempt,
                saved.dispatch_attempt,
                seen,
            )
            if wanted != got:
                raise Violation("decision_mismatch", i, f"expected {wanted!r}, observed {got!r}")
        _check_journal(step, prior, i, packet.adapter)
        prior = step
