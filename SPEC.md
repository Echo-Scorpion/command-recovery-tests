# Interrupted-command packet contract

One request can lose its reply after an effect happened. A receipt journal can prove whether a local stock change committed. A simulated printer may leave an operator with no reliable confirmation. Exercise both using the same trace format.

## Original profile

Each `input.json` supplies one `adapter` (`receipt` or `print`), one logical `intent` ID and a chronological `actions` array. Start with no record and no effects. First action is an attempt. The first attempted positive integer quantity becomes the intent’s durable payload. Later attempts always reuse the ID. Maintain an independent observer counting simulated external effects. Recovery code can see only the saved journal and explicit evidence.

- `["attempt", quantity, point]` registers the payload if absent. A changed quantity always returns `conflict` before any other handling. A matching committed or confirmed intent returns `replayed`. A matching uncertain one returns `blocked`. These outcomes leave state and effects unchanged.
- `["restart"]` discards transient state, reloads the durable journal and returns `restored`. Simulated effects persist. A restart never initiates execution or infers whether a print occurred.
- `["resolve", proof]` is an explicit operator decision for uncertain print intents. Proof `sent` changes the state to `confirmed` and returns `confirmed`. Proof `not_sent` changes it to `pending` and returns `cleared`. Neither sends anything. The fixtures supply consistent evidence.

## Fresh or pending attempts

| Adapter | Point | Durable state after step | Outcome | Effect on this step |
| --- | --- | --- | --- | ---: |
| receipt | `before_commit` | pending | interrupted | 0 |
| receipt | `after_commit` | committed | reply_lost | 1 |
| receipt | `none` | committed | recorded | 1 |
| print | `after_prepare` | uncertain | uncertain | 0 |
| print | `after_send` | uncertain | uncertain | 1 |
| print | `after_ack` | confirmed | reply_lost | 1 |
| print | `none` | confirmed | printed | 1 |

For receipt, commit the simulated inventory change and the completion record together. For print, persist the uncertain record before crossing the simulated send boundary. The before-send and after-send interruptions deliberately leave identical evidence for recovery. The test observer can distinguish them. Application recovery cannot.

Each executed checkpoint is a possible loss of control. A stock mutation and its completion must be one checkpoint. Output preparation must already be durable when a send is issued. A later checkpoint cannot repair a violation of those rules. Restart and guarded outcomes cannot write a temporary record, even if they would restore the old value before returning.

## Decision

Return one `outcomes` string for each action in order, final `state`, integer `effects` counting distinct simulated applications, `units` equal to the sum of quantities actually applied, and `next_action`. Map pending to `retry_same`, uncertain to `reconcile`, and committed or confirmed to `done`. Never count an attempt, restart, replay or resolution as an extra effect.

[The first trace](examples/01-lost-reply/input.json) commits five units and loses the response. After reopening, the same request returns the original success without adding stock. [Case 05](examples/05-sent-no-ack/input.json) and [case 06](examples/06-intent-before-send/input.json) both need review even though one has a count of zero.

## Pilot boundary

Implement the store, simulated effects, failure injection and recovery as separate roles. Add tests that reconstruct the adapter from durable data and reject duplicate effects. Include a trace where a deliberately faulty mock double-applies an operation and show that the test catches it. Keep the faulty adapter out of the normal path.

This is an in-memory model of one intent at a time. It does not establish durability or delivery guarantees for any real service. No hardware, live receipts, network calls or actual printing are part of the task.

## CLI and acceptance checks

The command `python app.py` takes one directory argument, which may be an absolute path containing spaces. Read only its ordinary `input.json`. The directory name is arbitrary. Preserve its contents and send exactly one UTF-8 JSON object to stdout. Send ordinary diagnostics to stderr. Return zero for every specified outcome, including conflicts, failed reads and unresolved writes. Exit 1 signals a failed audit. Exit 2 signals invalid invocation, unreadable input or a packet outside the profile.

