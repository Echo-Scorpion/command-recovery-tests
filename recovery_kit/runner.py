"""Drive a policy through the requested cuts. All state belongs to one run."""

from dataclasses import dataclass, replace

from .audit import Violation, check_duplicates, check_report, check_state
from .authority import WriteOwner
from .model import Action, Decision, Effect, Evidence, Inventory, Record, Snapshot, Step
from .packets import Packet, parse
from .policies import BUILTINS, Adapter


class MemoryOutput:
    """A simulated output device for print jobs, labels and custom effects."""

    def __init__(self) -> None:
        self.applied: list[Effect] = []

    def submit(self, request: Effect) -> None:
        self.applied.append(request)


class IndependentEffects:
    """Append-only observer, held by the driver and never given to the policy."""

    def __init__(self) -> None:
        self._events: list[Effect] = []

    def observe(self, event: Effect) -> None:
        self._events.append(event)

    @property
    def events(self) -> tuple[Effect, ...]:
        return tuple(self._events)


@dataclass(frozen=True, slots=True)
class Report:
    packet: Packet
    steps: tuple[Step, ...]
    effects: tuple[Effect, ...]

    def assert_no_duplicate_effects(self) -> None:
        check_duplicates(self)

    def assert_recovery_decisions(self) -> None:
        check_report(self)

    def assert_same_recovery(self, other: "Report") -> None:
        """Compare caller-visible results of runs that differ only in their cuts."""

        def inputs(report: "Report") -> tuple[str, str, tuple[Action, ...]]:
            return (
                report.packet.adapter,
                report.packet.intent,
                tuple(replace(a, point="none") for a in report.packet.actions),
            )

        if inputs(self) != inputs(other):
            raise ValueError("comparable histories need the same adapter, intent and operations")

        def visible(step: Step) -> tuple[object, ...]:
            return (
                step.outcome,
                step.record if step.readable else None,
                step.evidence,
                step.reading,
                step.next_action,
            )

        for index, (left, right) in enumerate(zip(self.steps, other.steps, strict=True), 1):
            if visible(left) != visible(right):
                raise Violation(
                    "different_recovery", index, "caller-visible evidence or decisions diverged"
                )

    def result(self) -> dict[str, object]:
        last = self.steps[-1]
        return {
            "outcomes": [step.outcome for step in self.steps],
            "state": last.record.state if last.readable else "unavailable",
            "effects": len(self.effects),
            "units": sum(effect.quantity for effect in self.effects),
            "next_action": last.next_action,
        }


@dataclass(slots=True)
class MemoryJournal:
    saved: Record | None = None
    stock: int = 0
    inventory: Inventory | None = None

    def write(self, record: Record, kind: str | None) -> Effect | None:
        quantity = record.quantity
        stock = self.stock + (quantity if kind == "receipt" else 0)
        inventory = self.inventory
        if inventory and kind == "ship":
            inventory = Inventory(
                inventory.source - quantity, inventory.in_transit + quantity, inventory.destination
            )
        elif inventory and kind == "receive":
            inventory = Inventory(
                inventory.source, inventory.in_transit - quantity, inventory.destination + quantity
            )
        # One indivisible model transition. No injected cut inside this assignment.
        self.saved, self.stock, self.inventory = record, stock, inventory
        if kind == "receipt" or (inventory is not None and kind in {"ship", "receive"}):
            return Effect(record.intent, kind, record.quantity, record.attempt)
        return None

    def reopen(self, *, truncate: bool) -> bool:
        """Model a short read. The underlying good record survives this fault."""
        saved = self.saved
        if saved is None:
            return False
        row = [saved.intent, saved.quantity, saved.state, saved.attempt, saved.dispatch_attempt]
        if truncate:
            row.pop()
        match row:
            case [str(intent), int(quantity), str(state), int(attempt), int(dispatch)]:
                self.saved = Record(intent, quantity, state, attempt, dispatch)
                return True
            case _:
                return False


