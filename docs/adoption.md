# When is the shared harness worth using?

Use the shared interruption cases where duplicated effects or false confirmations are expensive to miss. A small workflow with good independent tests may be cheaper to maintain on its own. The provisional target of **25% lower recurring implementation and review time** was missed in both comparisons.

## Fictional label purchase

One coding agent implemented the same simulated purchase in a [standalone test](../tests/pilot/domain.py) and an [adapter](../tests/pilot/kit.py). Both passed 14 histories and five invalid quantities. Adding a cut after purchase but before durable acknowledgement brought both to 17 histories. In a follow-up an agent compared the same control with a [revised helper](../tests/pilot/helper_start.py). Both versions passed 25 histories and nine invalid inputs after two changes.

| Task | Standalone | Shared | Shared elapsed time |
| --- | ---: | ---: | ---: |
| First implementation | 35.53 s | 26.76 s | 24.7% less |
| Additional interruption | 14.98 s | 25.02 s | 67.0% more |
| Follow-up setup and smoke test | 0.24 s | 10.17 s | 9.93 s extra |
| Ignore inconclusive evidence | 13.88 s | 29.24 s | 110.7% more |
| Require matching intent, attempt and quantity | 24.86 s | 26.35 s | 6.0% more |
| Both follow-up changes, excluding setup | 38.75 s | 55.59 s | 43.5% more |

Each task has one elapsed agent observation per approach on Windows with CPython 3.14. The first implementation began with the standalone version. The helper went first for the additional interruption and the inconclusive evidence task. The standalone implementation went first for the matching proof task. Times include work through review and checks, command startup, tool latency and debugging. The helper already handled scoped proofs, yet checking it took 26.35 seconds.

These observations cannot estimate variation, human effort or payback. Task complexity, order, familiarity and machine load differed. Common study preparation, learning and reporting costs were unmeasured. The successful setup time omits a failed installation attempt and investigation. There was no positive recurring saving in either comparison.

## Recheck the evidence

```console
python -m tests.pilot.timings
python -m pytest -q tests/test_label.py
```

The first command recomputes the comparisons from [elapsed seconds](../tests/pilot/timings.py) before rounding. Reduction equals the standalone time minus the shared time, divided by the standalone time. The tests replay the retained implementations, compare the built-in policy and inject faults. They do not remeasure engineering effort.

In an additional untimed case a simulated purchase of three labels is followed by a contradictory refusal for that attempt. Retrying buys six labels in total in the [retained control](../tests/pilot/maintained_control.py). The [revised adapter](../tests/pilot/maintained_helper.py) and built-in policy reject the impossible input. The measured workload assumed consistent evidence. An actual service still needs independent proof.

To repeat the comparison, start from separate copies of the standalone and revised starting points, installing a local wheel only for the helper. Check [the common cases](../tests/pilot/acceptance.py) before and after each change. Apply [the maintenance checks](../tests/pilot/maintenance.py) in order. Alternate which approach goes first, time through review and include unsuccessful setup attempts separately. For a broader adoption decision, repeat comparable changes with multiple developers and a third workflow. Require equal fault detection and report one-time setup separately.
