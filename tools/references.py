#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Fetch or verify the SR-18 firmware and documentation references."""

import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
DOWNLOADS = ROOT / "build/local/downloads"


def matches(path, entry):
    if not path.is_file() or path.stat().st_size != entry["bytes"]:
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == entry["sha256"]


def fetch(path, entry):
    limit = entry["bytes"] + 1
    if "archive" in entry:
        with zipfile.ZipFile(DOWNLOADS / entry["archive"]) as archive:
            with archive.open(path.name) as stream:
                data = stream.read(limit)
    else:
        with urllib.request.urlopen(entry["source"], timeout=30) as response:
            data = response.read(limit)

    if len(data) != entry["bytes"] or hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise ValueError("size or SHA-256 mismatch")

    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
        temporary = Path(output.name)
        try:
            output.write(data)
            output.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", action="store_true", help="Verify existing files offline")
    mode.add_argument("--fetch", action="store_true", help="Restore missing or mismatching files")
    args = parser.parse_args()

    entries = json.loads((ROOT / "doc/downloads.json").read_text(encoding="utf-8"))["files"]
    problems = []
    for entry in entries:
        path = DOWNLOADS / entry["file"]
        try:
            if matches(path, entry):
                continue
            if args.fetch:
                fetch(path, entry)
            else:
                problems.append(f"{path.name}: missing or mismatching file")
        except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
            problems.append(f"{path.name}: {error}")

    if problems:
        parser.exit(1, "\n".join(problems) + "\n")
    print(f"Verified {len(entries)} SR-18 reference files by size and SHA-256.")


if __name__ == "__main__":
    main()
