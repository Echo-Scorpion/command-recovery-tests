# Security reporting

The maintained target is the current `main` branch. Include the commit or distribution version in a report. This simulation does not certify real devices, databases, operators or external evidence.

## Send a confidential report

Do not put a suspected security issue, private data or a sensitive reproduction in an issue, pull request or discussion.

- If **Report a vulnerability** appears under [Security advisories](https://github.com/Echo-Scorpion/command-recovery-tests/security/advisories), use that private form.
- For a private checkout, contact the maintainer through the private channel used to grant access. If neither channel is available, request a confidential contact method from the maintainer without sharing any details of the problem. Wait for that channel before sending the report.

Include the affected version, operating system, Python version, impact, and a minimal fictional input if safe. Explain the expected decision and observed behavior. Remove tokens, real identifiers, local paths and customer data. Never send credentials or live devices' output.

## Boundaries

The CLI reads an input packet and reports a simulation. Keep input sizes bounded. Custom Python adapters run with the caller's privileges. Run only trusted code in a disposable environment. Use fictional operations even when a report concerns an external integration. A normal inconclusive outcome (`reconcile`) is part of the protocol.

Maintainers should acknowledge privately, reproduce with simulated inputs, agree on a disclosure plan with the reporter and verify any fix against the smallest failing trace and the full suite. Confirm that a working confidential reporting channel is available before public distribution.
