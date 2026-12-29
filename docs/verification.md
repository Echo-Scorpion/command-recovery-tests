# Verification and release checks

## What is under test

Local candidate `command-recovery-kit` 0.1.0 targets Python 3.13 and 3.14. The starting point had 12 readable example pairs and no executable adapter. The candidate preserves those 12 and adds 38 cases. [Every input has a worked answer](examples.md).

On Windows, the project used CPython 3.13.5 and 3.14.0 in separate environments. The primary development environment used pytest 9.2.0, Hypothesis 6.179.0, Ruff 0.17.8, mypy 1.20.2, build 1.6.1 and Hatchling 1.33.0. The checks below define what to repeat for another environment. No network or hardware is needed to run the library. Preparing build and test dependencies may require a package index.

The suite includes six generated workflow tests. The [device checks](../tests/test_device.py) simulate one request producing either zero or two applications. The [bad adapter checks](../tests/test_bad_adapters.py) require a shortest reproduction if an adapter misses a cut or writes without first binding intent.

## Reproduce the checks

Start at the source root in a new virtual environment. Use a clean directory for distribution artifacts. Run these steps one at a time.

```console
python -m pip install ".[dev,test]"
python -m ruff format --check app.py demo.py recovery_kit tests scripts
python -m ruff check app.py demo.py recovery_kit tests scripts
python -m mypy --strict recovery_kit
python verify.py
python verify.py --run python app.py
python -c "import hypothesis"
python -m pytest -q
python demo.py
python -m tests.faults
python -m build --no-isolation
python scripts/check_dist.py
```

The first checker only verifies readability. The implementation checker copies each packet to a temporary directory and checks the exact five fields and their types. All 50 CLI answers matched locally. The [unit and process tests](../tests/) include invalid JSON, Unicode and spaces in paths, immutable packets, repeated execution, argument errors, adapter extensions and documentation examples. A complete run must include Hypothesis. Running in a minimal environment without it skips the generated suite.

The [distribution check](../scripts/check_dist.py) compares package files and the source archive with the checkout. It rejects unexpected members and checks the embedded README, Apache-2.0 metadata, license and notice in each archive. The wheel contains only the library and package metadata.

Each archive gets a separate clean environment and an import-origin check. The [installed probe](../scripts/installed_probe.py) repeats the paired histories, false-confirmation checks, ten faulty policies, both label trials and standalone API examples. The script also probes both installed entry points and replays the reference suite against each installed console command. It runs the full bounded profile from the installed wheel with isolated imports. To install with no index, first prepare compatible build wheels for the current platform and Python version, including all Hatchling dependencies.

```console
python -m pip download --only-binary=:all: --dest work/build-dependencies "hatchling==1.33.0"
python scripts/check_dist.py --wheelhouse work/build-dependencies
```

The verification workflow selects Windows and Ubuntu with both supported Python versions. Each job has read-only repository permissions. Installation, validation and packaging are local to the runner. There is no publication step. Public repositories run checks on pull requests and pushes to `main`. Private repositories skip automatic runner jobs. A manual private run requires explicit confirmation of the available allowance. A skipped job provides no test evidence.

### Outcomes of the 50 named histories

The [demo](../demo.py) recomputes these from the step traces. It performs a fresh audit for each case. The 304 actions include 63 restarts and 31 blocked operations. There were 53 issued writes, 50 applied effects, zero duplicate applications, zero unsafe retries and zero stages reported complete without an effect.

| Next action | Histories | Interpretation |
| --- | ---: | --- |
| `done` | 34 | The requested stage completed |
| `retry_same` | 2 | Pending and eligible for explicit retry |
| `receive` | 2 | The lot is still in transit |
| `reconcile` | 11 | The caller lacks sufficient proof |
| `restore` | 1 | A good read is still required |

The two lost-reply receipt actions after interruption are a restart and a replay. The two ambiguous prints remain open. Across all 50 cases, three had no interruption, 33 reached a visible answer to their first interruption after two to nine actions, and 14 never reached that answer within the supplied sequence. This last count includes pending retries. The next-action table measures the final state, even when a later stage was interrupted too. These counts are specific to the selected cases.

## Bounded coverage

`python -m recovery_kit --explore 6` checks every eligible history of each length independently. The original profiles use quantities five and six, a first attempt of five, every original cut, unlimited plain restarts within the bound and one consistent resolution only while a print is uncertain. See [the search implementation](../recovery_kit/search.py).

