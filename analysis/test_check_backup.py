"""Regression checks for truncated and corrupt EDID exports."""

import contextlib
import io
from pathlib import Path
import unittest

from check_backup import check_backup, main


ROOT = Path(__file__).resolve().parent.parent
REFERENCE = ROOT / "inputs" / "BOE0D55-native-reference-384.bin"
PROFILE = ROOT / "outputs" / "BOE0D55-current-300Hz-1298.880MHz.bin"


class BackupTests(unittest.TestCase):
    def test_block_count_comes_from_the_file(self):
        for path in (REFERENCE, PROFILE):
            check_backup(path.read_bytes())
        base = bytearray(REFERENCE.read_bytes()[:128])
        base[126] = 0
        base[127] = -sum(base[:127]) % 256
        check_backup(base)

    def test_truncated_export_with_valid_remaining_checksums(self):
        with self.assertRaisesRegex(ValueError, "384 bytes.*256"):
            check_backup(REFERENCE.read_bytes()[:256])

    def test_bad_header_extra_bytes_and_checksum(self):
        data = REFERENCE.read_bytes()
        for broken in (b"X" + data[1:], data + bytes(128), data[:-1]):
            with self.assertRaises(ValueError):
                check_backup(broken)
        modified = bytearray(data)
        modified[193] ^= 1
        with self.assertRaisesRegex(ValueError, "checksum failed at block 1"):
            check_backup(modified)

    def test_empty_extension_can_have_a_valid_checksum(self):
        with self.assertRaisesRegex(ValueError, "blank extension"):
            check_backup(REFERENCE.read_bytes()[:256] + bytes(128))

    def test_read_failure_omits_local_path(self):
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(main([str(ROOT / "private-backup-folder" / "missing.bin")]), 1)
        self.assertIn("FAIL", errors.getvalue())
        self.assertNotIn("private-backup-folder", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
