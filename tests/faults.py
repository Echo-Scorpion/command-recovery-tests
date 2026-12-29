"""Deliberately broken implementations. None is selectable from the CLI."""

import json
from dataclasses import dataclass, replace
from pathlib import Path

from recovery_kit import (
    Adapter,
    Checkpoint,
    Decision,
    Receipt,
    RemoteReceipt,
    SimulatedPrint,
    Violation,
    exercise,
)
from recovery_kit.search import reduce_failure


class DoubleReceipt(Receipt):
    def attempt(self, saved, quantity):
        decision = super().attempt(saved, quantity)
        if decision.outcome == "replayed":
            return Decision("replayed", (Checkpoint("bad_repeat", saved, "receipt"),))
        return decision


class EarlyCommit(Receipt):
    def begin(self, pending):
        return Decision(
            "recorded", (Checkpoint("before_commit", replace(pending, state="committed")),)
        )


class SendOnOpen(SimulatedPrint):
    def restore(self, saved):
        return Decision("restored", (Checkpoint("wrong", effect="print"),))


class RetryUnknown(SimulatedPrint):
    def attempt(self, saved, quantity):
        if saved and saved.state == "uncertain" and saved.quantity == quantity:
            return self.begin(saved)
        return super().attempt(saved, quantity)


class GuessFromHiddenBit(SimulatedPrint):
    """Emulate a leaked 'did not send' bit without accessing an actual observer."""

    def next_action(self, saved):
        if saved.state == "uncertain":
            return "retry_same"
        return super().next_action(saved)


class LoseClearance(SimulatedPrint):
    def restore(self, saved):
        if saved.state == "pending":
            return Decision("restored", (Checkpoint("wrong", replace(saved, state="uncertain")),))
        return super().restore(saved)


class IgnoreConflict(SimulatedPrint):
    def attempt(self, saved, quantity):
        if saved and saved.state == "pending":
            return self.begin(saved)
        return super().attempt(saved, quantity)


class AcceptOldConfirmation(SimulatedPrint):
    def reconcile(self, saved, evidence):
        if evidence.verdict == "sent" and evidence.attempt < saved.attempt:
            return self.resolve(saved, "sent")
        return super().reconcile(saved, evidence)


class AcceptOldFence(RemoteReceipt):
    def review(self, saved, evidence):
        if evidence.verdict == "fenced" and saved.attempt > evidence.attempt:
            return Decision("cleared", (Checkpoint("wrong", replace(saved, state="pending")),))
        return super().review(saved, evidence)


class AnyMovement(RemoteReceipt):
    def review(self, saved, evidence):
        if saved.state == "uncertain" and evidence.verdict == "applied":
            return Decision("confirmed", (Checkpoint("wrong", replace(saved, state="confirmed")),))
        return super().review(saved, evidence)


@dataclass(frozen=True)
class Seed:
    adapter: type[Adapter]
    fixture: str
    code: str
    shortest: int


SEEDS = (
    Seed(DoubleReceipt, "01-lost-reply", "duplicate_effect", 2),
    Seed(EarlyCommit, "02-crash-before-commit", "false_confirmation", 1),
    Seed(SendOnOpen, "06-intent-before-send", "restart_effect", 2),
    Seed(RetryUnknown, "06-intent-before-send", "unsafe_retry", 2),
    Seed(GuessFromHiddenBit, "06-intent-before-send", "unsafe_retry", 1),
    Seed(LoseClearance, "13-clear-conflict-replay", "restore_changed", 3),
    Seed(IgnoreConflict, "13-clear-conflict-replay", "conflict_bypassed", 3),
    Seed(AcceptOldConfirmation, "43-stale-confirmation", "false_confirmation", 4),
)
OLD_FENCE = Seed(AcceptOldFence, "19-stale-proof", "unsafe_retry", 4)
FALSE_CONFIRMATION = Seed(AnyMovement, "16-other-movement", "false_confirmation", 3)


def witness(seed):
    path = Path(__file__).resolve().parents[1] / "examples" / seed.fixture / "input.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    exercise(data).assert_recovery_decisions()
    reduced = reduce_failure(data, seed.adapter)
    exercise(reduced).assert_recovery_decisions()
    bad = exercise(reduced, adapter_factory=seed.adapter)
    try:
        bad.assert_recovery_decisions()
    except Violation as exc:
        if exc.code != seed.code or len(reduced["actions"]) != seed.shortest:
            raise
        return {"violation": exc.code, "at": exc.at, "packet": reduced, "observed": bad.result()}
    raise AssertionError(f"seed was missed: {seed.adapter.__name__}")


if __name__ == "__main__":
    print(
        json.dumps(
            {
                seed.adapter.__name__: witness(seed)
                for seed in (*SEEDS, OLD_FENCE, FALSE_CONFIRMATION)
            },
            sort_keys=True,
        )
    )
