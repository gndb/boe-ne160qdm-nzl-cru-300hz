"""Read-only regression checks for the one published EDID snapshot.

Fixtures are read from the repository; all mutations exist only in memory.
Run from the project root: python -B -m unittest discover -s analysis
"""

import copy
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import validate_profile as validator


class SnapshotValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(__file__).resolve().parent.parent
        cls.manifest_path = cls.root / "outputs/profile.json"
        cls.checksum_path = cls.root / "outputs/SHA256SUMS.txt"
        paths = [cls.manifest_path, cls.checksum_path]
        paths.extend(cls.root / entry["path"]
                     for entry in validator.SNAPSHOT_ARTIFACTS.values())
        cls.original_files = {path: path.read_bytes() for path in paths}
        cls.original_manifest = json.loads(cls.original_files[cls.manifest_path])

    def setUp(self):
        self.files = dict(self.original_files)
        self.manifest = copy.deepcopy(self.original_manifest)
        self.raw_manifest = None

    def validate(self):
        files = dict(self.files)
        files[self.manifest_path] = (
            self.raw_manifest if self.raw_manifest is not None else json.dumps(self.manifest)
        ).encode("utf-8")

        def open_fixture(path, mode="r", *args, **kwargs):
            resolved = path.resolve()
            if resolved not in files:
                raise FileNotFoundError(f"No in-memory fixture: {resolved}")
            data = files[resolved]
            if "b" in mode:
                return io.BytesIO(data)
            return io.StringIO(data.decode(kwargs.get("encoding") or "utf-8"))

        # Path resolution still checks the real project boundary. Only reads of
        # these four existing fixture files are replaced; no file is created.
        with patch.object(Path, "open", open_fixture):
            return validator.validate(self.root, self.manifest_path)

    def reject(self, message):
        with self.assertRaisesRegex(validator.ValidationError, message):
            self.validate()

    def checksum_lines(self):
        return self.files[self.checksum_path].decode("utf-8").splitlines()

    def set_checksum_lines(self, lines):
        self.files[self.checksum_path] = ("\n".join(lines) + "\n").encode("utf-8")

    def test_published_snapshot_passes_without_modifying_fixtures(self):
        current, preserved, hashes = self.validate()
        self.assertEqual(current["horizontal"]["front_porch"], 48)
        self.assertEqual(current["horizontal"]["back_porch"], 0)
        self.assertEqual(len(preserved), 3)
        self.assertNotEqual(hashes["current_edid"], hashes["native_reference_edid"])
        self.assertEqual(self.files, self.original_files)

    def test_checksum_entry_order_is_not_significant(self):
        self.set_checksum_lines(list(reversed(self.checksum_lines())))
        self.validate()

    def test_missing_checksum_file_fails(self):
        del self.files[self.checksum_path]
        with self.assertRaises(FileNotFoundError):
            self.validate()

    def test_wrong_checksum_fails(self):
        lines = self.checksum_lines()
        lines[0] = "0" * 64 + lines[0][64:]
        self.set_checksum_lines(lines)
        self.reject("SHA256SUMS: hash mismatch")

    def test_missing_extra_or_duplicate_checksum_entries_fail(self):
        original = self.checksum_lines()
        for lines in (original[:1], original + original[:1],
                      [original[0], original[0]], original + [""]):
            with self.subTest(lines=lines):
                self.set_checksum_lines(lines)
                self.reject("SHA256SUMS")

    def test_checksum_paths_must_be_the_two_canonical_relative_paths(self):
        original = self.checksum_lines()
        path = original[0][66:]
        for wrong in ("../" + path, "/" + path, "C:/" + path,
                      "./" + path, path.replace("/", "\\"), "outputs/other.bin"):
            with self.subTest(path=wrong):
                self.set_checksum_lines([original[0][:66] + wrong, original[1]])
                self.reject("SHA256SUMS")

    def test_malformed_checksum_syntax_fails(self):
        original = self.checksum_lines()
        for line in (original[0].replace("  ", " ", 1),
                     "g" + original[0][1:], " " + original[0], original[0] + " "):
            with self.subTest(line=line):
                self.set_checksum_lines([line, original[1]])
                self.reject("SHA256SUMS")

    def test_native_reference_cannot_alias_the_experimental_artifact(self):
        self.manifest["artifacts"]["native_reference_edid"] = copy.deepcopy(
            self.manifest["artifacts"]["current_edid"])
        self.reject("native_reference_edid.path")

    def test_published_artifact_path_length_and_hash_cannot_be_relabelled(self):
        for field, value in (("path", "inputs/../outputs/profile.json"),
                             ("bytes", 384), ("sha256", "0" * 64)):
            with self.subTest(field=field):
                self.manifest = copy.deepcopy(self.original_manifest)
                self.manifest["artifacts"]["current_edid"][field] = value
                self.reject("current_edid." + field)

    def test_changed_binary_cannot_pass_using_the_original_manifest(self):
        path = self.root / validator.SNAPSHOT_ARTIFACTS["current_edid"]["path"]
        data = bytearray(self.files[path])
        data[-1] ^= 1
        self.files[path] = bytes(data)
        self.reject("SHA-256 mismatch")

    def test_self_consistent_but_unpublished_current_porches_fail(self):
        # Same active size, totals, clock and Hz; this was a proposed timing,
        # not the actual saved 48/32/0 configuration.
        horizontal = self.manifest["current_profile"]["horizontal"]
        horizontal["front_porch"] = 8
        horizontal["back_porch"] = 40
        self.reject("current_profile: missing, changed or duplicate")

    def test_self_consistent_but_unpublished_preserved_rate_fails(self):
        profile = self.manifest["preserved_profiles"][0]
        profile["refresh_hz"] = 275
        profile["pixel_clock_mhz"] = 1271.6
        self.reject("preserved_profiles: missing, changed or duplicate")

    def test_duplicate_preserved_profile_fails(self):
        self.manifest["preserved_profiles"][1] = copy.deepcopy(
            self.manifest["preserved_profiles"][0])
        self.reject("duplicate timing")

    def test_current_binary_cannot_contain_duplicate_or_missing_modes(self):
        expected = [validator.SNAPSHOT_CURRENT, *validator.SNAPSHOT_PRESERVED]
        duplicate = copy.deepcopy(expected)
        duplicate[-1] = copy.deepcopy(duplicate[0])
        with self.assertRaisesRegex(validator.ValidationError, "duplicate snapshot timing"):
            validator.require_modes(duplicate, expected, "current_edid")
        with self.assertRaisesRegex(validator.ValidationError, "wrong number"):
            validator.require_modes(expected + expected[:1], expected, "current_edid")

    def test_native_reference_must_contain_stock_300_and_240_timings_once(self):
        expected = validator.SNAPSHOT_NATIVE
        for modes in ([expected[0], expected[0]],
                      [validator.SNAPSHOT_PRESERVED[0], expected[1]],
                      [validator.SNAPSHOT_CURRENT, expected[1]]):
            with self.subTest(clocks=[str(mode["pixel_clock_mhz"]) for mode in modes]):
                with self.assertRaisesRegex(validator.ValidationError, "native_reference_edid"):
                    validator.require_modes(modes, expected, "native_reference_edid")

    def test_missing_or_empty_validation_fails(self):
        for value in (None, {}):
            with self.subTest(value=value):
                self.manifest["validation"] = value
                self.reject("validation")
        del self.manifest["validation"]
        self.reject("manifest: missing validation")

    def test_unperformed_tests_cannot_be_claimed_as_completed(self):
        fields = ("independent_physical_frame_skip_test_completed",
                  "long_duration_stability_test_completed",
                  "cold_boot_and_sleep_wake_validation_completed",
                  "exact_hardware_pixel_clock_limit_verified",
                  "settings_changed_by_this_capture")
        for field in fields:
            with self.subTest(field=field):
                self.manifest["validation"] = copy.deepcopy(self.original_manifest["validation"])
                self.manifest["validation"][field] = True
                self.reject("validation." + field)

    def test_boolean_status_requires_boolean_and_cannot_add_new_claims(self):
        self.manifest["validation"]["independent_physical_frame_skip_test_completed"] = 0
        self.reject("validation.independent_physical_frame_skip_test_completed")
        self.manifest["validation"] = copy.deepcopy(self.original_manifest["validation"])
        self.manifest["validation"]["manufacturer_certified"] = True
        self.reject("validation: unexpected fields")

    def test_threshold_remains_a_user_report_with_the_original_value(self):
        self.manifest["validation"]["pixel_clock_threshold_mhz_user_reported"] = 1400
        self.reject("validation.pixel_clock_threshold_mhz_user_reported")

    def test_provenance_cannot_be_missing_empty_or_claim_a_fresh_panel_read(self):
        for value in ({}, {**self.original_manifest["provenance"],
                           "native_reference_edid": "Fresh physical-panel read; restore-tested."}):
            with self.subTest(value=value):
                self.manifest["provenance"] = value
                self.reject("provenance")
        del self.manifest["provenance"]
        self.reject("manifest: missing provenance")

    def test_nvidia_315_or_changed_desktop_bpp_is_not_the_intel_snapshot(self):
        for field, value in (("gpu", "NVIDIA GeForce RTX 5080 Laptop GPU"),
                             ("refresh_hz", 315), ("bpp", 30)):
            with self.subTest(field=field):
                self.manifest["windows_active_mode"] = copy.deepcopy(
                    self.original_manifest["windows_active_mode"])
                self.manifest["windows_active_mode"][field] = value
                self.reject("saved")

    def test_changed_capture_time_or_driver_is_not_the_published_snapshot(self):
        self.manifest["captured_at_utc"] = "2026-11-06T19:39:38.0594870Z"
        self.reject("captured_at_utc")
        self.manifest = copy.deepcopy(self.original_manifest)
        self.manifest["hardware"]["intel_driver"] = "different driver"
        self.reject("hardware.intel_driver")

    def test_duplicate_json_keys_and_nonfinite_numbers_fail(self):
        text = json.dumps(self.original_manifest)
        self.raw_manifest = '{"schema_version":1,' + text[1:]
        self.reject("JSON: duplicate key")
        self.raw_manifest = text.replace('"refresh_hz": 300.0', '"refresh_hz": NaN', 1)
        self.reject("JSON: non-finite number")

    def test_edid_checksums_extension_counts_and_serial_privacy_are_checked(self):
        path = self.root / validator.SNAPSHOT_ARTIFACTS["native_reference_edid"]["path"]
        original = self.original_files[path]
        for offset, value, error in ((127, original[127] ^ 1, "checksum failed"),
                                     (126, 0, "extension count"),
                                     (12, 1, "numeric monitor serial")):
            with self.subTest(offset=offset):
                data = bytearray(original)
                data[offset] = value
                with self.assertRaisesRegex(validator.ValidationError, error):
                    validator.inspect_edid(bytes(data), "BOE0D55", "native_reference_edid")

    def test_project_paths_reject_escaping_and_absolute_names(self):
        for value in ("../README.md", "/README.md", "C:\\Windows\\win.ini",
                      "outputs/../../README.md"):
            with self.subTest(value=value):
                with self.assertRaises(validator.ValidationError):
                    validator.project_file(self.root, value, "test path")


if __name__ == "__main__":
    unittest.main()
