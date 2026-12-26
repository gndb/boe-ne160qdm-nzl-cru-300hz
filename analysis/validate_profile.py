#!/usr/bin/env python3
"""Validate the 2026-11-05 published snapshot with the Python standard library.

This script only reads project files. It never queries or changes Windows,
restarts a driver, accesses the network, or verifies physical frame delivery.
JSON and SHA-256 checks establish internal consistency, not authenticity.
"""

import argparse
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import sys


EDID_HEADER = bytes.fromhex("00 ff ff ff ff ff ff 00")
AXIS_FIELDS = (
    "active", "front_porch", "sync_width", "back_porch", "blanking", "total"
)
RATE_TOLERANCE = Decimal("0.0005")  # Allow a refresh rate rounded to 0.001 Hz.
CLOCK_LIMIT_MHZ = Decimal("1304")  # User-reported trial threshold, not a proven hardware limit.
CAPTURED_AT_UTC = "2026-11-05T19:39:38.0594870Z"
CHECKSUM_PATH = "outputs/SHA256SUMS.txt"
SNAPSHOT_ARTIFACTS = {
    "current_edid": {
        "path": "outputs/BOE0D55-current-300Hz-1298.880MHz.bin", "bytes": 512,
        "sha256": "cc0687f0ba659de2b71005326740e95b7132b3b95acb700757342c3948a55d9d",
    },
    "native_reference_edid": {
        "path": "inputs/BOE0D55-native-reference-384.bin", "bytes": 384,
        "sha256": "900c2019eb1346195bd53363de73fb1473f77dc577e149a9367475d3c7648a8e",
    },
}
SNAPSHOT_HARDWARE = {
    "system": "THUNDEROBOT R16",
    "cpu": "13th Gen Intel(R) Core(TM) i9-13900HX",
    "integrated_gpu": "Intel(R) UHD Graphics",
    "discrete_gpu": "NVIDIA GeForce RTX 5080 Laptop GPU",
    "panel": "BOE NE160QDM-NZL", "panel_id": "BOE0D55",
    "intel_driver": "32.0.101.7092",
}
SNAPSHOT_VALIDATION = {
    "windows_mode_readback_verified": True,
    "edid_block_checksums_verified": True,
    "user_report": "User reports the current 300Hz configuration appears improved and usable.",
    "independent_physical_frame_skip_test_completed": False,
    "long_duration_stability_test_completed": False,
    "cold_boot_and_sleep_wake_validation_completed": False,
    "pixel_clock_threshold_mhz_user_reported": 1304,
    "exact_hardware_pixel_clock_limit_verified": False,
    "desktop_bpp_is_not_link_color_depth": True,
    "settings_changed_by_this_capture": False,
}
SNAPSHOT_PROVENANCE = {
    "current_edid": "Read-only concatenation of the active panel EDID_OVERRIDE numeric blocks; "
                    "includes the currently saved 240/280/290/300Hz timing entries.",
    "native_reference_edid": "Historical full EDID cache of the same panel, recovered earlier; "
                             "not a fresh physical-panel read and not restore-tested.",
    "scope": "A snapshot from one machine; not a manufacturer-certified or universal profile.",
}


class ValidationError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise ValidationError(message)


def object_with(value, keys, label):
    require(isinstance(value, dict), f"{label}: expected an object")
    for key in keys:
        require(key in value, f"{label}: missing {key}")
    return value


def exact_object(value, keys, label):
    object_with(value, keys, label)
    require(set(value) == set(keys), f"{label}: unexpected fields")
    return value


def snapshot_fields(value, expected, label):
    """Protect the recorded evidence boundaries, including strict Boolean types."""
    exact_object(value, expected, label)
    for key, expected_value in expected.items():
        actual = value[key]
        require(type(actual) is type(expected_value) and actual == expected_value,
                f"{label}.{key}: differs from the published snapshot")
    return value


