"""File I/O is confined to this module."""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Never

from .audit import Violation
from .diagnostics import explain
from .model import PacketError
from .runner import exercise
from .search import explore


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise PacketError(f"duplicate key {key!r}")
        result[key] = value
    return result


def _invalid(token: str) -> Never:
    raise PacketError(f"invalid JSON number {token}")


def read_packet(directory: Path) -> object:
    source = directory / "input.json"
    if source.is_symlink() or not source.is_file():
        raise PacketError("expected an ordinary input.json in the packet directory")
    return json.loads(
        source.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique, parse_constant=_invalid
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Replay one in-memory interruption scenario.")
    parser.add_argument("packet", nargs="?", type=Path, help="directory containing input.json")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--explain", action="store_true", help="include each decision and observation"
    )
    mode.add_argument(
        "--explore", metavar="DEPTH", type=int, help="check all histories through depth 1-6"
    )
    args = parser.parse_args(argv)
    try:
        code = 0
        if args.explore is not None:
            if args.packet is not None:
                parser.error("--explore takes a depth and no packet")
            output = explore(args.explore)
            code = int(output["failure"] is not None)
        else:
            if args.packet is None:
                parser.error("supply a packet directory or --explore DEPTH")
            report = exercise(read_packet(args.packet))
            report.assert_recovery_decisions()
            output = explain(report) if args.explain else report.result()
        data = json.dumps(output, allow_nan=False, sort_keys=True, ensure_ascii=False)
        sys.stdout.buffer.write((data + "\n").encode("utf-8"))
        return code
    except Violation as exc:
        print(f"recovery-kit: {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError, RecursionError) as exc:
        print(f"recovery-kit: {exc}", file=sys.stderr)
        return 2
