#!/usr/bin/env python3
"""Check the basic structure of one local, raw EDID backup without importing it."""

from pathlib import Path
import sys


BLOCK = 128
HEADER = bytes.fromhex("00 ff ff ff ff ff ff 00")


def check_backup(data):
    if len(data) < BLOCK or data[:8] != HEADER:
        raise ValueError("missing or invalid EDID base block")
    expected = (data[126] + 1) * BLOCK
    if len(data) != expected:
        raise ValueError(f"header declares {expected} bytes, file contains {len(data)}")
    for offset in range(0, expected, BLOCK):
        block = data[offset:offset + BLOCK]
        if offset and block in (bytes(BLOCK), b"\xff" * BLOCK):
            raise ValueError(f"blank extension at block {offset // BLOCK}")
        if sum(block) % 256:
            raise ValueError(f"checksum failed at block {offset // BLOCK}")


def main(args):
    if len(args) != 1 or args[0] in ("-h", "--help"):
        print("Usage: python analysis/check_backup.py BACKUP.bin")
        return 0 if len(args) == 1 else 2
    try:
        backup = Path(args[0])
        if not backup.is_file():
            raise OSError
        with backup.open("rb") as stream:
            # One count byte allows at most 255 extensions plus the base block.
            data = stream.read(256 * BLOCK + 1)
    except (OSError, ValueError):
        print("FAIL: cannot read the selected file.", file=sys.stderr)
        return 1
    try:
        if len(data) > 256 * BLOCK:
            raise ValueError("file exceeds the EDID block count limit")
        check_backup(data)
    except ValueError as error:
        print(f"FAIL: {error}. Check the export before relying on it.", file=sys.stderr)
        return 1
    print(f"PASS: basic EDID structure ({len(data)} bytes, {len(data) // BLOCK} blocks).")
    print("This does not verify device compatibility or successful recovery.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
