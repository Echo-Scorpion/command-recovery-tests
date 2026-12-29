# Testing an interrupted command

## The release question

A receiving screen shows five more units. Does that mean a particular command succeeded? Run these from the source directory.

```console
python app.py --explain examples/15-original-movement
python app.py --explain examples/16-other-movement
```

Both snapshots show balance 5 and revision 1. Both histories contain a passing test report. Only the first returns an applied movement for the saved intent, attempt and quantity. In the second history the result for the other writer is real but irrelevant. The caller keeps waiting.

### Trace a lost receipt reply

[Case 01](../examples/01-lost-reply/input.json) uses a local atomic commit. The policy plans a journal entry and the driver stops at the named cut.

| Action | What survives | Caller sees | New applications |
| --- | --- | --- | ---: |
| Attempt 5, stop after commit | Completion and stock 5 committed together | `reply_lost` | 1 |
| Restart | Same committed record, fresh policy instance | `restored` | 0 |
| Attempt 5 again | Original completion | `replayed` | 0 |

The visible reply returns two actions after interruption. Compare [case 02](../examples/02-crash-before-commit/input.json). The first commit never happened, so the second attempt performs the original work. Both end with five units. The trace distinguishes which action applied them.

### Trace an ambiguous print

| Cut | Durable evidence at restart | Sends observed by the harness | Authorized action |
| --- | --- | ---: | --- |
| After preparation | Original intent, quantity 5, attempt 1, uncertain | 0 | Reconcile |
| After send | Same | 1 | Reconcile |
| After volatile acknowledgement | Same | 1 | Reconcile |
| After durable acknowledgement | Confirmed completion | 1 | Replay the saved response |

The first two rows must stay indistinguishable to the caller. This comparison uses the public API.

```python
from recovery_kit import exercise

def interrupt(point):
    return exercise({
        "adapter": "print", "intent": "poster-7",
        "actions": [["attempt", 5, point], ["restart"], ["attempt", 5, "none"]],
    })

before = interrupt("after_prepare")
after = interrupt("after_send")
before.assert_same_recovery(after)
assert not before.effects and len(after.effects) == 1
assert before.result()["next_action"] == after.result()["next_action"] == "reconcile"
```

`assert_same_recovery` compares the visible record, evidence, reading, outcome and next action for each step. Use it when a change in cut should be invisible. It rejects pairs with different operations or payloads. The independent effects and driver-only write log are deliberately excluded. Also run each trace's individual audit. Two equally wrong answers can match.

## Recovery paths

```text
registered
  ├── local commit ────────────────────────────────> committed ──> replay
  ├── no possible effect ──────────────────────────> pending ────> same payload only
  └── saved before send ───────────────────────────> uncertain
                                                        │
      no answer, a newer read, or expired evidence <─────┤ stay uncertain
      matching durable acknowledgement <───────────────┤ confirm and replay
      proof the old attempt cannot complete <──────────┘ clear to pending

restart from any state ──> read the journal ──> restore the same state, issue no write
                                  └── failed read ──> block until a good restart
```

An empty lookup while a job is in flight cannot exclude delivery. In [case 45](../examples/45-print-delayed/input.json) the owner returns `unknown` and the caller blocks another send. When the original envelope arrives, only a subsequent matching lookup confirms it. In [case 46](../examples/46-print-refused/input.json) an atomic refusal makes later delivery of that attempt impossible. Only then may another attempt start. These are fictional queue capabilities. A queue without such evidence may require manual reconciliation indefinitely.

