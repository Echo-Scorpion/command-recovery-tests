# Interrupted-command test kit

[![Verify interrupted commands on main](https://github.com/Echo-Scorpion/command-recovery-tests/actions/workflows/verify.yml/badge.svg?branch=main)](https://github.com/Echo-Scorpion/command-recovery-tests/actions/workflows/verify.yml) · [Apache-2.0](LICENSE)

**Can I try again after a lost reply?** Interrupt a fictional command, restart the caller and check which evidence makes it safe to retry. Use the Python library or JSON CLI to test receipts, prints, shipping labels, inventory transfers, offline clients and delayed confirmations.

The library runs entirely in memory on Python 3.13 or 3.14 with no runtime dependencies. No printers, accounts, external services or database connections are used.

## First run

From a checkout or extracted source distribution, run these two commands. No installation is needed. On Windows, `py -3.13` or `py -3.14` can replace `python`.

```console
python app.py examples/01-lost-reply
python app.py examples/02-crash-before-commit
```

**[Lost reply](examples/01-lost-reply/input.json).** Five units and the completion record committed together. Restart restores the record. The second request returns the saved result.

```json
{"effects": 1, "next_action": "done", "outcomes": ["reply_lost", "restored", "replayed"], "state": "committed", "units": 5}
```

**[Crash before commit](examples/02-crash-before-commit/input.json).** Only the original intent and quantity survived. The explicit retry records the five units for the first time.

```json
{"effects": 1, "next_action": "done", "outcomes": ["interrupted", "restored", "recorded"], "state": "committed", "units": 5}
```

Both end at five units. The difference is **which attempt applied them**. Inspect each step and compare the two print histories.

```console
python app.py --explain examples/01-lost-reply
python app.py --explain examples/02-crash-before-commit
python app.py --explain examples/05-sent-no-ack
python app.py --explain examples/06-intent-before-send
python demo.py
```

### Why both prints stop

| Interruption | What the test observer saw | What the caller can prove | Next action |
| --- | --- | --- | --- |
| [05 · After send](examples/05-sent-no-ack/input.json) | [One job, five units](expected/05-sent-no-ack.json) | Intent saved, no acknowledgement | `reconcile` |
| [06 · Before send](examples/06-intent-before-send/input.json) | [No job, zero units](expected/06-intent-before-send.json) | Intent saved, no acknowledgement | `reconcile` |

The caller sees the same journal in both histories. Automatically retrying could print twice in case 05. Assuming success would lose the job in case 06. Restart never dispatches work.

### Decide from durable evidence

| Interruption | Evidence recovery can use | Safe next action |
| --- | --- | --- |
| Local receipt before commit | Only the original intent and quantity were saved | Try the same payload |
| Local receipt after commit | Stock and result committed together | Return the saved result |
| Print or label with no durable acknowledgement | Work might already have happened | Reconcile before sending again |
| Remote write with a matching movement | The owner identifies this intent, payload and attempt | Confirm without posting again |
| Remote write with a matching, irrevocable refusal | The old attempt can no longer take effect | Retry with the same intent and payload |
| Balance matches, revision advanced or another test passed | The writer is unidentified | Keep the write unresolved |

**Limit.** The simulator assumes the documented atomic writes and evidence contracts. Before using any rule against a real system, its owner must establish those guarantees. A healthy test report cannot prove what a device did.

## Install locally

Use a [fresh virtual environment](CONTRIBUTING.md#run-locally) in the source root. Install from this directory and run the console command. Source installation needs the build backend. An existing wheel can be installed offline with `python -m pip install --no-index --no-deps dist/command_recovery_kit-0.1.0-py3-none-any.whl`.

```console
python -m pip install .
recovery-kit examples/01-lost-reply
python -m recovery_kit --explore 3
```

If your shell cannot find `recovery-kit`, run `python -m recovery_kit examples/01-lost-reply` with the interpreter used for installation. The wheel contains the library and CLI. The source distribution also contains the demo, fixtures, verification scripts and tests.

## Python API

```python
from recovery_kit import exercise, explain

report = exercise({
    "adapter": "print",
    "intent": "poster-7",
    "actions": [["attempt", 5, "after_send"], ["restart"], ["attempt", 5, "none"]],
})
report.assert_recovery_decisions()
report.assert_no_duplicate_effects()
assert report.result()["next_action"] == "reconcile"
assert len(report.effects) == 1
assert explain(report)["metrics"]["actions_to_recovery"] is None
```

`exercise` returns an immutable trace for inspection. Use the assertions explicitly when testing a policy. The CLI runs the decision audit before returning JSON. Pass a trusted Python adapter with `adapter_factory=` to test your own recovery rules. [Walk through an extension and a minimal failure](docs/guide.md).

## Verify this tree

```console
python verify.py
python verify.py --run python app.py
python -m pip install ".[dev,test]"
python -m pytest -q
python -m tests.faults
python -m recovery_kit --explore 6
python -m build --no-isolation
python scripts/check_dist.py
```

The first command checks readability only. The second runs each CLI case on a fresh copy of its input. The exhaustive search covers 397,870 eligible original-profile histories through six actions. Extensions have separate named cases and generated tests. The distribution check creates two temporary environments, installs each archive, replays the console cases and checks the installed wheel's full search.

**Local results.** All 50 CLI cases matched. The audit caught eight seeded defects and two additional false-evidence cases. The installed wheel checked 397,870 bounded histories without a mismatch. The [verification notes](docs/verification.md) give counts and limits.

**Maintenance cost.** Both [label trials](docs/adoption.md) missed the target of 25% less recurring effort. Each comparison used a single coding agent observation per approach. Human savings and payback remain unknown.

## Reference material

- [Packet contract and recovery rules](SPEC.md)
- [Derivations and links for every case](docs/examples.md)
- [Implementation guide and failure reproduction](docs/guide.md)
- [Contributing](CONTRIBUTING.md), [security reporting](SECURITY.md) and [building a distribution](docs/releasing.md)

Copyright 2026 Echo-Scorpion. Licensed under [Apache-2.0](LICENSE). See [NOTICE](NOTICE).

<details>
<summary>Original 12 reference cases</summary>

| Example | Input files | Expected JSON |
| --- | --- | --- |
| [01-lost-reply](examples/01-lost-reply/) | [input.json](examples/01-lost-reply/input.json) | [Answer](expected/01-lost-reply.json) |
| [02-crash-before-commit](examples/02-crash-before-commit/) | [input.json](examples/02-crash-before-commit/input.json) | [Answer](expected/02-crash-before-commit.json) |
| [03-intent-conflict](examples/03-intent-conflict/) | [input.json](examples/03-intent-conflict/input.json) | [Answer](expected/03-intent-conflict.json) |
| [04-pending-receipt](examples/04-pending-receipt/) | [input.json](examples/04-pending-receipt/input.json) | [Answer](expected/04-pending-receipt.json) |
| [05-sent-no-ack](examples/05-sent-no-ack/) | [input.json](examples/05-sent-no-ack/input.json) | [Answer](expected/05-sent-no-ack.json) |
| [06-intent-before-send](examples/06-intent-before-send/) | [input.json](examples/06-intent-before-send/input.json) | [Answer](expected/06-intent-before-send.json) |
| [07-proof-of-print](examples/07-proof-of-print/) | [input.json](examples/07-proof-of-print/input.json) | [Answer](expected/07-proof-of-print.json) |
| [08-proof-of-no-print](examples/08-proof-of-no-print/) | [input.json](examples/08-proof-of-no-print/input.json) | [Answer](expected/08-proof-of-no-print.json) |
| [09-confirmed-before-reply](examples/09-confirmed-before-reply/) | [input.json](examples/09-confirmed-before-reply/input.json) | [Answer](expected/09-confirmed-before-reply.json) |
| [10-restart-twice](examples/10-restart-twice/) | [input.json](examples/10-restart-twice/input.json) | [Answer](expected/10-restart-twice.json) |
| [11-repeated-success](examples/11-repeated-success/) | [input.json](examples/11-repeated-success/input.json) | [Answer](expected/11-repeated-success.json) |
| [12-retry-authorized](examples/12-retry-authorized/) | [input.json](examples/12-retry-authorized/input.json) | [Answer](expected/12-retry-authorized.json) |

</details>