From the library root, `python verify.py --run python app.py` runs the implementation on fresh copies of all original and extended inputs. The checker compares key presence, JSON types, values and array order. Object key order and whitespace do not matter. Each tiny example has a 30-second timeout. `python verify.py` by itself checks readability only. The [verification guide](README.md#verify-this-tree) lists the commands.

[Case 13](examples/13-clear-conflict-replay/input.json) restarts between clearance and retry. Approval survives, the changed quantity conflicts and the repeated successful intent replays.

## Extended profiles

The same five output keys apply to every workflow. The input must be a JSON object with exactly `adapter`, `intent` and `actions`. Names are case-sensitive. IDs are nonblank strings, compared exactly, without normalization. Quantities and attempt numbers are positive integers. Booleans, fractional quantities, duplicate object keys, nonfinite numbers and unsupported actions are rejected. The CLI accepts UTF-8 with an optional BOM. An input never names Python code or a file to execute.

Every real attempt increments its durable, one-based attempt number. A conflict, replay or block keeps that number. The original key binds quantity within one fixed operation and route per run. Two independent runs do not share persistence.

### Interruption and proof

| Additional action or cut | Meaning |
| --- | --- |
| `["restart","during_restore"]` | Stop while reopening. Return `interrupted`. |
| `["restart","corrupt"]` | Simulate a truncated read. Return `invalid_record`. The good underlying record survives. |
| `before_record_ack` | The effect happened and a volatile acknowledgement is lost. The saved decision remains uncertain. Supported by print, label, dispatch and both remote profiles. |
| `["resolve",proof,id,attempt,quantity]` | Bind operator proof to a specific intent, operation, payload and attempt. A foreign or stale claim is ignored. The short form means trusted evidence for the current stage. |
| `["resolve","unknown"]` | An inconclusive review of a print, label purchase or dispatch is ignored. Even a matching ID, attempt and quantity in the longer form cannot establish an outcome. |

After a failed read, the caller sees `unavailable` and `restore`. Until another successful restart, no command, confirmation, clearance or proof request can pass. In-flight deliveries and independent environmental changes may continue. A normal restart retains the earlier payload and state. No restart may issue a write.

Operator proofs apply only while the addressed stage is uncertain. Inapplicable proof is ignored. An applicable proof contradicted by the fictional history is a packet error before execution. This fixture validation is independent of the policy and actual observer. It does not authenticate real evidence. Late conflicting claims require investigation. They never establish a different attempt's result.

### Shipping labels

Use adapter `label`. The first attempt buys one batch under the original intent. A purchase and its optional dispatch are distinct stages.

| Stage | Cut before effect | Cut after effect | Receipt lost | No cut | Positive and negative proofs |
| --- | --- | --- | --- | --- | --- |
| `["attempt",quantity,point]` | `before_buy` | `after_buy` | `after_ack` | `purchased` | `bought`, `not_bought` |
| `["dispatch",point]` | `after_prepare` | `after_send` | `after_ack` | `dispatched` | `sent`, `not_sent` |

Use point `none` for uninterrupted work. Both cuts around an effect give `uncertain` and require reconciliation. `after_ack` returns `reply_lost` with durable stage completion. A confirmed purchase allows an explicit dispatch. Until dispatch is requested, purchase completion alone is `done`. Repeating the purchase replays it even while dispatch remains uncertain.

Dispatch has its own attempt counter. Its states are `dispatch_uncertain` → `reconcile`, `dispatch_pending` → `retry_dispatch` and `dispatched` → `done`. Only matching dispatch proof can confirm or clear it. After completion, another dispatch replays. A new, intentional reprint would require a separately authorized intent.

### Inventory transfer

Use adapter `transfer`. The initial lot contains the requested quantity at one source, with zero in transit or at the fixed destination. Each leg atomically updates the journal and its stock locations.

| Action | Before | After | No cut |
| --- | --- | --- | --- |
| `["attempt",quantity,point]` | `before_ship` leaves pending | `after_ship` moves the lot to transit | `none` returns `shipped` |
| `["receive",point]` | `before_receive` leaves it in transit | `after_receive` credits the destination | `none` returns `received` |

Before each leg a cut returns `interrupted`. After it, a cut returns `reply_lost`. Receiving before shipment is blocked. A completed leg replays. In transit the next action is `receive`. Only destination credit makes the transfer `done`. Total stock must be conserved and each individual location must match its stage.

### Separate write owner

Adapters `remote_receipt` and `queued_print` model a service with durable per-intent deduplication, status lookup and irrevocable refusal. The latter counts a simulated print job accepted by this queue. Physical output is outside the contract.

| Attempt point | What happened | Durable decision |
| --- | --- | --- |
| `before_connect` | Local intent only, `interrupted` | `pending`, retry same payload once online |
| `after_prepare` | Saved uncertain before send | `uncertain`, reconcile |
| `in_flight` | A write was issued and can arrive later | `uncertain`, reconcile |
| `after_send`, `before_record_ack` | Owner applied the write | `uncertain`, reconcile |
| `after_ack` | Completion saved, reply lost | `confirmed`, done |
| `none` | Receipt `recorded` or job `printed` | `confirmed`, done |

| Action | Effect on recovery |
| --- | --- |
| `["check",id,attempt,quantity]` | Ask the owner. Matching `applied` confirms. A recorded `fenced` refusal clears the original attempt. Absence returns `unknown`. |
| `["fence",id,attempt,quantity]` | Only for a matching uncertain attempt. If already applied, confirm it. Otherwise atomically prevent future delivery before clearing. Expired evidence cannot clear. |
| `["deliver",attempt]` | Deliver a queued envelope. A repeated, absent or refused job returns `suppressed`. Delivery alone leaves the caller's journal unchanged. |
| `["expire",attempt]` | Hide the verdict for that existing attempt. Preserve applied work, durable refusals and the current journal. A future attempt is ignored. |
| `["offline"]`, `["online"]` | Change caller connectivity only. Reconnection never dispatches. A disconnected pending retry or owner query returns `offline`. |
| `["retry_if",version,quantity,point]` | Submit a retry conditioned on the attempt number read by this caller. Changed payload conflicts first. A different version returns `stale`. The ordinary attempt guards still apply. The model serializes comparison and registration. |
| `["test_passed"]` | A passing report provides no evidence of a particular write. |
| `["other",id,quantity]`, `["snapshot"]` | Remote receipts only. Post independent work under a different intent or observe the balance and revision. An identical external repeat counts once. Reusing that ID with a different quantity invalidates the packet before execution. Neither action can complete the target command. |

### Counting

`effects` counts actual applications for the target intent. `units` sums quantity once **per applied stage**. Shipping and receiving five units produces two effects and ten stage-units while final inventory remains five. Buying and dispatching one label likewise counts twice. Other writers affect the remote snapshot only. `--explain` reports client writes separately, including an envelope still in flight or a send suppressed by deduplication.

[Worked derivations](docs/examples.md) and [the test guide](docs/guide.md) describe diagnostics, bounded search, reproducible failures and assumptions.