A delayed positive claim about an earlier, cleared attempt can contradict the earlier refusal. [Cases 43 and 44](examples.md#connectivity-duplicate-messages-and-late-replies) retain the current uncertainty, explain the stale claim and require separate investigation. An operator claiming success for the wrong attempt cannot resolve the current one, even if by chance it really completed.

An operator can investigate the correct attempt and still be unable to decide. In [case 49](../examples/49-inconclusive-print/input.json), both the short and fully identified `unknown` responses leave the print blocked. In [case 50](../examples/50-inconclusive-label/input.json), the purchase and dispatch each wait for their own conclusive answer. A negative answer must rule out late delivery before it can authorize a retry.

### Labels and transfers

A confirmed label purchase permits an explicit dispatch. A second purchase request never dispatches the label. The dispatch has a separate attempt counter. Its acknowledgement or a matching proof of send must close that stage. See [case 29](../examples/29-label-dispatch/input.json). A deliberate new copy needs a separate business decision.

For a transfer, shipping places the lot in transit. Receiving moves it to the destination. The observer sees two stage applications for the same lot. The audit checks each location against the expected stage, since any arrangement with the same total would pass a conservation-only check. See [case 35](../examples/35-transfer-receive/input.json).

## How the harness separates evidence

1. [Packet parsing](../recovery_kit/packets.py) validates the input before execution. For the operator fixtures, a separate model rejects contradictory proof for the active attempt. A stale proof is allowed as test data so the caller's refusal can be tested.
2. [The policy](../recovery_kit/policies.py) gets the intent, immutable saved record, requested quantity and applicable evidence. It returns a `Decision` with ordered `Checkpoint` values. The policy does not receive the cut, simulator, queue, observer, snapshot balance or trace.
3. [The runner](../recovery_kit/runner.py) owns the journal, simulated outputs, interruption injection and restart. It applies a checkpoint, then tests for the requested cut. A local receipt or transfer commits its stock update and record in one indivisible model transition. Restart recreates the policy and decodes the saved record by value. No execution is implied by the next-action recommendation.
4. [The simulated owner](../recovery_kit/authority.py) tracks actual remote applications, pending delivery, expiry and durable refusals independently of the caller. The test observer records applications under the target intent. The write log catches extra requests even if the service suppressed a duplicate.
5. [The audit](../recovery_kit/audit.py) checks each step against the [local](../recovery_kit/oracle.py) or [remote](../recovery_kit/remote_oracle.py) reference model. Neither prediction calls a production policy or the simulated service. The audit checks each recorded mutation within a step. It compares a scoped proof with the exact input, including the attempt number, quantity and verdict.

### Read a report

`exercise(packet, *, adapter_factory=None, observer=None, output=None)` performs no file I/O. Supply a Python dictionary with the three fields in the [contract](../SPEC.md). The optional factory is an `Adapter` class constructed with the intent. Use a fresh `IndependentEffects()` for each run. The returned report retains immutable actions, records, writes and effects.

| Operation | What to expect |
| --- | --- |
| `report.result()` | Exactly the five fields compared by the checker |
| `step.checkpoints` | Executed boundaries only, including each saved record and issued write. Inspection is restricted to the test side. |
| `report.assert_recovery_decisions()` | Identity, guard, restore, application, evidence and built-in policy checks at each step |
| `report.assert_no_duplicate_effects()` | At most one application per intent and effect kind, with a consistent observer |
| `report.assert_same_recovery(other)` | Paired visible-history comparison |
| `explain(report)` | The five fields under `result`, metrics and chronological steps, including diagnostic explanations |
| `PacketError` | Invalid shape, unsupported action or contradictory current operator fixture |
| `Violation` | Stable `code`, one-based `at` and a readable message |

An unavailable read masks the journal in the explanation. The test trace still retains the underlying immutable record for checking preservation. Traces contain fictional data and are intended for developers. Do not supply them to a production retry decision.

`actions_to_recovery` measures actions from the first interruption to a visible success for that stage. A failed restore counts until successful reopening. No interruption gives zero. An open interruption gives JSON `null`. Elapsed operator time is unmeasured. The final `unresolved` flag marks reconciliation or an unavailable journal. Pending work may still need a retry or a destination receipt. `lost_work` counts completed stages missing their effect, `duplicates` counts extra applications, and `unsafe_retries` counts retries of uncertain work which pass the guard or issue a write. The step audit is the acceptance check. A falsely inferred confirmation can still coincide with a real effect.

## Reproduce a failure

A faulty receipt might write stock first, then save completion. If nothing interrupts between those two writes, its result looks identical to the correct answer. The audit still rejects the gap. Look for a single checkpoint that saves the committed state and applies stock together.

```python
from dataclasses import replace
from recovery_kit import Checkpoint, Decision, Receipt, Violation, exercise

class SplitReceipt(Receipt):
    def begin(self, pending):
        return Decision("recorded", (
            Checkpoint("before_commit", pending),
            Checkpoint("stock_only", pending, "receipt"),
            Checkpoint("after_commit", replace(pending, state="committed"),
                       interrupted="reply_lost"),
        ))

packet = {"adapter": "receipt", "intent": "tray-2", "actions": [["attempt", 5, "none"]]}
fault = exercise(packet, adapter_factory=SplitReceipt)
assert fault.result() == exercise(packet).result()
try:
    fault.assert_recovery_decisions()
except Violation as error:
    assert error.code == "unsafe_checkpoint"
else:
    raise AssertionError("the separate stock write went undetected")
```

In `--explain`, each entry in `checkpoints` shows the interruption point, the record saved at that point and the issued write. A null `saved` field means no record was written there. Discarded parts of a plan never appear. For a delayed write the request is recorded at `in_flight` and actual application is observed separately at delivery.

Inject a faulty in-memory device to test whether one send can apply twice. The output device receives requests. A separate observer captures actual jobs, including any extras. A print policy never receives either object.

```python
from recovery_kit import MemoryOutput, Violation, exercise

class DoubleOutput(MemoryOutput):
    def submit(self, request):
        self.applied.extend([request, request])

run = exercise({
    "adapter": "print", "intent": "poster-3",
    "actions": [["attempt", 3, "none"]],
}, output=DoubleOutput())
assert len(run.steps[0].writes) == 1
assert run.result()["units"] == 6
try:
    run.assert_recovery_decisions()
except Violation as error:
    assert error.code == "duplicate_effect"
else:
    raise AssertionError("the extra device output went undetected")
```

Use a fresh device for print, label or a custom output workflow. The receipt and transfer operate on the simulated stock store. The two remote workflows have a separate write owner. Neither accepts a substitute output device. The effect names `receipt`, `ship` and `receive` are reserved for stock changes.

From the source tree, `python demo.py` walks through the examples and a faulty receipt. `python -m tests.faults` prints the reduced packets and observed answers for the test-only defects. None of the faulty adapters is a CLI option.

```python
from recovery_kit import exercise, explore, reduce_failure, Violation
from tests.faults import DoubleReceipt

failure = explore(2, factories={"receipt": DoubleReceipt})["failure"]
assert failure["code"] == "duplicate_effect"
packet = failure["packet"]
assert len(packet["actions"]) == 2
exercise(packet).assert_recovery_decisions()

with_restart = {**packet, "actions": [packet["actions"][0], ["restart"], packet["actions"][1]]}
assert reduce_failure(with_restart, DoubleReceipt) == packet
broken = exercise(packet, adapter_factory=DoubleReceipt)
assert broken.result()["units"] == 10
try:
    broken.assert_no_duplicate_effects()
except Violation as error:
    assert (error.code, error.at) == ("duplicate_effect", 2)
else:
    raise AssertionError("duplicate application escaped detection")
```

`explore(depth)` enumerates by increasing length. Its first failing history is shortest in the declared finite alphabet. `reduce_failure(packet, adapter_factory, budget=50000)` tries ordered subsequences, preserving the violation code and valid evidence. Its answer is shortest among subsequences of that packet, without substituting new actions. It raises `ReductionLimit` if the candidate budget runs out. Recheck the minimized case on both the faulty adapter and its control.

## Add a workflow

Here a mock reservation service returns a durable reference only after a hold. A missing response never clears the hold. The helper supplies the same interruption points as purchase and dispatch. The workflow supplies the evidence rule.

```python
from dataclasses import replace
from recovery_kit import AcknowledgedWrite, Adapter, Checkpoint, Decision, exercise

class Hold(Adapter):
    write = AcknowledgedWrite("hold", "reserved", "before_hold", "after_hold")
    points = write.points
    proofs = ("accepted", "unknown")

    def begin(self, pending):
        return self.write.begin(pending)

    def resolve(self, saved, proof):
        if saved.state != "uncertain" or proof != "accepted":
            return Decision("ignored")
        done = replace(saved, state="confirmed")
        return Decision("confirmed", (Checkpoint("proof", done),))

trace = exercise({
    "adapter": "hold", "intent": "lot-3",
    "actions": [
        ["attempt", 3, "before_record_ack"], ["restart"], ["resolve", "unknown"],
        ["attempt", 3, "none"], ["resolve", "accepted", "lot-3", 1, 3],
    ],
}, adapter_factory=Hold)
trace.assert_recovery_decisions()
assert trace.result()["outcomes"] == ["uncertain", "restored", "ignored", "blocked", "confirmed"]
assert [effect.kind for effect in trace.effects] == ["hold"]
```

For a different transaction boundary, implement `begin` with explicit checkpoints. `followups` maps operation names to supported cuts. Implement `followup` for those operations. Use `next_action` for workflow-specific state. See [the extension tests](../tests/test_extension.py).

Each requested cut in an executing operation must occur exactly once in its plan. A replay or block need not offer a cut because it performs no work. `exercise` raises a `Violation` immediately if a requested boundary is missing, a saved state cannot be read or an effect lacks durable intent. [The driver failure tests](../tests/test_bad_adapters.py) show how to minimize these cases. An interrupted search reports `observed: null` when it cannot produce a valid five-field result.

Trusted extension code runs in process. The API keeps the observer out of normal policy inputs and does not sandbox arbitrary Python. Custom workflows need their own independent expected answers, evidence checks and fault tests. The generic guards cannot prove a third party's receipt semantics. Use a separate packet name for a new workflow. Reserve the six built-in names for those contracts and deliberate fault injection.

## Scope of verification

The exhaustive run covers one through six actions in the original receipt and print profiles. Each history starts with quantity five. Receipt has three cuts including `none`. Print has four including `none`. Later attempts choose five or six and any original cut. A restart is always available. Only an uncertain print adds one consistent resolution. The algorithm keeps complete histories even when several reach the same state.

The additional cuts and workflows use named examples, paired histories, adversarial tests and Hypothesis stateful generation. They are outside that finite guarantee. Simulated durability covers restarts within a run. A power failure, storage engine, concurrent transaction isolation, actual API retention and physical output require separate qualification by their owners. The version check models two serialized requests from the same old snapshot, without real threads or clocks.

See [the evidence](verification.md), [case derivations](examples.md) and [adoption trial](adoption.md).