class _Run:
    def __init__(
        self,
        packet: Packet,
        factory: type[Adapter],
        observer: IndependentEffects,
        output: MemoryOutput | None,
    ):
        intent = packet.intent
        self.journal = MemoryJournal()
        if packet.adapter == "transfer":
            self.journal.inventory = Inventory(packet.actions[0].quantity)
        self.output = output if output is not None else MemoryOutput()
        self.observer = observer
        self.intent = intent
        self.factory = factory
        self.policy = factory(intent)
        self.generation = 0
        self.readable = True
        self.ledger = WriteOwner() if factory.remote else None
        self.adapter = packet.adapter
        self.reading: Snapshot | None = None
        self.evidence: Evidence | None = None

    def remote_event(
        self, action: Action, saved: Record, ledger: WriteOwner, effects: list[Effect]
    ) -> Decision:
        if action.name in {"offline", "online"}:
            ledger.online = action.name == "online"
            return Decision(action.name)
        if action.name == "other":
            ledger.post(Effect(action.target, "remote_receipt", action.quantity, 1))
            return Decision("external")
        if action.name == "expire":
            if action.attempt > saved.attempt:
                return Decision("ignored")
            ledger.expire(saved.intent, action.attempt)
            return Decision("expired")
        if action.name == "deliver":
            delivered = ledger.deliver(action.attempt)
            if delivered is None:
                return Decision("suppressed")
            self.observer.observe(delivered)
            effects.append(delivered)
            return Decision("delivered")
        if action.name == "test_passed":
            return Decision("ignored")
        if not ledger.online:
            return Decision("offline")
        if action.name == "snapshot":
            self.reading = ledger.snapshot()
            return Decision("observed")
        if action.name == "fence" and (
            saved.state != "uncertain"
            or action.target != saved.intent
            or action.quantity != saved.quantity
            or action.attempt != saved.attempt
        ):
            return Decision("ignored")
        self.evidence = ledger.lookup(action)
        return self.policy.review(saved, self.evidence)

    def decide(self, action: Action, effects: list[Effect]) -> Decision:
        saved = self.journal.saved
        if action.name == "restart":
            self.policy = self.factory(self.intent)
            self.generation += 1
            self.readable = False
            if action.point == "during_restore":
                return Decision("interrupted")
            if not self.journal.reopen(truncate=action.point == "corrupt"):
                return Decision("invalid_record")
            self.readable = True
            restored = self.journal.saved
            if restored is None:
                raise ValueError("missing record after restore")
            return self.policy.restore(restored)
        if not self.readable and action.name not in {
            "deliver",
            "expire",
            "other",
            "offline",
            "online",
        }:
            return Decision("blocked")
        if action.operation == "attempt":
            # Competing owners submit the version they actually read. Comparison
            # and registration are one serialized turn in the in-memory model.
            if (
                action.name == "retry_if"
                and saved
                and action.quantity == saved.quantity
                and action.attempt != saved.attempt
            ):
                return Decision("stale")
            if (
                self.ledger is not None
                and not self.ledger.online
                and saved
                and saved.state == "pending"
                and saved.quantity == action.quantity
            ):
                return Decision("offline")
            return self.policy.attempt(saved, action.quantity)
        if saved is None:
            raise ValueError("no intent registered")
        if self.ledger is not None:
            return self.remote_event(action, saved, self.ledger, effects)
        if action.name in self.policy.followups:
            return self.policy.followup(saved, action.name)
        if action.target:
            self.evidence = Evidence(action.target, action.attempt, action.quantity, action.proof)
            return self.policy.reconcile(saved, self.evidence)
        return self.policy.resolve(saved, action.proof)

    def apply(self, request: Effect, movement: Effect | None) -> tuple[Effect, ...]:
        if self.ledger is not None:
            return (request,) if self.ledger.post(request) else ()
        if request.kind in {"receipt", "ship", "receive"}:
            return (movement,) if movement else ()
        first = len(self.output.applied)
        self.output.submit(request)
        return tuple(self.output.applied[first:])

    def step(self, action: Action, index: int) -> Step:
        self.reading, self.evidence = None, None
        effects: list[Effect] = []
        writes: list[Effect] = []
        decision = self.decide(action, effects)
        outcome = decision.outcome
        if (
            action.point != "none"
            and action.name != "restart"
            and outcome not in {"blocked", "conflict", "ignored", "replayed", "offline", "stale"}
            and sum(c.point == action.point for c in decision.steps) != 1
        ):
            raise Violation(
                "missing_checkpoint", index, f"expected exactly one {action.point} boundary"
            )
        executed = tuple(decision.steps)
        for offset, checkpoint in enumerate(executed, 1):
            movement = None
            if checkpoint.record is not None:
                check_state(checkpoint.record, index, self.adapter)
                movement = self.journal.write(checkpoint.record, checkpoint.effect)
            if checkpoint.effect:
                saved = self.journal.saved
                if saved is None:
                    raise Violation("missing_intent", index, "effect without durable intent")
                attempt = (
                    saved.dispatch_attempt if checkpoint.effect == "dispatch" else saved.attempt
                )
                event = Effect(saved.intent, checkpoint.effect, saved.quantity, attempt)
                writes.append(event)
                for applied in self.apply(event, movement):
                    self.observer.observe(applied)
                    effects.append(applied)
            if action.point != "none" and checkpoint.point == action.point:
                # Keep only executed boundaries. A discarded tail is not evidence.
                executed = executed[:offset]
                if self.ledger is not None and checkpoint.point == "in_flight":
                    queued = self.journal.saved
                    if queued is None:
                        raise Violation("missing_intent", index, "message lacks an intent")
                    envelope = Effect(queued.intent, self.adapter, queued.quantity, queued.attempt)
                    writes.append(envelope)
                    self.ledger.enqueue(envelope)
                    executed = (*executed[:-1], replace(checkpoint, effect=envelope.kind))
                outcome = checkpoint.interrupted
                break
        record = self.journal.saved
        if record is None:
            raise Violation("missing_intent", index, "policy did not retain the original intent")
        return Step(
            action,
            outcome,
            record,
            tuple(effects),
            self.generation,
            self.policy.next_action(record) if self.readable else "restore",
            self.reading,
            self.evidence,
            self.readable,
            self.journal.stock,
            self.journal.inventory,
            tuple(writes),
            executed,
        )


def run(
    packet: Packet,
    factory: type[Adapter],
    observer: IndependentEffects,
    output: MemoryOutput | None = None,
) -> Report:
    if observer.events:
        raise ValueError("each run needs an empty observer")
    if output is not None:
        if factory.remote or packet.adapter in {"receipt", "transfer"}:
            raise ValueError("this workflow uses its own stock or service authority")
        if output.applied:
            raise ValueError("each run needs an empty output device")
    simulation = _Run(packet, factory, observer, output)
    steps = tuple(simulation.step(action, index) for index, action in enumerate(packet.actions, 1))
    return Report(packet, steps, observer.events)


def exercise(
    packet: object,
    *,
    adapter_factory: type[Adapter] | None = None,
    observer: IndependentEffects | None = None,
    output: MemoryOutput | None = None,
) -> Report:
    """Exercise a single JSON-compatible packet, without file or network I/O."""
    scenario = parse(packet, adapter_factory)
    return run(
        scenario,
        adapter_factory or BUILTINS[scenario.adapter],
        observer if observer is not None else IndependentEffects(),
        output,
    )