def integer(value, label, minimum=0):
    require(type(value) is int and value >= minimum,
            f"{label}: expected an integer >= {minimum}")
    return value


def number(value, label, positive=True):
    require(not isinstance(value, bool) and isinstance(value, (int, Decimal)),
            f"{label}: expected a JSON number")
    result = Decimal(value)
    require(result.is_finite(), f"{label}: number must be finite")
    require(not positive or result > 0, f"{label}: number must be positive")
    return result


def project_file(root, value, label):
    require(isinstance(value, str) and value.strip(), f"{label}: empty path")
    normalized = value.replace("\\", "/")
    relative = PurePosixPath(normalized)
    require(not relative.is_absolute() and not PureWindowsPath(value).drive,
            f"{label}: use a project-relative path")
    require(".." not in relative.parts and ":" not in normalized and "\x00" not in value,
            f"{label}: unsafe path")
    resolved = root.joinpath(*relative.parts).resolve(strict=True)
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ValidationError(f"{label}: path escapes the project") from exc
    require(resolved.is_file(), f"{label}: not a file")
    return resolved


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"JSON: duplicate key {key}")
        result[key] = value
    return result


def reject_constant(value):
    raise ValidationError(f"JSON: non-finite number {value}")


def validate_timing(profile, label):
    exact_object(profile, ("width", "height", "refresh_hz", "pixel_clock_mhz",
                           "horizontal", "vertical"), label)
    width = integer(profile["width"], f"{label}.width", 1)
    height = integer(profile["height"], f"{label}.height", 1)
    rate = number(profile["refresh_hz"], f"{label}.refresh_hz")
    clock = number(profile["pixel_clock_mhz"], f"{label}.pixel_clock_mhz")
    require(clock <= CLOCK_LIMIT_MHZ, f"{label}: exceeds the 1304 MHz trial threshold")
    require(clock * 1000 == (clock * 1000).to_integral_value(),
            f"{label}: Type VII clock must have 0.001 MHz granularity")
    for name, active in (("horizontal", width), ("vertical", height)):
        axis = exact_object(profile[name], AXIS_FIELDS + ("polarity",), f"{label}.{name}")
        for field in AXIS_FIELDS:
            integer(axis[field], f"{label}.{name}.{field}")
        require(axis["active"] == active, f"{label}.{name}: active size disagrees")
        require(axis["sync_width"] > 0, f"{label}.{name}: sync width must be positive")
        require(axis["blanking"] == sum(axis[k] for k in
                ("front_porch", "sync_width", "back_porch")),
                f"{label}.{name}: blanking does not equal the three timing intervals")
        require(axis["total"] == active + axis["blanking"],
                f"{label}.{name}: total does not equal active + blanking")
        require(axis["polarity"] in ("+", "-"), f"{label}.{name}: invalid polarity")
    calculated_rate = clock * 1_000_000 / (
        profile["horizontal"]["total"] * profile["vertical"]["total"])
    require(abs(calculated_rate - rate) <= RATE_TOLERANCE,
            f"{label}: clock / totals disagrees with refresh_hz")


def decode_type_vii(data, label):
    """DisplayID 2.x Type VII: 20 bytes, clock-minus-one in kHz.

    Active, blanking, sync offset and sync width are stored minus one.
    Sync-offset bit 15 is polarity, not part of the offset. Back porch is
    derived from blanking minus front porch and sync width; zero is valid.
    """
    require(len(data) == 20, f"{label}: invalid Type VII descriptor size")
    require(not data[3] & 0x10, f"{label}: interlaced timing is outside this snapshot")
    clock_khz = int.from_bytes(data[0:3], "little") + 1

    def axis(start):
        active = int.from_bytes(data[start:start + 2], "little") + 1
        blank = int.from_bytes(data[start + 2:start + 4], "little") + 1
        offset = int.from_bytes(data[start + 4:start + 6], "little")
        front = (offset & 0x7fff) + 1
        sync = int.from_bytes(data[start + 6:start + 8], "little") + 1
        require(blank >= front + sync, f"{label}: negative back porch")
        return {
            "active": active, "front_porch": front, "sync_width": sync,
            "back_porch": blank - front - sync, "blanking": blank,
            "total": active + blank, "polarity": "+" if offset & 0x8000 else "-",
        }

    horizontal, vertical = axis(4), axis(12)
    return {
        "width": horizontal["active"], "height": vertical["active"],
        "pixel_clock_mhz": Decimal(clock_khz) / 1000,
        "refresh_hz": Decimal(clock_khz) * 1000 / (horizontal["total"] * vertical["total"]),
        "horizontal": horizontal, "vertical": vertical,
    }


