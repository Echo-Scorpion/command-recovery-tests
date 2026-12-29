# Security reporting

The maintained target is the current `main` branch. Include the commit or distribution version in a report. This simulation does not certify real devices, databases, operators or external evidence.

## Send a confidential report

Do not put a suspected security issue, private data or a sensitive reproduction in an issue, pull request or discussion.

[Report a vulnerability privately on GitHub](https://github.com/Echo-Scorpion/command-recovery-tests/security/advisories/new). If you cannot use the form, ask the maintainer for a confidential contact method without sharing any details of the problem. Wait for that channel before sending the report.

Include the affected version, operating system, Python version, impact, and a minimal fictional input if safe. Explain the expected decision and observed behavior. Remove tokens, real identifiers, local paths and customer data. Never send credentials or live devices' output.

## Boundaries

The CLI reads an input packet and reports a simulation. Keep input sizes bounded. Custom Python adapters run with the caller's privileges. Run only trusted code in a disposable environment. Use fictional operations even when a report concerns an external integration. A normal inconclusive outcome (`reconcile`) is part of the protocol.

Maintainers should acknowledge privately, reproduce with simulated inputs, agree on a disclosure plan with the reporter and verify any fix against the smallest failing trace and the full suite.
