"""Keep the distributed examples, guide and hand-worked answers in sync."""

import json
import re
from pathlib import Path

import pytest

from tests.test_recovery import ROOT

DOCUMENTS = (
    "README.md",
    "SPEC.md",
    "CONTRIBUTING.md",
    "SECURITY.md",
    "docs/adoption.md",
    "docs/releasing.md",
    "docs/examples.md",
    "docs/guide.md",
    "docs/verification.md",
)


def markdown(path: Path) -> str:
    return path.read_text(encoding="utf-8")


@pytest.mark.parametrize("relative", DOCUMENTS)
def test_local_documentation_links(relative):
    source = ROOT / relative
    for target in re.findall(r"\]\(([^)]+)\)", markdown(source)):
        if target.startswith(("https://", "http://")):
            continue
        name, _, anchor = target.partition("#")
        path = (source.parent / name).resolve() if name else source
        assert path.is_relative_to(ROOT), target
        assert path.exists(), target
        if anchor:
            headings = re.findall("^#+ (.+)$", markdown(path), re.MULTILINE)
            assert anchor in {re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings}


def test_every_example_has_a_derivation_and_its_counts_match():
    contents = markdown(ROOT / "docs/examples.md")
    for folder in (ROOT / "examples").iterdir():
        name = folder.name
        expected = json.loads(markdown(ROOT / "expected" / f"{name}.json"))
        assert contents.count(f"(../examples/{name}/input.json)") == 1
        line = next(line for line in contents.splitlines() if f"/expected/{name}.json" in line)
        assert f"[{expected['effects']} / {expected['units']}]" in line
        assert f"`{expected['next_action']}`" in line


@pytest.mark.parametrize("relative", ["README.md", "docs/guide.md", "docs/verification.md"])
def test_source_examples_are_executable(relative):
    path = ROOT / relative
    blocks = re.findall(r"```python\n(.*?)\n```", markdown(path), re.DOTALL)
    assert blocks
    for index, code in enumerate(blocks):
        exec(compile(code, f"{path.name} example {index + 1}", "exec"), {})


def test_readme_reference_is_exact():
    body = markdown(ROOT / "README.md")
    samples = re.findall(r"```json\n(.*?)\n```", body, re.DOTALL)
    cases = ("01-lost-reply", "02-crash-before-commit")
    for sample, case in zip(samples, cases, strict=True):
        assert json.loads(sample) == json.loads(markdown(ROOT / "expected" / f"{case}.json"))
