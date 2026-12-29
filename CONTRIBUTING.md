# Contributing

Start with the [two receipt histories](README.md#first-run) and the [packet contract](SPEC.md). A useful contribution explains which evidence the caller could still read after an interruption.

See the [code of conduct](https://github.com/Echo-Scorpion/command-recovery-tests/blob/main/CODE_OF_CONDUCT.md) for expectations during review and ways to report misconduct.

## Run locally

Use CPython 3.13 or 3.14. From the source root, run `python -m venv .venv`. Use `.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` in Bash. Then run the following commands.

```console
python -m pip install ".[dev,test]"
python app.py --explain examples/01-lost-reply
python -m pytest -q
```

If script activation is restricted, use the environment's Python executable directly. See the [complete checks](docs/verification.md#reproduce-the-checks) for lint, typing, CLI fixtures and isolated package tests. Run the affected tests while editing and the full sequence before submitting a candidate. Include any skips in the test report.

## Propose a case or rule

1. Identify the interruption point and the durable record on each side. Include a second history with the same visible evidence when possible. Use small fictional IDs and quantities.
2. Add `examples/NN-short-name/input.json` and `expected/NN-short-name.json`. Derive the answer independently. Explain it in the [case index](docs/examples.md) with links, effect and unit counts, and the next action. Update aggregate counts and any fixed workload checks deliberately.
3. Test the recovery decision separately from what the observer saw. Check restart, repeated attempts, changed payloads, missing proof and a stale proof. Include a case that would fail with the disputed behavior.
4. Update the contract and [guide](docs/guide.md) if the public API changes. Explain compatibility for existing packets. Keep adapters in memory and keep observer state out of the recovery policy.

Use a short branch and a focused pull request. Give the exact command, expected answer, actual result and smallest reproduction. Mark any extension code as trusted Python. Keep live data, credentials, company exports, machine paths and build outputs out of patches and reports. Use the [security policy](SECURITY.md) for confidential issues.

## Rights and attribution

Contribute only material you are authorized to submit under [Apache-2.0](LICENSE). Retain [NOTICE](NOTICE) and relevant third-party terms. Identify the source, terms and distribution impact of any new dependency, copied material or dataset. Flag unclear rights before proposing inclusion.
