# Why these answers follow

Each row pairs the exact action sequence with its independently specified answer. Click the name to open the packet or its count to see the complete expected JSON. An effect means an application of the target intent. The unit column counts every applied stage, so the two legs of a transfer count twice. Decisions must rely on evidence available to the caller.

Start with [the packet contract](../SPEC.md) or [the worked comparison](guide.md). To reproduce a row from the project root, run `python app.py --explain examples/01-lost-reply` with its directory name.

## Original reference cases

| Packet | Effects / units | Next action | Derivation |
| --- | ---: | --- | --- |
| [01-lost-reply](../examples/01-lost-reply/input.json) | [1 / 5](../expected/01-lost-reply.json) | `done` | Stock and completion committed together before the lost reply. The reopened receipt replays. |
| [02-crash-before-commit](../examples/02-crash-before-commit/input.json) | [1 / 5](../expected/02-crash-before-commit.json) | `done` | The first cut precedes commit. Only the retry adds five units. |
| [03-intent-conflict](../examples/03-intent-conflict/input.json) | [1 / 5](../expected/03-intent-conflict.json) | `done` | Six conflicts with the saved five. The original completion survives restart. |
| [04-pending-receipt](../examples/04-pending-receipt/input.json) | [0 / 0](../expected/04-pending-receipt.json) | `retry_same` | The first commit never ran. Ten conflicts and only five can be retried. |
| [05-sent-no-ack](../examples/05-sent-no-ack/input.json) | [1 / 5](../expected/05-sent-no-ack.json) | `reconcile` | A send took place before acknowledgement was saved. The matching retry is blocked. |
| [06-intent-before-send](../examples/06-intent-before-send/input.json) | [0 / 0](../expected/06-intent-before-send.json) | `reconcile` | Preparation ended before send. The journal is identical to 05, so the caller must also wait. |
| [07-proof-of-print](../examples/07-proof-of-print/input.json) | [1 / 5](../expected/07-proof-of-print.json) | `done` | Explicit proof identifies the earlier send. A subsequent request replays. |
| [08-proof-of-no-print](../examples/08-proof-of-no-print/input.json) | [1 / 5](../expected/08-proof-of-no-print.json) | `done` | Proof excludes a send, clearance survives restart, and only the authorized retry prints. |
| [09-confirmed-before-reply](../examples/09-confirmed-before-reply/input.json) | [1 / 5](../expected/09-confirmed-before-reply.json) | `done` | Acknowledgement was durable before the reply was lost. Reopening permits replay. |
| [10-restart-twice](../examples/10-restart-twice/input.json) | [1 / 5](../expected/10-restart-twice.json) | `reconcile` | Two restarts add no evidence. Six conflicts and five remains blocked. |
| [11-repeated-success](../examples/11-repeated-success/input.json) | [1 / 5](../expected/11-repeated-success.json) | `done` | Repeated confirmed requests return the original result before and after restart. |
| [12-retry-authorized](../examples/12-retry-authorized/input.json) | [0 / 0](../expected/12-retry-authorized.json) | `retry_same` | Clearance authorizes a future retry. No retry was requested yet. |

## Clearance and volatile acknowledgement

| Packet | Effects / units | Next action | Derivation |
| --- | ---: | --- | --- |
| [13-clear-conflict-replay](../examples/13-clear-conflict-replay/input.json) | [1 / 5](../expected/13-clear-conflict-replay.json) | `done` | After clearance and restart, reject six, send five once, then replay the original request. |
| [14-volatile-ack](../examples/14-volatile-ack/input.json) | [1 / 5](../expected/14-volatile-ack.json) | `done` | The acknowledgement was volatile at the cut. A later trusted proof confirms the single send. |

## Remote receipts and misleading reads

| Packet | Effects / units | Next action | Derivation |
| --- | ---: | --- | --- |
| [15-original-movement](../examples/15-original-movement/input.json) | [1 / 5](../expected/15-original-movement.json) | `done` | The later balance and passing test are inconclusive. The owner's matching movement proves this receipt. |
| [16-other-movement](../examples/16-other-movement/input.json) | [0 / 0](../expected/16-other-movement.json) | `reconcile` | Another writer supplied the same five units and revision. Its proof has the wrong intent. The target remains unknown. |
| [17-late-delivery](../examples/17-late-delivery/input.json) | [1 / 5](../expected/17-late-delivery.json) | `done` | An empty lookup does not exclude an in-flight delivery. Only the later matching lookup can confirm it. |
| [18-fenced-retry](../examples/18-fenced-retry/input.json) | [1 / 5](../expected/18-fenced-retry.json) | `done` | The owner refuses attempt one permanently. Late delivery is suppressed, six conflicts and attempt two adds five. |
| [19-stale-proof](../examples/19-stale-proof/input.json) | [1 / 5](../expected/19-stale-proof.json) | `done` | The old refusal belongs to attempt one. It cannot clear attempt two, whose own movement later confirms it. |
| [20-evidence-expired](../examples/20-evidence-expired/input.json) | [1 / 5](../expected/20-evidence-expired.json) | `reconcile` | The movement happened but its evidence expired. Neither lookup nor a new refusal can justify a retry. |
| [21-disconnected](../examples/21-disconnected/input.json) | [1 / 5](../expected/21-disconnected.json) | `done` | No answer is available offline. Reconnection sends nothing and the online lookup confirms the original receipt. |
| [22-wrong-payload-proof](../examples/22-wrong-payload-proof/input.json) | [1 / 5](../expected/22-wrong-payload-proof.json) | `reconcile` | The queried payload is six. It cannot confirm the saved five, and changing the payload conflicts. |

