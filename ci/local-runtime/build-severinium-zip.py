#!/usr/bin/env python3
"""Build severinium.zip, the harness release asset, reproducibly.

The zip holds `severinium/<path>` for every file tracked under ports/severinium
at a git revision (default HEAD), read from git, not from the working tree, so
stray outputs and uncommitted edits never ship. Entries are sorted, stored
uncompressed (no dependence on the local zlib), dated 1980-01-01 and carry only
the git file mode. The same tree therefore gives a byte-identical zip on any
machine, and its sha256 changes only when the content does.

    python3 ci/local-runtime/build-severinium-zip.py --out severinium.zip [--rev REV]

Prints the zip's sha256. Publishing it never needs a Servo build:

    gh release upload latest-severin-debian12-linux-release severinium.zip --clobber

(or run the manual "Publish severinium" workflow).
"""

from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
import zipfile
from pathlib import Path

SOURCE = "ports/severinium"
PREFIX = "severinium"
EPOCH = (1980, 1, 1, 0, 0, 0)


def git(repo: Path, *args: str) -> bytes:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True).stdout


def tracked(repo: Path, rev: str) -> list[tuple[str, int, str]]:
    """(path relative to SOURCE, git mode, blob id), sorted by path."""
    out = git(repo, "ls-tree", "-r", "-z", "--full-tree", rev, "--", SOURCE)
    entries = []
    for record in out.split(b"\0"):
        if not record:
            continue
        meta, path = record.decode("utf-8").split("\t", 1)
        mode, kind, blob = meta.split()
        if kind != "blob" or mode == "120000":
            raise SystemExit(f"{path}: only regular files can ship (mode {mode}, {kind})")
        entries.append((path[len(SOURCE) + 1 :], int(mode, 8), blob))
    if not entries:
        raise SystemExit(f"nothing tracked under {SOURCE} at {rev}")
    return sorted(entries)


def build(repo: Path, rev: str, out: Path) -> str:
    entries = tracked(repo, rev)
    temporary = out.with_name(out.name + ".tmp")
    with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_STORED) as archive:
        for relative, mode, blob in entries:
            info = zipfile.ZipInfo(f"{PREFIX}/{relative}", date_time=EPOCH)
            info.create_system = 3  # Unix, so the mode below is honoured
            info.external_attr = (0o100755 if mode & 0o111 else 0o100644) << 16
            info.compress_type = zipfile.ZIP_STORED
            archive.writestr(info, git(repo, "cat-file", "blob", blob))
    temporary.replace(out)
    dirty = git(repo, "status", "--porcelain", "--", SOURCE).decode().strip()
    if dirty and rev == "HEAD":
        print(f"note: uncommitted changes under {SOURCE} are not in the zip:\n{dirty}", file=sys.stderr)
    return hashlib.sha256(out.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, default=Path("severinium.zip"))
    parser.add_argument("--rev", default="HEAD", help="git revision to package (default HEAD)")
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    digest = build(args.repo, args.rev, args.out)
    print(f"{digest}  {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