| Actions | Receipt | Print |
| ---: | ---: | ---: |
| 1 | 3 | 4 |
| 2 | 21 | 38 |
| 3 | 147 | 360 |
| 4 | 1,029 | 3,404 |
| 5 | 7,203 | 32,140 |
| 6 | 50,421 | 303,100 |
| Total | 58,824 | 339,046 |

There are three first receipt cuts and seven choices at every later position. For print, each prefix has nine continuations plus one resolution if uncertain. A fresh quantity-five print yields two uncertain histories and two confirmed histories. From a pending prefix, two matching attempts become uncertain, two become confirmed and five choices preserve pending. An uncertain prefix stays uncertain for nine choices. Resolution moves it to confirmed if sent or pending if unsent. A confirmed prefix stays confirmed for all nine choices.

The recorded total is **397,870** with 234,693 done, 20,065 eligible to retry the same payload, and 143,112 requiring reconciliation. The release check asserts every length and decision count and requires no failing history. These are simulated histories. Their proportions cannot predict incident rates.

Use this independent count to check the per-length totals without invoking the runner. Separate the two uncertain print histories because their one consistent resolution leads to different states.

```python
receipt_pending, committed = 1, 2
pending, unsent, sent, confirmed = 0, 1, 1, 2
done = retries = uncertain = 0
for length in range(1, 7):
    done += committed + confirmed
    retries += receipt_pending + pending
    uncertain += unsent + sent
    receipt_pending, committed = 5 * receipt_pending, 7 * committed + 2 * receipt_pending
    pending, unsent, sent, confirmed = (
        5 * pending + unsent, 9 * unsent + pending,
        9 * sent + pending, 9 * confirmed + 2 * pending + sent,
    )
assert (done, retries, uncertain) == (234693, 20065, 143112)
assert done + retries + uncertain == 397870
```

The [stateful suite](../tests/test_stateful.py) uses six independent profile runs, each configured for 60 examples with up to 25 state-machine steps, deterministic generation and no stored example database. It explores new cuts, versioned retries, proof order, outages, Unicode IDs and large quantities. Generated examples supplement the fixed search. No claim of exhaustive coverage extends to the larger alphabet.

## Adversarial controls

For each control, [the test](../tests/test_faults.py) checks a good run, injects a defective adapter, verifies the violation code, reduces the input and replays the shortened history against both adapters. Counts below are actions in the shortest failing subsequence of the named case.

| Seed | Case | Detection | Actions |
| --- | ---: | --- | ---: |
| Duplicate receipt after a lost reply | 01 | `duplicate_effect` | 2 |
| False completion before commit | 02 | `false_confirmation` | 1 |
| Dispatch during restoration | 06 | `restart_effect` | 2 |
| Retry while uncertain | 06 | `unsafe_retry` | 2 |
| Decide using a supposed hidden no-send bit | 06 | `unsafe_retry` | 1 |
| Lose saved clearance on restart | 13 | `restore_changed` | 3 |
| Bypass the quantity check after clearance | 13 | `conflict_bypassed` | 3 |
| Confirm a newer attempt with an earlier acknowledgement | 43 | `false_confirmation` | 4 |
| Extra control, reuse an old refusal | 19 | `unsafe_retry` | 4 |
| Extra control, accept another writer's receipt | 16 | `false_confirmation` | 3 |

All eight named defects and both additional controls were detected. The hidden-bit seed models one branch without granting recovery access to the observer. A separate [paired mutation](../tests/test_isolation.py) makes two decisions depend on observed counts **after** execution. It fails at the first step. A damaged observer cannot steer execution. [Suppressed-write tests](../tests/test_writes.py) catch an extra request even when the final count stays correct.

An adapter could apply stock first, commit the journal later and return the right count with a retryable record in between. The [checkpoint tests](../tests/test_journal.py) require rejection of that intermediate state. They also cover exact proof retention, invalid identity types, malformed state at send, temporary writes during restore, replays that edit the journal, conflicting external IDs and a safe dispatch registration before preparation. The [split receipt demonstration](guide.md#reproduce-a-failure) runs again in both clean installs.

## Decision boundaries

Both [adoption trials](adoption.md) missed the provisional 25% reduction in recurring time. The first follow-up took 67.0% longer with the helper. The revised helper took 43.5% longer across two different changes. No human savings or payback are established. Tests demonstrate conformance within the simulated contracts only. Real deduplication scope, durable storage, transport ordering, manual proof and physical delivery remain the responsibility of the integrating system.