## Interrupted restoration

| Packet | Effects / units | Next action | Derivation |
| --- | ---: | --- | --- |
| [23-crash-during-restore](../examples/23-crash-during-restore/input.json) | [1 / 5](../expected/23-crash-during-restore.json) | `done` | The receipt was already committed. A second crash during restoration makes callers wait for a readable journal. |
| [24-invalid-read](../examples/24-invalid-read/input.json) | [1 / 5](../expected/24-invalid-read.json) | `restore` | The simulated read is truncated. Both operator proof and execution are blocked until the next good read. |
| [25-delivery-during-restore](../examples/25-delivery-during-restore/input.json) | [1 / 5](../expected/25-delivery-during-restore.json) | `done` | An external envelope can arrive while recovery is unavailable. Only a good restart and owner query confirm it. |
| [26-failed-restore-after-clear](../examples/26-failed-restore-after-clear/input.json) | [1 / 5](../expected/26-failed-restore-after-clear.json) | `done` | Two failed reads leave the saved clearance intact. On reload reject six, then allow five once. |

## Labels and scoped proof

| Packet | Effects / units | Next action | Derivation |
| --- | ---: | --- | --- |
| [27-label-unknown](../examples/27-label-unknown/input.json) | [0 / 0](../expected/27-label-unknown.json) | `reconcile` | Purchase has not happened. Dispatch and a second purchase are blocked because the caller cannot prove that. |
| [28-label-purchased](../examples/28-label-purchased/input.json) | [1 / 1](../expected/28-label-purchased.json) | `reconcile` | The label was bought. The purchase record is identical to 27, so both operations remain blocked. |
| [29-label-dispatch](../examples/29-label-dispatch/input.json) | [2 / 2](../expected/29-label-dispatch.json) | `done` | A purchase proof allows dispatch. A second purchase proof cannot confirm the send. Only send proof closes it. |
| [30-label-clearance](../examples/30-label-clearance/input.json) | [2 / 4](../expected/30-label-clearance.json) | `done` | Clear purchase and dispatch separately. Each successful stage applies two units exactly once. |
| [31-dispatch-ack-lost](../examples/31-dispatch-ack-lost/input.json) | [2 / 2](../expected/31-dispatch-ack-lost.json) | `done` | Both acknowledgements were saved. Replaying the purchase and dispatch does no new work. |
| [32-stale-dispatch-proof](../examples/32-stale-dispatch-proof/input.json) | [2 / 2](../expected/32-stale-dispatch-proof.json) | `done` | The first dispatch refusal cannot clear the second send. Matching proof for dispatch two confirms it. |
| [33-foreign-print-proof](../examples/33-foreign-print-proof/input.json) | [1 / 2](../expected/33-foreign-print-proof.json) | `done` | Wrong identity, quantity or attempt each invalidates the claim. Only the exact matching proof confirms the send. |

## Stock at each location

| Packet | Effects / units | Next action | Derivation |
| --- | ---: | --- | --- |
| [34-transfer-in-transit](../examples/34-transfer-in-transit/input.json) | [1 / 5](../expected/34-transfer-in-transit.json) | `receive` | The shipment committed. Replaying shipment never credits the destination, so receiving is still required. |
| [35-transfer-receive](../examples/35-transfer-receive/input.json) | [2 / 10](../expected/35-transfer-receive.json) | `done` | The first ship cut and first receive cut precede their commits. Each leg then applies five once. |
| [36-transfer-complete](../examples/36-transfer-complete/input.json) | [2 / 6](../expected/36-transfer-complete.json) | `done` | Three units move twice across two locations. Receiving again replays and a changed quantity conflicts. |
| [37-same-total-wrong-transfer](../examples/37-same-total-wrong-transfer/input.json) | [1 / 5](../expected/37-same-total-wrong-transfer.json) | `receive` | Five are in transit after the interrupted receive. Conservation would also hold if the destination were credited incorrectly. |