def inspect_edid(data, panel_id, label):
    require(len(data) >= 128 and len(data) % 128 == 0, f"{label}: invalid EDID size")
    require(data[:8] == EDID_HEADER, f"{label}: invalid base EDID header")
    require(data[126] + 1 == len(data) // 128,
            f"{label}: extension count does not match the complete file")
    require(data[12:16] == b"\x00" * 4, f"{label}: numeric monitor serial is not zero")
    manufacturer = int.from_bytes(data[8:10], "big")
    identity = "".join(chr(((manufacturer >> shift) & 31) + 64) for shift in (10, 5, 0))
    identity += f"{int.from_bytes(data[10:12], 'little'):04X}"
    require(identity == panel_id, f"{label}: panel ID does not match the manifest")
    for offset in range(54, 126, 18):
        descriptor = data[offset:offset + 18]
        require(not (descriptor[:3] == b"\x00" * 3 and descriptor[3] == 0xff),
                f"{label}: monitor serial descriptor is present")
    timings = []
    for index in range(len(data) // 128):
        block = data[index * 128:(index + 1) * 128]
        require(sum(block) % 256 == 0, f"{label}: block {index} checksum failed")
        if index == 0 or block[0] != 0x70:
            continue
        end = 5 + block[2]
        require(end < 127, f"{label}: invalid DisplayID payload length")
        require(sum(block[1:end + 1]) % 256 == 0,
                f"{label}: DisplayID block {index} internal checksum failed")
        position = 5
        while position < end:
            if not any(block[position:end]):
                break
            require(position + 3 <= end, f"{label}: truncated DisplayID data header")
            tag, revision, length = block[position:position + 3]
            position += 3
            require(position + length <= end, f"{label}: truncated DisplayID data block")
            payload = block[position:position + length]
            if block[1] >> 4 == 2:
                require(tag != 0x20, f"{label}: DisplayID product/serial identification is present")
                if tag == 0x22:
                    require(length > 0 and length % 20 == 0,
                            f"{label}: invalid Type VII timing block length")
                    for start in range(0, length, 20):
                        timings.append(decode_type_vii(payload[start:start + 20], label))
            position += length
    require(timings, f"{label}: no DisplayID 2.x Type VII timings found")
    return timings


def matches(left, right):
    return (left["width"] == right["width"] and left["height"] == right["height"]
            and Decimal(left["pixel_clock_mhz"]) == Decimal(right["pixel_clock_mhz"])
            and abs(Decimal(left["refresh_hz"]) - Decimal(right["refresh_hz"])) <= RATE_TOLERANCE
            and left["horizontal"] == right["horizontal"]
            and left["vertical"] == right["vertical"])


def snapshot_timing(clock_mhz, horizontal=(48, 32, 80), vertical=(6, 6, 88), polarity="--"):
    """Build independent expected values; do not infer them from the supplied JSON."""
    def axis(active, intervals, sign):
        front, sync, back = intervals
        blanking = front + sync + back
        return dict(active=active, front_porch=front, sync_width=sync, back_porch=back,
                    blanking=blanking, total=active + blanking, polarity=sign)
    h = axis(2560, horizontal, polarity[0])
    v = axis(1600, vertical, polarity[1])
    clock = Decimal(clock_mhz)
    return dict(width=2560, height=1600, pixel_clock_mhz=clock,
                refresh_hz=clock * 1_000_000 / (h["total"] * v["total"]),
                horizontal=h, vertical=v)


SNAPSHOT_CURRENT = snapshot_timing("1298.880", (48, 32, 0), (6, 6, 28))
SNAPSHOT_PRESERVED = (
    snapshot_timing("1294.720"),
    snapshot_timing("1109.760"),
    snapshot_timing("1300.000", vertical=(3, 6, 37), polarity="+-"),
)
SNAPSHOT_NATIVE = (snapshot_timing("1387.200"), snapshot_timing("1109.760"))


def require_modes(actual, expected, label):
    """Every expected timing must occur exactly once, without extra modes."""
    require(len(actual) == len(expected), f"{label}: wrong number of timing entries")
    for timing in expected:
        require(sum(matches(timing, candidate) for candidate in actual) == 1,
                f"{label}: missing, changed or duplicate snapshot timing")


def validate_checksum_manifest(root, hashes):
    path = project_file(root, CHECKSUM_PATH, "checksum manifest")
    lines = path.read_text(encoding="utf-8").splitlines()
    require(len(lines) == 2, "SHA256SUMS: expected exactly two entries without blank lines")
    expected = {artifact["path"]: hashes[name]
                for name, artifact in SNAPSHOT_ARTIFACTS.items()}
    found = {}
    for line in lines:
        entry = re.fullmatch(r"([0-9a-fA-F]{64})  ([^\s]+)", line)
        require(entry is not None, "SHA256SUMS: expected SHA-256, two spaces and a relative path")
        digest, relative = entry.groups()
        require(relative in expected, "SHA256SUMS: unexpected or noncanonical project-relative path")
        require(relative not in found, "SHA256SUMS: duplicate path")
        require(digest.lower() == expected[relative], f"SHA256SUMS: hash mismatch for {relative}")
        found[relative] = digest.lower()
    require(set(found) == set(expected), "SHA256SUMS: missing artifact")


def validate(root, manifest_path):
    with manifest_path.open(encoding="utf-8-sig") as handle:
        manifest = json.load(handle, parse_float=Decimal, parse_constant=reject_constant,
                             object_pairs_hook=unique_object)
    exact_object(manifest, ("schema_version", "captured_at_utc", "hardware", "windows_active_mode",
                           "current_profile", "preserved_profiles", "artifacts", "validation",
                           "provenance"), "manifest")
    require(type(manifest["schema_version"]) is int and manifest["schema_version"] == 1,
            "manifest: unsupported schema version")
    timestamp = manifest["captured_at_utc"]
    require(isinstance(timestamp, str), "captured_at_utc: expected an ISO UTC timestamp")
    captured = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    require(captured.tzinfo is not None and captured.utcoffset() == timedelta(0),
            "captured_at_utc: timestamp must include UTC")
    require(timestamp == CAPTURED_AT_UTC, "captured_at_utc: differs from the published snapshot")
    hardware = snapshot_fields(manifest["hardware"], SNAPSHOT_HARDWARE, "hardware")
    current = manifest["current_profile"]
    validate_timing(current, "current_profile")
    require((current["width"], current["height"]) == (2560, 1600), "current_profile: wrong resolution")
    require(number(current["refresh_hz"], "current refresh") == 300, "current_profile: not 300 Hz")
    require_modes([current], [SNAPSHOT_CURRENT], "current_profile")
    preserved = manifest["preserved_profiles"]
    require(isinstance(preserved, list) and preserved, "preserved_profiles: expected nonempty array")
    profiles = [current]
    for index, profile in enumerate(preserved):
        validate_timing(profile, f"preserved_profiles[{index}]")
        require((profile["width"], profile["height"]) == (2560, 1600),
                f"preserved_profiles[{index}]: wrong native resolution")
        require(not any(matches(profile, existing) for existing in profiles),
                f"preserved_profiles[{index}]: duplicate timing")
        profiles.append(profile)
    require_modes(preserved, SNAPSHOT_PRESERVED, "preserved_profiles")
    mode = exact_object(manifest["windows_active_mode"], ("gpu", "width", "height", "refresh_hz", "bpp"),
                        "windows_active_mode")
    require(mode["gpu"] == SNAPSHOT_HARDWARE["integrated_gpu"], "saved Windows mode is not Intel UHD")
    require(integer(mode["width"], "saved mode width", 1) == 2560
            and integer(mode["height"], "saved mode height", 1) == 1600
            and number(mode["refresh_hz"], "saved mode refresh") == 300,
            "saved Windows mode is not 2560x1600 at 300 Hz")
    require(integer(mode["bpp"], "saved mode bpp", 1) == 32, "saved desktop mode is not 32 bpp")
    snapshot_fields(manifest["validation"], SNAPSHOT_VALIDATION, "validation")
    snapshot_fields(manifest["provenance"], SNAPSHOT_PROVENANCE, "provenance")
    artifacts = exact_object(manifest["artifacts"], SNAPSHOT_ARTIFACTS, "artifacts")
    hashes = {}
    decoded = {}
    paths = []
    for name in ("current_edid", "native_reference_edid"):
        artifact = snapshot_fields(artifacts[name], SNAPSHOT_ARTIFACTS[name], name)
        path = project_file(root, artifact["path"], f"{name}.path")
        paths.append(path)
        data = path.read_bytes()
        require(len(data) == integer(artifact["bytes"], f"{name}.bytes", 128),
                f"{name}: byte length does not match manifest")
        expected_hash = artifact["sha256"]
        require(isinstance(expected_hash, str) and re.fullmatch(r"[0-9a-fA-F]{64}", expected_hash),
                f"{name}: invalid SHA-256 string")
        digest = hashlib.sha256(data).hexdigest()
        require(digest == expected_hash.lower(), f"{name}: SHA-256 mismatch")
        hashes[name] = digest
        decoded[name] = inspect_edid(data, hardware["panel_id"], name)
    require(len(set(paths)) == 2 and len(set(hashes.values())) == 2,
            "artifacts: experimental and native reference EDIDs must be different files and data")
    require_modes(decoded["current_edid"], profiles, "current_edid")
    # The historical native 300 Hz timing exceeds the experimental trial threshold.
    # It is checked against its own expected timing, not the 1304 MHz trial limit.
    require_modes(decoded["native_reference_edid"], SNAPSHOT_NATIVE, "native_reference_edid")
    validate_checksum_manifest(root, hashes)
    return current, preserved, hashes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", default="outputs/profile.json", help="project-relative manifest path")
    args = parser.parse_args()
    try:
        root = Path(__file__).resolve().parent.parent
        manifest_path = project_file(root, args.profile, "manifest path")
        current, preserved, hashes = validate(root, manifest_path)
    except (ValidationError, OSError, ValueError, InvalidOperation) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    horizontal, vertical = current["horizontal"], current["vertical"]
    print("PASS: published snapshot, SHA256SUMS, timing, privacy and EDID checksum consistency")
    print(f"Saved profile: 2560x1600 @ {Decimal(current['refresh_hz']):.3f} Hz; "
          f"{Decimal(current['pixel_clock_mhz']):.3f} MHz; "
          f"H {horizontal['front_porch']}/{horizontal['sync_width']}/{horizontal['back_porch']} "
          f"total {horizontal['total']} {horizontal['polarity']}; "
          f"V {vertical['front_porch']}/{vertical['sync_width']}/{vertical['back_porch']} "
          f"total {vertical['total']} {vertical['polarity']}")
    print("Preserved Hz: " + ", ".join(f"{Decimal(p['refresh_hz']):.3f}" for p in preserved))
    for name, digest in hashes.items():
        print(f"SHA256 {name}: {digest}")
    print("Saved Windows readback checked; live display and physical frame delivery were not tested.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
