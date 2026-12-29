import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def invoke(directory, *options):
    return subprocess.run(
        [sys.executable, str(ROOT / "app.py"), *options, str(directory)],
        capture_output=True,
        cwd=directory.parent,
        timeout=15,
    )


def test_directory_is_opaque_and_unchanged(tmp_path):
    packet = tmp_path / "test packet Ω"
    packet.mkdir()
    source = ROOT / "examples" / "05-sent-no-ack" / "input.json"
    original = source.read_bytes().replace(b"TX-0007", "特殊-ü".encode())
    (packet / "input.json").write_bytes(original)
    result = invoke(packet)
    assert result.returncode == 0, result.stderr
    assert result.stderr == b""
    assert json.loads(result.stdout.decode("utf-8")) == {
        "effects": 1,
        "units": 5,
        "next_action": "reconcile",
        "outcomes": ["uncertain", "restored", "blocked"],
        "state": "uncertain",
    }
    assert {f.name: f.read_bytes() for f in packet.iterdir()} == {"input.json": original}
    assert invoke(packet).stdout == result.stdout


@pytest.mark.parametrize(
    "raw",
    [
        b"{}",
        b'["attempt"]',
        b"\xff",
        b'{"a":1,"a":2}',
        b'{"a":NaN}',
        b'{"a":Infinity}',
        b"",
        b'{"adapter":"print","intent":"i","actions":[["attempt",true,"none"]]}',
        b'{"adapter":"receipt","intent":"i","actions":[["attempt",2,"after_send"]]}',
    ],
)
def test_structural_errors_have_no_stdout(tmp_path, raw):
    (tmp_path / "input.json").write_bytes(raw)
    result = invoke(tmp_path)
    assert result.returncode != 0
    assert result.stdout == b""
    assert result.stderr and b"Traceback" not in result.stderr
    assert (tmp_path / "input.json").read_bytes() == raw


def test_explanation_separates_evidence_from_observer():
    result = invoke(ROOT / "examples" / "05-sent-no-ack", "--explain")
    assert result.returncode == 0
    details = json.loads(result.stdout)
    assert details["result"]["next_action"] == "reconcile"
    assert details["metrics"]["actions_to_recovery"] is None
    assert details["steps"][0]["observer"] == ["print"]
    assert "effect" not in details["steps"][1]["journal"]
    assert "proof" in details["steps"][-1]["why"]


def test_command_line_explorer():
    result = subprocess.run(
        [sys.executable, "-m", "recovery_kit", "--explore", "2"],
        capture_output=True,
        cwd=ROOT,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["checked"] == 66
