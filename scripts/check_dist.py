"""Verify the contents, clean installs, CLI and search profile of both archives."""

import argparse
import json
import os
import subprocess
import tarfile
import tempfile
import time
import tomllib
import venv
import zipfile
from email.parser import BytesHeaderParser
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
STEM = f"{PROJECT['name'].replace('-', '_')}-{PROJECT['version']}"
LEGAL_FILES = {"LICENSE", "NOTICE"}

EXPECTED_SEARCH = {
    "checked": 397870,
    "by_length": {
        "receipt": [3, 21, 147, 1029, 7203, 50421],
        "print": [4, 38, 360, 3404, 32140, 303100],
    },
    "decisions": {"retry_same": 20065, "done": 234693, "reconcile": 143112},
    "failure": None,
}


def check(condition, detail):
    if not condition:
        raise RuntimeError(detail)


def package_files():
    return {
        path.relative_to(ROOT).as_posix(): path.read_bytes()
        for path in (ROOT / "recovery_kit").iterdir()
        if path.suffix == ".py" or path.name == "py.typed"
    }


def check_metadata(data):
    headers = BytesHeaderParser().parsebytes(data)
    for field, value in (
        ("Name", PROJECT["name"]),
        ("Version", PROJECT["version"]),
        ("Author", "Echo-Scorpion"),
        ("License-Expression", "Apache-2.0"),
        ("Requires-Python", PROJECT["requires-python"]),
        ("Description-Content-Type", "text/markdown"),
    ):
        check(headers.get_all(field) == [value], f"unexpected {field} metadata")
    check(sorted(headers.get_all("License-File", [])) == sorted(LEGAL_FILES), "license list")
    urls = [f"{label}, {url}" for label, url in PROJECT["urls"].items()]
    check(sorted(headers.get_all("Project-URL", [])) == sorted(urls), "project URLs")
    check(
        headers.get_payload(decode=True) == (ROOT / "README.md").read_bytes(),
        "embedded README differs from the source",
    )


def check_contents(wheel, source):
    package = package_files()
    with zipfile.ZipFile(wheel) as archive:
        names = archive.namelist()
        check(len(names) == len(set(names)), "duplicate wheel member")
        info = f"{STEM}.dist-info"
        metadata = {
            f"{info}/METADATA",
            f"{info}/WHEEL",
            f"{info}/RECORD",
            f"{info}/entry_points.txt",
        }
        expected_files = dict(package)
        for name in LEGAL_FILES:
            expected_files[f"{info}/licenses/{name}"] = (ROOT / name).read_bytes()
        check(set(names) == set(expected_files) | metadata, "unexpected wheel contents")
        for name, data in expected_files.items():
            check(archive.read(name) == data, f"stale {name}")
        check_metadata(archive.read(f"{info}/METADATA"))
    expected = (
        {
            # Hatchling includes this development file automatically in the sdist.
            # Check it byte-for-byte too. Never accept a parent repository's file.
            ".gitignore",
            "README.md",
            "SPEC.md",
            "CONTRIBUTING.md",
            "SECURITY.md",
            "app.py",
            "demo.py",
            "verify.py",
            "pyproject.toml",
            "docs/guide.md",
            "docs/examples.md",
            "docs/verification.md",
            "docs/adoption.md",
            "docs/releasing.md",
        }
        | set(package)
        | LEGAL_FILES
    )
    for folder, suffix in (
        ("tests", "*.py"),
        ("examples", "input.json"),
        ("expected", "*.json"),
        ("scripts", "*.py"),
    ):
        expected.update(p.relative_to(ROOT).as_posix() for p in (ROOT / folder).rglob(suffix))
    found = set()
    with tarfile.open(source, "r:gz") as archive:
        for item in archive:
            path = PurePosixPath(item.name)
            check(
                path.parts and path.parts[0] == STEM and ".." not in path.parts,
                "invalid archive path",
            )
            if item.isdir():
                continue
            name = PurePosixPath(*path.parts[1:]).as_posix()
            check(item.isfile() and name not in found, f"unexpected member {name}")
            found.add(name)
            handle = archive.extractfile(item)
            check(handle is not None, f"missing contents of {name}")
            if name == "PKG-INFO":
                check_metadata(handle.read())
            else:
                check(name in expected, f"unexpected source member {name}")
                check(handle.read() == (ROOT / name).read_bytes(), f"stale {name}")
    check(found == expected | {"PKG-INFO"}, f"missing source files {sorted(expected - found)}")


def run(args, cwd, *, timeout=900):
    result = subprocess.run(args, cwd=cwd, capture_output=True, timeout=timeout)
    if result.returncode:
        details = (result.stdout + result.stderr).decode("utf-8", errors="replace")
        raise RuntimeError(f"exit {result.returncode} from {args[0]}\n{details[-4000:]}")
    return result.stdout.decode("utf-8")


def clean_install(archive, base, wheelhouse):
    env = base / "fresh environment"
    venv.EnvBuilder(with_pip=True).create(env)
    bin_dir = env / ("Scripts" if os.name == "nt" else "bin")
    python = bin_dir / ("python.exe" if os.name == "nt" else "python")
    entry = bin_dir / ("recovery-kit.exe" if os.name == "nt" else "recovery-kit")
    install = [
        python,
        "-I",
        "-m",
        "pip",
        "--isolated",
        "--disable-pip-version-check",
        "--no-cache-dir",
        "install",
        "--no-deps",
        "--no-input",
    ]
    if wheelhouse is not None:
        install.extend(["--no-index", "--find-links", wheelhouse])
    run([*install, archive], base)
    probe = run([python, "-I", ROOT / "scripts" / "installed_probe.py"], base)
    print(probe.strip().splitlines()[-1], flush=True)
    case = ROOT / "examples" / "05-sent-no-ack"
    result = run([python, "-I", "-m", "recovery_kit", case], base)
    check(result == run([entry, case], base), "installed console command and module differ")
    check(
        json.loads(result)
        == json.loads((ROOT / "expected" / "05-sent-no-ack.json").read_text(encoding="utf-8")),
        "unexpected installed result",
    )
    verify = run([python, "-I", ROOT / "verify.py", "--run", entry], base)
    count = len(list((ROOT / "examples").glob("*/input.json")))
    check(verify.count("PASS ") == count and count >= 12, verify)
    print(f"{archive.name} passed the library probe and {count} console cases", flush=True)
    if archive.suffix == ".whl":
        start = time.perf_counter()
        raw = run([python, "-I", "-m", "recovery_kit", "--explore", "6"], base, timeout=1800)
        check(json.loads(raw) == EXPECTED_SEARCH, f"unexpected search profile {raw}")
        print(
            f"Installed exhaustive search took {time.perf_counter() - start:.2f} seconds",
            flush=True,
        )
        print(raw.strip(), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument(
        "--wheelhouse", type=Path, help="Use local build dependencies for a fully offline install"
    )
    args = parser.parse_args()
    folder = args.dist.resolve()
    wheels = list(folder.glob("command_recovery_kit-*.whl"))
    sources = list(folder.glob("command_recovery_kit-*.tar.gz"))
    check(
        len(wheels) == len(sources) == 1, "build a single wheel and source archive before checking"
    )
    wheel, source = wheels[0], sources[0]
    check_contents(wheel, source)
    work = ROOT / "work"
    work.mkdir(exist_ok=True)
    wheelhouse = args.wheelhouse.resolve() if args.wheelhouse else None
    for archive in (source, wheel):
        with tempfile.TemporaryDirectory(prefix="install ", dir=work) as folder:
            clean_install(archive, Path(folder), wheelhouse)


if __name__ == "__main__":
    main()
