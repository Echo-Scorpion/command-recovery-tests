"""Parse the public packet once, before permitting any simulated effects."""

from dataclasses import dataclass

from .model import Action, PacketError
from .oracle import Truth
from .policies import BUILTINS, Adapter


@dataclass(frozen=True, slots=True)
class Packet:
    adapter: str
    intent: str
    actions: tuple[Action, ...]

    def wire(self) -> dict[str, object]:
        return {
            "adapter": self.adapter,
            "intent": self.intent,
            "actions": [action.wire() for action in self.actions],
        }


def _positive(value: object) -> int:
    if type(value) is not int or value < 1:
        raise PacketError("quantity and attempt numbers must be positive integers")
    return value


def _id(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise PacketError("intent must be a nonempty string")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise PacketError("intent must be valid Unicode") from exc
    return value


def _parse_action(raw: object, policy: type[Adapter]) -> Action:
    if not isinstance(raw, list):
        raise PacketError("expected an action array")
    match raw:
        case ["attempt", qty, point]:
            if not isinstance(point, str) or point not in policy.points:
                raise PacketError(f"expected a point in {policy.points}")
            return Action("attempt", _positive(qty), point)
        case ["retry_if", attempt, qty, str(point)] if policy.remote and point in policy.points:
            return Action("retry_if", _positive(qty), point, attempt=_positive(attempt))
        case ["restart"]:
            return Action("restart")
        case ["restart", ("during_restore" | "corrupt") as cut]:
            return Action("restart", point=cut)
        case ["resolve", str(proof)] if proof in policy.proofs:
            return Action("resolve", proof=proof)
        case ["resolve", str(proof), target, attempt, qty] if proof in policy.proofs:
            return Action(
                "resolve",
                _positive(qty),
                proof=proof,
                target=_id(target),
                attempt=_positive(attempt),
            )
        case [str(name), str(point)] if point in policy.followups.get(name, ()):
            return Action(name, point=point)
        case [("check" | "fence") as verb, target, attempt, qty] if policy.remote:
            return Action(verb, _positive(qty), target=_id(target), attempt=_positive(attempt))
        case [("deliver" | "expire") as verb, attempt] if policy.remote:
            return Action(verb, attempt=_positive(attempt))
        case [("offline" | "online" | "test_passed") as verb] if policy.remote:
            return Action(verb)
        case ["snapshot"] if policy.stock_service:
            return Action("snapshot")
        case ["other", target, qty] if policy.stock_service:
            return Action("other", _positive(qty), target=_id(target))
        case _:
            raise PacketError("unknown action, unsupported proof or wrong arguments")


def parse(packet: object, adapter_factory: type[Adapter] | None = None) -> Packet:
    if not isinstance(packet, dict) or packet.keys() != {"adapter", "intent", "actions"}:
        raise PacketError("expected exactly adapter, intent and actions")
    name, intent, raw = packet["adapter"], packet["intent"], packet["actions"]
    if not isinstance(name, str) or not name.strip():
        raise PacketError("adapter must be a nonempty string")
    factory = adapter_factory or BUILTINS.get(name)
    if factory is None:
        raise PacketError(f"unknown adapter {name!r}")
    intent = _id(intent)
    if not isinstance(raw, list) or not raw:
        raise PacketError("expected at least one action")
    result = []
    external: dict[str, int] = {}
    for index, item in enumerate(raw):
        try:
            event = _parse_action(item, factory)
            if event.name == "other":
                if event.target == intent:
                    raise PacketError("unrelated work needs a different intent")
                if external.setdefault(event.target, event.quantity) != event.quantity:
                    raise PacketError("external intent reused with a different payload")
            result.append(event)
        except PacketError as exc:
            raise PacketError(f"actions[{index}]: {exc}") from exc
    if result[0].name != "attempt":
        raise PacketError("actions[0] must be an attempt")
    scenario = Packet(name, intent, tuple(result))
    validate_proofs(scenario)
    return scenario


def validate_proofs(packet: Packet) -> None:
    """Reject contradictions in fictional operator fixtures before execution.

    Only the test definition is inspected. No actual device or counter is queried.
    """
    if packet.adapter not in {"print", "label"} or not any(
        action.name == "resolve" for action in packet.actions
    ):
        return
    expected = Truth()
    readable = True
    for index, action in enumerate(packet.actions):
        if action.name == "restart":
            readable = action.point == "none"
        elif readable:
            try:
                expected, _ = expected.advance(packet.adapter, action, packet.intent)
            except PacketError as exc:
                raise PacketError(f"actions[{index}]: {exc}") from exc
