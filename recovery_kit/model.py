"""Value objects crossing the policy, simulation and observation boundaries."""

from dataclasses import dataclass


class PacketError(ValueError):
    """The packet is outside the supported input profile."""


@dataclass(frozen=True, slots=True)
class Action:
    name: str
    quantity: int = 0
    point: str = "none"
    proof: str = ""
    target: str = ""
    attempt: int = 0

    @property
    def operation(self) -> str:
        """A version-checked retry is another execution of the original operation."""
        return "attempt" if self.name == "retry_if" else self.name

    def wire(self) -> list[str | int]:
        if self.name == "attempt":
            return [self.name, self.quantity, self.point]
        if self.name == "retry_if":
            return [self.name, self.attempt, self.quantity, self.point]
        if self.name == "resolve":
            if self.target:
                return [self.name, self.proof, self.target, self.attempt, self.quantity]
            return [self.name, self.proof]
        if self.name == "restart" and self.point != "none":
            return [self.name, self.point]
        if self.name in {"check", "fence"}:
            return [self.name, self.target, self.attempt, self.quantity]
        if self.name in {"deliver", "expire"}:
            return [self.name, self.attempt]
        if self.name == "other":
            return [self.name, self.target, self.quantity]
        if self.name in {"restart", "offline", "online", "snapshot", "test_passed"}:
            return [self.name]
        return [self.name, self.point]


@dataclass(frozen=True, slots=True)
class Record:
    """All durable evidence for a single intent. Never includes the injected fault."""

    intent: str
    quantity: int
    state: str
    attempt: int = 1
    dispatch_attempt: int = 0


@dataclass(frozen=True, slots=True)
class Evidence:
    """A reply issued by the simulated owner of a single write."""

    intent: str
    attempt: int
    quantity: int
    verdict: str

    def matches(self, record: Record) -> bool:
        return (self.intent, self.attempt, self.quantity) == (
            record.intent,
            record.attempt,
            record.quantity,
        )


@dataclass(frozen=True, slots=True)
class Snapshot:
    balance: int
    revision: int


@dataclass(frozen=True, slots=True)
class Inventory:
    source: int
    in_transit: int = 0
    destination: int = 0


@dataclass(frozen=True, slots=True)
class Checkpoint:
    """Apply a write and/or effect, then offer a point where execution can stop."""

    point: str
    record: Record | None = None
    effect: str | None = None
    interrupted: str = "interrupted"


@dataclass(frozen=True, slots=True)
class Decision:
    outcome: str
    steps: tuple[Checkpoint, ...] = ()


@dataclass(frozen=True, slots=True)
class Effect:
    intent: str
    kind: str
    quantity: int
    attempt: int


@dataclass(frozen=True, slots=True)
class Step:
    action: Action
    outcome: str
    record: Record
    effects: tuple[Effect, ...]
    generation: int
    next_action: str
    reading: Snapshot | None = None
    evidence: Evidence | None = None
    readable: bool = True
    stock: int = 0
    inventory: Inventory | None = None
    writes: tuple[Effect, ...] = ()
    checkpoints: tuple[Checkpoint, ...] = ()
