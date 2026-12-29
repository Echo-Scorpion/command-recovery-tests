"""Offline reference model for the remote profile.

Fold inputs into one status per attempted movement. This model never calls the
simulated service, journal or policy. It predicts reads as well as mutations.
"""

from dataclasses import dataclass, field

from .model import Action, Evidence, Snapshot


@dataclass
class RemoteTruth:
    intent: str
    quantity: int
    kind: str
    state: str = "pending"
    attempts: list[str] = field(default_factory=list)
    others: dict[str, int] = field(default_factory=dict)
    expired: set[int] = field(default_factory=set)
    online: bool = True
    reading: Snapshot | None = None
    evidence: Evidence | None = None

    @property
    def applied(self) -> bool:
        return "applied" in self.attempts

    @property
    def next_action(self) -> str:
        return {"confirmed": "done", "pending": "retry_same", "uncertain": "reconcile"}[self.state]

    def advance(self, action: Action, readable: bool) -> str:
        self.reading, self.evidence = None, None
        name = action.name
        if name == "restart":
            return {
                "corrupt": "invalid_record",
                "during_restore": "interrupted",
                "none": "restored",
            }[action.point]
        if name in {"online", "offline"}:
            self.online = name == "online"
            return name
        if name == "other":
            self.others[action.target] = action.quantity
            return "external"
        if name == "expire":
            if action.attempt > len(self.attempts):
                return "ignored"
            self.expired.add(action.attempt)
            return "expired"
        if name == "deliver":
            offset = action.attempt - 1
            if offset >= len(self.attempts) or self.attempts[offset] != "in_flight":
                return "suppressed"
            self.attempts[offset] = "applied"
            return "delivered"
        if not readable:
            return "blocked"
        if name == "test_passed":
            return "ignored"
        if name in {"attempt", "retry_if"}:
            return self._attempt(action)
        if not self.online:
            return "offline"
        if name == "snapshot":
            self.reading = Snapshot(
                sum(self.others.values()) + self.quantity * self.applied,
                len(self.others) + int(self.applied),
            )
            return "observed"
        return self._query(action)

    def _attempt(self, action: Action) -> str:
        if action.quantity != self.quantity:
            return "conflict"
        if action.name == "retry_if" and action.attempt != len(self.attempts):
            return "stale"
        if self.state == "confirmed":
            return "replayed"
        if self.state == "uncertain":
            return "blocked"
        if not self.online:
            return "offline"
        cut = action.point
        if cut == "before_connect":
            self.attempts.append("local")
            return "interrupted"
        self.attempts.append(cut if cut in {"after_prepare", "in_flight"} else "applied")
        if cut in {"none", "after_ack"}:
            self.state = "confirmed"
            success = "printed" if self.kind == "queued_print" else "recorded"
            return success if cut == "none" else "reply_lost"
        self.state = "uncertain"
        return "uncertain"

    def _query(self, action: Action) -> str:
        own = action.target == self.intent and action.quantity == self.quantity
        relevant = own and self.state == "uncertain" and action.attempt == len(self.attempts)
        if action.name == "fence" and not relevant:
            return "ignored"
        verdict = "unknown"
        if own and action.attempt <= len(self.attempts) and action.attempt not in self.expired:
            status = self.attempts[action.attempt - 1]
            if status in {"applied", "fenced"}:
                verdict = status
            elif action.name == "fence":
                self.attempts[action.attempt - 1] = verdict = "fenced"
        elif self.others.get(action.target) == action.quantity and action.attempt == 1:
            verdict = "applied"
        self.evidence = Evidence(action.target, action.attempt, action.quantity, verdict)
        if not relevant:
            return "ignored"
        if verdict == "applied":
            self.state = "confirmed"
            return "confirmed"
        if verdict == "fenced":
            self.state = "pending"
            return "cleared"
        return "unknown"
