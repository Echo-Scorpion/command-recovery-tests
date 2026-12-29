"""Guard the legal files and package metadata before any distribution build."""

import hashlib
import tomllib
from pathlib import Path

import pytest

from scripts.check_dist import check_metadata

ROOT = Path(__file__).resolve().parents[1]
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]


def test_license_and_notice():
    # Exact text of https://www.apache.org/licenses/LICENSE-2.0.txt including the appendix.
    license_bytes = (ROOT / "LICENSE").read_bytes()
    assert hashlib.sha256(license_bytes).hexdigest() == (
        "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"
    )
    assert "Copyright 2026 Echo-Scorpion" in (ROOT / "NOTICE").read_text(encoding="utf-8")
    assert PROJECT["license"] == "Apache-2.0"
    assert sorted(PROJECT["license-files"]) == ["LICENSE", "NOTICE"]
    assert PROJECT["dependencies"] == []


@pytest.fixture
def headers():
    return [
        f"Name: {PROJECT['name']}",
        f"Version: {PROJECT['version']}",
        "Author: Echo-Scorpion",
        "Description-Content-Type: text/markdown",
        f"Requires-Python: {PROJECT['requires-python']}",
        "License-Expression: Apache-2.0",
        "License-File: LICENSE",
        "License-File: NOTICE",
        *(f"Project-URL: {label}, {url}" for label, url in PROJECT["urls"].items()),
    ]


def metadata(headers, description):
    return "\n".join(headers).encode() + b"\n\n" + description


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("License-Expression", "Apache-2.0"),
        ("License-File", "LICENSE"),
        ("License-File", "NOTICE"),
        ("Project-URL", f"Repository, {PROJECT['urls']['Repository']}"),
    ],
)
def test_missing_distribution_metadata_fails(headers, field, value):
    description = (ROOT / "README.md").read_bytes()
    check_metadata(metadata(headers, description))
    headers.remove(f"{field}: {value}")
    with pytest.raises(RuntimeError):
        check_metadata(metadata(headers, description))


@pytest.mark.parametrize("description", [b"", b"Stale description\n"])
def test_stale_embedded_description_fails(headers, description):
    with pytest.raises(RuntimeError, match="README"):
        check_metadata(metadata(headers, description))
