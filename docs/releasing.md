# Preparing a distribution

The package name is `command-recovery-kit`, the import is `recovery_kit` and the console command is `recovery-kit`. A local build creates a candidate only. No workflow uploads packages, creates releases or signs tags.

## Check a clean revision

1. Choose a reviewed commit and record `git rev-parse HEAD` and `git status --short`. Start in a fresh checkout with an empty output directory. Review every tracked path, commit author, fixture, dependency and notice. Check for private data, generated files and machine-specific settings.
2. Check the version in [pyproject.toml](../pyproject.toml), example commands and change summary. Record any contract changes. Confirm that [LICENSE](../LICENSE) and [NOTICE](../NOTICE) are current and that any additional terms are preserved.
3. Use a fresh environment on each supported Python and operating system. Run the [full verification sequence](verification.md#reproduce-the-checks). Confirm that Hypothesis ran, the canonical examples match their answers and all reduced failures reproduce. Record skipped checks separately.

## Rebuild and inspect

From the tested source root with development dependencies installed, run the last two verification commands once per empty output directory. The build frontend creates a source archive, then builds a wheel from that archive.

```console
python -m build --no-isolation
python scripts/check_dist.py
python -m zipfile -l dist/command_recovery_kit-0.1.0-py3-none-any.whl
python -m tarfile -l dist/command_recovery_kit-0.1.0.tar.gz
python -c "import hashlib, pathlib; print(*[(f.name, hashlib.sha256(f.read_bytes()).hexdigest()) for f in sorted(pathlib.Path('dist').glob('command_recovery_kit-*'))], sep='\n')"
```

Use the filenames for the chosen version. Record the interpreter, platform, build tools, dependency versions and both digests. For a second build use `python -m build --no-isolation --outdir work/rebuilt` followed by `python scripts/check_dist.py --dist work/rebuilt`. Compare the file lists, contents and digests using the same toolchain. Investigate unexplained differences before sharing either build. The [offline option](verification.md#reproduce-the-checks) uses a local wheel directory for build dependencies.

The wheel must contain only the typed library and standard metadata, including the two license files. The source archive adds the test suite, worked fixtures, scripts and guides. Reject unexpected paths, extra code, missing notices, a changed dependency contract or stale example answers. Test installation in clean environments from both files. Keep the previous verified artifacts until the next candidate passes.

## Decision and recovery

Stop if the checked revision changes, ownership is unclear, security reporting is unavailable or any required check fails. Correct the issue on a new revision and rerun the affected checks. An installed candidate can be removed from its disposable environment or replaced with the previous verified wheel. The simulator requires no storage migration.

Repository visibility, a tag, a hosted release and registry publication each require an explicit maintainer decision. Verify exact artifact hashes, access controls, the confidential reporting route and release notes before any distribution. This procedure ends with local archives.

## Sources and third-party terms

The examples and expected answers are fictional project fixtures. The wheel has no third-party runtime dependency. The library uses the Python standard library. No interpreter, third-party dataset or external implementation is bundled.

The development extras in [pyproject.toml](../pyproject.toml) install tools separately. The versions used for the recorded checks list MIT for build, Hatchling, pytest, mypy and Ruff, MPL-2.0 for Hypothesis, and Apache-2.0 for coverage.py. CI fetches GitHub's [checkout](https://github.com/actions/checkout) and [setup-python](https://github.com/actions/setup-python) actions at pinned revisions. These tools retain their own licenses. Check the metadata and license files of the selected versions, including transitive dependencies, before redistributing any tooling.
