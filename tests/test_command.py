"""In-process checks of argument handling in addition to the fresh-process tests."""

import json
import runpy
import sys

import pytest

from recovery_kit import cli
from tests.test_recovery import ROOT


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["--explore", "1", "a"],
        ["--explore", "4", "--explain"],
        ["--unknown"],
    ],
)
def test_bad_arguments_exit_on_stderr(args, capsys):
    with pytest.raises(SystemExit) as info:
        cli.main(args)
    assert info.value.code == 2
    captured = capsys.readouterr()
    assert not captured.out and "usage" in captured.err


@pytest.mark.parametrize("args", [["--explore", "0"], ["--explore", "7"], ["no-such-case"]])
def test_out_of_profile(args, capsys):
    assert cli.main(args) == 2
    captured = capsys.readouterr()
    assert not captured.out and "recovery-kit" in captured.err


@pytest.mark.parametrize(
    "body", [b'{"key":1,"key":2}', b'{"key":NaN}', b'{"key":Infinity}', b'{"bad":']
)
def test_reject_nonstandard_or_incomplete_input(tmp_path, body, capsys):
    (tmp_path / "input.json").write_bytes(body)
    assert cli.main([str(tmp_path)]) == 2
    output = capsys.readouterr()
    assert not output.out and output.err


def test_explain_a_valid_bom_encoded_packet(tmp_path, capsys):
    fixture = ROOT / "examples" / "05-sent-no-ack" / "input.json"
    (tmp_path / "input.json").write_bytes(b"\xef\xbb\xbf" + fixture.read_bytes())
    assert cli.main(["--explain", str(tmp_path)]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["next_action"] == "reconcile"


def test_module_entrypoint_and_depth_one(capsys, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["recovery_kit", "--explore", "1"])
    with pytest.raises(SystemExit) as info:
        runpy.run_module("recovery_kit", run_name="__main__")
    assert info.value.code == 0
    assert json.loads(capsys.readouterr().out)["checked"] == 7


def test_cli_detects_a_model_failure_without_emitting_a_success(monkeypatch, capsys):
    from recovery_kit import exercise
    from tests.faults import DoubleReceipt

    monkeypatch.setattr(
        cli, "exercise", lambda packet: exercise(packet, adapter_factory=DoubleReceipt)
    )
    assert cli.main([str(ROOT / "examples" / "01-lost-reply")]) == 1
    output = capsys.readouterr()
    assert not output.out and "duplicate_effect" in output.err
