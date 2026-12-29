"""Bounded exploration and causal reduction."""

from collections import Counter
from collections.abc import Iterator, Mapping
from itertools import combinations

from .audit import Violation
from .model import Action, PacketError
from .oracle import PRINT_POINTS, RECEIPT_POINTS, Truth
from .packets import Packet, parse, validate_proofs
from .policies import BUILTINS, Adapter
from .runner import IndependentEffects, run


class ReductionLimit(RuntimeError):
    """The caller's budget ran out before minimality could be established."""


def histories(adapter: str, length: int) -> Iterator[Packet]:
    """Every eligible word of exactly this length. Never merge equal end states."""
    if adapter not in {"print", "receipt"} or type(length) is not int or not 1 <= length <= 6:
        raise ValueError("expected receipt or print and length 1 through 6")
    points = PRINT_POINTS if adapter == "print" else RECEIPT_POINTS
    first = tuple(Action("attempt", 5, point) for point in points)
    attempts = first + tuple(Action("attempt", 6, point) for point in points)
    rest = (*attempts, Action("restart"))

    def walk(prefix: tuple[Action, ...], truth: Truth) -> Iterator[Packet]:
        choices = rest if prefix else first
        if truth.state == "uncertain":
            proof = "sent" if truth.effects else "not_sent"
            choices = (*choices, Action("resolve", proof=proof))
        for action in choices:
            extended = (*prefix, action)
            if len(extended) == length:
                yield Packet(adapter, "trial-1", extended)
            else:
                yield from walk(extended, truth.advance(adapter, action)[0])

    yield from walk((), Truth())


def explore(
    depth: int = 6, *, factories: Mapping[str, type[Adapter]] | None = None
) -> dict[str, object]:
    """Search in increasing length with a fresh runner per history.

    The first mismatch is shortest within the declared alphabet and depth.
    Keep only one path in memory, even when every prefix is different.
    """
    if type(depth) is not int or not 1 <= depth <= 6:
        raise ValueError("depth must be between 1 and 6")
    if factories and set(factories) - {"print", "receipt"}:
        raise ValueError("the bounded profile covers only receipt and print")
    counts = {name: [0] * depth for name in ("receipt", "print")}
    decisions: Counter[str] = Counter()
    checked = 0
    for size in range(1, depth + 1):
        for name, bucket in counts.items():
            factory = (factories or {}).get(name, BUILTINS[name])
            for packet in histories(name, size):
                report = None
                checked += 1
                bucket[size - 1] += 1
                try:
                    report = run(packet, factory, IndependentEffects())
                    decisions[report.steps[-1].next_action] += 1
                    report.assert_recovery_decisions()
                except Violation as exc:
                    return {
                        "checked": checked,
                        "by_length": counts,
                        "decisions": dict(decisions),
                        "failure": {
                            "code": exc.code,
                            "at": exc.at,
                            "detail": exc.detail,
                            "packet": packet.wire(),
                            "observed": report.result() if report else None,
                        },
                    }
    return {"checked": checked, "by_length": counts, "decisions": dict(decisions), "failure": None}


def reduce_failure(
    packet: object, adapter_factory: type[Adapter] | None = None, *, budget: int = 50_000
) -> dict[str, object]:
    """Find a shortest failing subsequence preserving the same violation code.

    Unlike the bounded search, this never invents new actions or rewrites evidence.
    """
    if type(budget) is not int or budget < 0:
        raise ValueError("budget must be a nonnegative integer")
    scenario = parse(packet, adapter_factory)
    factory = adapter_factory or BUILTINS[scenario.adapter]

    def failure(candidate: Packet) -> str | None:
        try:
            validate_proofs(candidate)
            run(candidate, factory, IndependentEffects()).assert_recovery_decisions()
        except Violation as exc:
            return exc.code
        except PacketError:
            # A removed event might invalidate a later proof.
            return None
        return None

    code = failure(scenario)
    if code is None:
        raise ValueError("the supplied history does not fail")
    actions = scenario.actions
    # Generate only legal starts. Otherwise skipping combinations beginning with
    # a restart can consume unbounded time without using the replay budget.
    starts = [i for i, action in enumerate(actions) if action.name == "attempt"]
    for size in range(1, len(actions)):
        for start in starts:
            if start + size > len(actions):
                break
            for tail in combinations(actions[start + 1 :] if size > 1 else (), size - 1):
                if budget <= 0:
                    raise ReductionLimit("search budget exhausted, minimality unproven")
                budget -= 1
                candidate = Packet(scenario.adapter, scenario.intent, (actions[start], *tail))
                if failure(candidate) == code:
                    return candidate.wire()
    return scenario.wire()
