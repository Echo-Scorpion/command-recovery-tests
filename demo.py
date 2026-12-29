"""A small offline walkthrough. Run from a source tree or extracted source archive."""

import json
from collections import Counter
from pathlib import Path

from recovery_kit import exercise, explain
from recovery_kit.diagnostics import actions_to_recovery
from tests.faults import SEEDS, witness

ROOT = Path(__file__).resolve().parent


def main() -> None:
    reports = {}
    totals = Counter()
    decisions = Counter()
    recovered = []
    for path in sorted((ROOT / "examples").glob("*/input.json")):
        report = exercise(json.loads(path.read_text(encoding="utf-8")))
        report.assert_recovery_decisions()
        reports[path.parent.name] = report
        decisions[report.steps[-1].next_action] += 1
        metrics = explain(report)["metrics"]
        keys = ("writes", "duplicates", "unsafe_retries", "lost_work", "restarts", "blocked")
        totals.update({k: metrics[k] for k in keys})
        duration = metrics["actions_to_recovery"]
        if duration is None:
            totals["open"] += 1
        elif duration == 0:
            totals["uninterrupted"] += 1
        else:
            recovered.append(duration)
        totals["effects"] += len(report.effects)
        totals["actions"] += len(report.steps)

    print("Which interruption can we safely retry?")
    print(f"{'Case':<31} {'Effects':>7} {'Next action':<15} {'Actions to proof':>16}")
    for name in (
        "01-lost-reply",
        "04-pending-receipt",
        "05-sent-no-ack",
        "06-intent-before-send",
        "15-original-movement",
        "16-other-movement",
        "17-late-delivery",
        "29-label-dispatch",
        "34-transfer-in-transit",
        "35-transfer-receive",
        "45-print-delayed",
        "46-print-refused",
        "49-inconclusive-print",
        "50-inconclusive-label",
    ):
        report = reports[name]
        elapsed = actions_to_recovery(report)
        value = str(elapsed) if elapsed is not None else "open"
        print(f"{name:<31} {len(report.effects):>7} {report.steps[-1].next_action:<15} {value:>16}")

    print()
    print("Cases 05 and 06 leave identical journals. The caller cannot see the effect count.")
    print("Cases 15 and 16 show the same balance. Only 15 has a matching movement.")
    print("Cases 49 and 50 keep a write blocked when the operator reports an unknown result.")
    print("Each transfer leg and each label stage counts separately.")
    print("Actions to proof counts from the first interruption to its visible answer.")
    print()
    print(
        f"{len(reports)} cases, {totals['actions']} actions, {totals['writes']} writes, {totals['effects']} effects"
    )
    print(f"{totals['restarts']} restarts, {totals['blocked']} blocked operations")
    if recovered:
        print(
            f"{len(recovered)} first interruptions answered in "
            f"{min(recovered)} to {max(recovered)} more actions, {totals['open']} still open, "
            f"{totals['uninterrupted']} uninterrupted cases"
        )
    print(
        f"{totals['duplicates']} duplicates, {totals['unsafe_retries']} unsafe retries, "
        f"{totals['lost_work']} falsely completed stages"
    )
    print(
        ", ".join(
            f"{decisions[name]} {name}"
            for name in ("done", "retry_same", "receive", "reconcile", "restore")
        )
    )
    print()
    bug = witness(SEEDS[0])
    print(f"Faulty receipt adapter caught by {bug['violation']} at action {bug['at']}")
    print(json.dumps(bug["packet"], sort_keys=True))
    print("The faulty replay added five more units. The control kept the total at five.")


if __name__ == "__main__":
    main()