## Connectivity, duplicate messages and late replies

| Packet | Effects / units | Next action | Derivation |
| --- | ---: | --- | --- |
| [38-offline-queue](../examples/38-offline-queue/input.json) | [1 / 5](../expected/38-offline-queue.json) | `done` | A saved intent waits for connectivity. Only the second attempt sent. The first attempt's query cannot confirm it. |
| [39-duplicate-delivery](../examples/39-duplicate-delivery/input.json) | [1 / 5](../expected/39-duplicate-delivery.json) | `done` | The service sees the same envelope repeatedly while offline and after reconnect. Only its first application counts. |
| [40-no-match-no-fence](../examples/40-no-match-no-fence/input.json) | [1 / 5](../expected/40-no-match-no-fence.json) | `reconcile` | Refusal requests for a different attempt, amount or ID cannot prevent delivery. Actual delivery still needs proof. |
| [41-repeated-proof](../examples/41-repeated-proof/input.json) | [1 / 2](../expected/41-repeated-proof.json) | `done` | The original clearance and the later confirmation are each idempotent. A stale refusal cannot authorize a third send. |
| [42-late-other-same-total](../examples/42-late-other-same-total/input.json) | [1 / 5](../expected/42-late-other-same-total.json) | `done` | A matching total came from a neighbor. The target arrives later. Its own lookup proves five units even though the total is ten. |
| [43-stale-confirmation](../examples/43-stale-confirmation/input.json) | [1 / 5](../expected/43-stale-confirmation.json) | `done` | Attempt one was cleared. Its late positive claim cannot prove attempt two even though two actually sent. Only the correct proof closes it. |
| [44-stale-confirmation-no-send](../examples/44-stale-confirmation-no-send/input.json) | [0 / 0](../expected/44-stale-confirmation-no-send.json) | `reconcile` | Repeat the earlier claim from 43 but cut attempt two before send. The same journal still requires reconciliation. |

## Queued prints and competing callers

| Packet | Effects / units | Next action | Derivation |
| --- | ---: | --- | --- |
| [45-print-delayed](../examples/45-print-delayed/input.json) | [1 / 2](../expected/45-print-delayed.json) | `done` | The queue reports no conclusion while a job is in flight. Block resubmission, then confirm its later delivery. |
| [46-print-refused](../examples/46-print-refused/input.json) | [1 / 2](../expected/46-print-refused.json) | `done` | Only an irrevocable refusal makes a new job safe. The old envelope arrives after success and cannot take effect. |
| [47-competing-retries](../examples/47-competing-retries/input.json) | [1 / 5](../expected/47-competing-retries.json) | `done` | Two callers observed version one. One registers version two. The other is stale, and expiring version one leaves version two provable. |
| [48-retry-version-and-quantity](../examples/48-retry-version-and-quantity/input.json) | [1 / 2](../expected/48-retry-version-and-quantity.json) | `done` | Advancing a version before connection still excludes stale callers. A changed quantity conflicts first. A fresh owner completes and replays. |

## Inconclusive operator checks

| Packet | Effects / units | Next action | Derivation |
| --- | ---: | --- | --- |
| [49-inconclusive-print](../examples/49-inconclusive-print/input.json) | [0 / 0](../expected/49-inconclusive-print.json) | `reconcile` | The interruption preceded the send. Two inconclusive checks, one with exact identifiers, cannot rule out a send from the caller's perspective. The retry stays blocked. |
| [50-inconclusive-label](../examples/50-inconclusive-label/input.json) | [2 / 6](../expected/50-inconclusive-label.json) | `done` | Purchase and dispatch each applied once. Each inconclusive review leaves the next write blocked. Only the two positive proofs close their respective stages. |

## Cases that require inspection inside a run

The [journal regressions](../tests/test_journal.py) include cases that deliberately have the same five-field answer as a correct run, plus an invalid packet with no answer.

- Saving five units first and completion later leaves a window in which the pending intent could add five more. Splitting the destination credit from its transfer journal has the same problem. Both must fail the checkpoint audit even when the final balances match.
- A send performed under a temporary retryable record, an overwritten identity and a temporary journal edit during restart or replay must fail even if the final record is restored.
- An operator acknowledgement for attempt one cannot become a different verdict or disappear from the trace. Boolean `true` cannot stand in for the integer `1`.
- An empty or missing journal state would leave restart unable to decide. It fails even when the next checkpoint would replace it. Dispatch may register its new attempt as pending before preparation. Once prepared, it must stay uncertain until acknowledgement or conclusive proof.
- After the target adds five, an unrelated one-unit write redelivered under the same ID leaves a balance of six at revision two. Changing the redelivered amount invalidates the packet, so even the first five-unit command must leave the observer empty.
