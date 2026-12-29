"""In-memory authority for simulated receipts and queued print jobs.

A status read may find nothing while a message is still in flight. A fence is
stronger. It records an irrevocable refusal of that specific attempt before
issuing a negative reply. No method consults the test observer.
"""

from .model import Action, Effect, Evidence, PacketError, Snapshot


class WriteOwner:
    def __init__(self) -> None:
        self._applied: dict[str, Effect] = {}
        self._fenced: dict[tuple[str, int], int] = {}
        self._forgotten: set[tuple[str, int]] = set()
        self._queue: dict[int, Effect] = {}
        self.online = True

    def snapshot(self) -> Snapshot:
        return Snapshot(sum(item.quantity for item in self._applied.values()), len(self._applied))

    def post(self, effect: Effect) -> bool:
        if (effect.intent, effect.attempt) in self._fenced:
            return False
        prior = self._applied.get(effect.intent)
        if prior is not None:
            if effect.quantity != prior.quantity:
                raise PacketError("external intent reused with a different payload")
            return False
        self._applied[effect.intent] = effect
        return True

    def enqueue(self, effect: Effect) -> None:
        self._queue[effect.attempt] = effect

    def deliver(self, attempt: int) -> Effect | None:
        # A transport can redeliver the exact same envelope after reconnect.
        item = self._queue.get(attempt)
        return item if item and self.post(item) else None

    def expire(self, intent: str, attempt: int) -> None:
        self._forgotten.add((intent, attempt))

    def lookup(self, query: Action) -> Evidence:
        key = query.target, query.attempt
        event = self._applied.get(query.target)
        if key in self._forgotten:
            verdict = "unknown"
        elif key in self._fenced:
            # Refusal of attempt 1 remains true after attempt 2 commits.
            verdict = "fenced" if self._fenced[key] == query.quantity else "unknown"
        elif event and (event.attempt != query.attempt or event.quantity != query.quantity):
            verdict = "unknown"
        elif event is not None:
            return Evidence(event.intent, event.attempt, event.quantity, "applied")
        elif query.name == "fence":
            self._fenced[key] = query.quantity
            verdict = "fenced"
        else:
            verdict = "unknown"
        return Evidence(query.target, query.attempt, query.quantity, verdict)
