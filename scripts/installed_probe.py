"""Run with a fresh, isolated interpreter against an installed kit."""

import json
import runpy
import sys
from importlib.metadata import distribution
from pathlib import Path

import recovery_kit as kit

ROOT = Path(__file__).resolve().parents[1]


def main():
    if not __debug__ or not sys.flags.isolated or sys.prefix == sys.base_prefix:
        raise RuntimeError("run this probe via check_dist.py in an isolated environment")
    assert Path(kit.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
    installed = distribution("command-recovery-kit")
    assert all("extra ==" in item for item in installed.requires or [])
    assert installed.metadata["License-Expression"] == "Apache-2.0"
    for name in ("LICENSE", "NOTICE"):
        assert installed.read_text(f"licenses/{name}") == (ROOT / name).read_text(encoding="utf-8")
    original = {"adapter": "receipt", "intent": "box", "actions": [["attempt", 3, "none"]]}
    assert kit.exercise(original).result()["units"] == 3

    def named_case(name):
        source = ROOT / "examples" / name / "input.json"
        return kit.exercise(json.loads(source.read_text(encoding="utf-8")))

    lost = named_case("01-lost-reply")
    pending = named_case("02-crash-before-commit")
    for trace, outcomes in (
        (lost, ["reply_lost", "restored", "replayed"]),
        (pending, ["interrupted", "restored", "recorded"]),
    ):
        trace.assert_recovery_decisions()
        trace.assert_no_duplicate_effects()
        assert trace.result()["outcomes"] == outcomes and trace.result()["units"] == 5
    sent = named_case("05-sent-no-ack")
    before = named_case("06-intent-before-send")
    sent.assert_same_recovery(before)
    assert len(sent.effects) == 1 and not before.effects
    assert named_case("15-original-movement").result()["next_action"] == "done"
    assert named_case("16-other-movement").result()["next_action"] == "reconcile"
    faults = runpy.run_path(str(ROOT / "tests" / "faults.py"))
    defects = (*faults["SEEDS"], faults["OLD_FENCE"], faults["FALSE_CONFIRMATION"])
    witnesses = [faults["witness"](defect) for defect in defects]
    assert len(witnesses) == 10
    pilot = ROOT / "tests" / "pilot"
    acceptance = runpy.run_path(str(pilot / "acceptance.py"))["test"]
    for filename in ("domain.py", "kit.py", "helper_start.py"):
        acceptance(runpy.run_path(str(pilot / filename))["run"], extended=True)
    maintenance = runpy.run_path(str(pilot / "maintenance.py"))["check"]

    def installed_label(data):
        result = kit.exercise(data)
        result.assert_recovery_decisions()
        return result.result()

    maintained = [
        runpy.run_path(str(pilot / name))["run"]
        for name in ("maintained_control.py", "maintained_helper.py")
    ]
    for run in (*maintained, installed_label):
        acceptance(run, extended=True)
        maintenance(run, 2)
    assert named_case("49-inconclusive-print").result()["next_action"] == "reconcile"
    assert named_case("50-inconclusive-label").result()["next_action"] == "done"
    for guide in ("README.md", "docs/guide.md"):
        # Snippets importing repository-only tests are covered by the source test suite.
        parts = (ROOT / guide).read_text(encoding="utf-8").split("```python\n")[1:]
        for part in parts:
            code = part.split("\n```", 1)[0]
            if "from tests." not in code:
                exec(compile(code, guide, "exec"), {})
    print("Installed API, ten defective adapters, paired histories and both label trials passed")


if __name__ == "__main__":
    main()
