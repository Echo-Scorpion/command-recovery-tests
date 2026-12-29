"""A human-readable view, separate from the fixed five-field result."""

from __future__ import annotations

from dataclasses import asdict
from itertools import pairwise
from typing import TYPE_CHECKING

from .model import Step

if TYPE_CHECKING:
    from .runner import Report


def why(step: Step) -> str:
    if not step.readable:
        return "The journal has not been restored. Reopen it before making a recovery decision."
    if step.outcome == "conflict":
        return "The quantity differs from the first request. Keep the original payload."
    if step.outcome == "stale":
        return "Another owner advanced this attempt. Read the current record before acting."
    if step.action.name in {"snapshot", "test_passed"} and step.next_action == "reconcile":
        return "A balance, revision or passing test supplies no proof of this specific write."
    if step.outcome == "offline":
        return "Reconnect before contacting the write owner. Reconnection sends nothing."
    if step.outcome == "ignored" and step.action.proof == "unknown":
        return "An inconclusive review establishes neither completion nor permission to retry."
    if step.outcome == "ignored" and step.evidence:
        current = (
            step.record.dispatch_attempt
            if step.record.state.startswith("dispatch")
            and step.evidence.verdict in {"sent", "not_sent"}
            else step.record.attempt
        )
        if step.evidence.intent == step.record.intent and step.evidence.attempt < current:
            return "This reply concerns an earlier attempt. Investigate contradictory evidence separately."
        return "The evidence does not apply to the active stage, intent, payload or attempt."
    if step.outcome == "unknown":
        return "The owner cannot prove completion or exclude a future delivery. Do not repeat."
    if step.outcome == "confirmed":
        return "Matching proof identifies the original effect. No new work was performed."
    if step.outcome == "delivered":
        return "The simulator observed delivery. The caller still needs a receipt from the owner."
    if step.outcome == "replayed":
        return "Return the saved completion without another effect."
    if step.outcome == "cleared":
        return "Negative proof permits a matching retry. Clearance itself does no work."
    if step.next_action == "reconcile":
        return "No conclusive proof for this attempt. Check the original operation before retrying."
    if step.next_action == "retry_same":
        return "Only the original intent and payload may be attempted again."
    if step.next_action == "retry_dispatch":
        return "Dispatch was cleared. Preserve the original purchase and retry dispatch alone."
    if step.next_action == "receive":
        return "The lot left the source. Receive it at the destination without another debit."
    if step.next_action == "done":
        return "The journal contains completion evidence for this intent."
    return "The next operation depends on the saved stage."


def actions_to_recovery(report: Report) -> int | None:
    """Count from the first interruption to a visible answer for that stage."""
    interrupted: int | None = None
    stage = ""
    for i, step in enumerate(report.steps):
        if step.outcome in {"uncertain", "interrupted", "reply_lost", "invalid_record"}:
            if interrupted is None:
                interrupted = i
                stage = step.action.operation
        elif interrupted is not None:
            if stage == "restart" and step.outcome == "restored":
                return i - interrupted
            if step.outcome == "confirmed" or (
                step.action.operation == stage
                and step.outcome
                in {
                    "replayed",
                    "recorded",
                    "printed",
                    "purchased",
                    "dispatched",
                    "shipped",
                    "received",
                }
            ):
                return i - interrupted
    return None if interrupted is not None else 0


def _lost_work(report: Report) -> int:
    """Count distinct stages reported complete without their effect at that time."""
    missing: set[str] = set()
    seen: set[str] = set()
    for step in report.steps:
        seen.update(e.kind for e in step.effects)
        if step.next_action == "done":
            required = {
                "dispatched": {"label", "dispatch"},
                "received": {"ship", "receive"},
            }.get(step.record.state, {report.packet.adapter})
            if report.packet.adapter in {
                "receipt",
                "print",
                "queued_print",
                "remote_receipt",
                "transfer",
                "label",
            }:
                missing.update(required - seen)
            elif not seen:
                missing.add(report.packet.adapter)
    return len(missing)


def _unsafe_retries(report: Report) -> int:
    return sum(
        (previous.record.state, step.action.operation)
        in {("uncertain", "attempt"), ("dispatch_uncertain", "dispatch")}
        and (
            step.outcome not in {"blocked", "conflict", "stale"}
            or bool(step.effects or step.writes)
        )
        for previous, step in pairwise(report.steps)
    )


def explain(report: Report) -> dict[str, object]:
    """Observer data is attached here only after a run has ended."""
    return {
        "result": report.result(),
        "metrics": {
            "actions_to_recovery": actions_to_recovery(report),
            "restarts": sum(s.action.name == "restart" for s in report.steps),
            "blocked": sum(s.outcome == "blocked" for s in report.steps),
            "writes": sum(len(s.writes) for s in report.steps),
            "duplicates": len(report.effects) - len({(e.intent, e.kind) for e in report.effects}),
            "lost_work": _lost_work(report),
            "unsafe_retries": _unsafe_retries(report),
            "unresolved": report.steps[-1].next_action in {"reconcile", "restore"},
        },
        "steps": [
            {
                "action": step.action.wire(),
                "outcome": step.outcome,
                "journal": asdict(step.record) if step.readable else None,
                "generation": step.generation,
                "observer": [event.kind for event in step.effects],
                "writes": [event.kind for event in step.writes],
                "checkpoints": [
                    {
                        "point": boundary.point,
                        "saved": asdict(boundary.record)
                        if step.readable and boundary.record is not None
                        else None,
                        "write": boundary.effect,
                    }
                    for boundary in step.checkpoints
                ],
                "reading": asdict(step.reading) if step.reading else None,
                "evidence": asdict(step.evidence) if step.evidence else None,
                "inventory": asdict(step.inventory) if step.inventory else None,
                "stock": step.stock if report.packet.adapter == "receipt" else None,
                "next_action": step.next_action,
                "why": why(step),
            }
            for step in report.steps
        ],
    }
