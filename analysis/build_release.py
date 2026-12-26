#!/usr/bin/env python3
"""Prepare the two standalone BIN downloads and their flat SHA-256 list."""

import argparse
import hashlib
from pathlib import Path

from validate_profile import SNAPSHOT_ARTIFACTS, validate


def build(destination):
    root = Path(__file__).resolve().parent.parent
    _, _, hashes = validate(root, root / "outputs/profile.json")
    files = {}
    rows = []
    for key, artifact in SNAPSHOT_ARTIFACTS.items():
        source = root / artifact["path"]
        data = source.read_bytes()
        if hashlib.sha256(data).hexdigest() != hashes[key]:
            raise ValueError(f"{source.name} changed after validation")
        files[source.name] = data
        rows.append(f"{hashes[key]}  {source.name}\n")

    # GitHub serves release files side by side, without inputs/ or outputs/.
    files["SHA256SUMS.txt"] = "".join(rows).encode("ascii")
    destination.mkdir(parents=True, exist_ok=False)
    for name, data in files.items():
        with (destination / name).open("xb") as stream:
            stream.write(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="new folder for standalone assets")
    args = parser.parse_args()
    try:
        build(args.destination)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Cannot prepare release: {error}\n")
    print("Prepared two BINs and SHA256SUMS.txt. No files uploaded.")
