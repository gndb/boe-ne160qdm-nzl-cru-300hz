"""Check what a reader sees and what a release download contains."""

import hashlib
import json
from pathlib import Path
import re
import tempfile
import unittest
from urllib.parse import unquote, urlsplit

from build_release import build


ROOT = Path(__file__).resolve().parent.parent
GUIDE = ROOT / "outputs/手动参数与恢复.md"


class DistributionTests(unittest.TestCase):
    def test_downloads_verify_in_a_single_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp) / "downloads"
            build(directory)
            entries = (directory / "SHA256SUMS.txt").read_text("ascii").splitlines()
            self.assertEqual(len(entries), 2)
            names = set()
            for row in entries:
                digest, name = row.split("  ")
                self.assertNotRegex(name, r"[/\\:]")
                self.assertTrue(name.endswith(".bin"))
                self.assertEqual(hashlib.sha256((directory / name).read_bytes()).hexdigest(), digest)
                names.add(name)
            original = json.loads((ROOT / "outputs/profile.json").read_text("utf-8"))["artifacts"]
            self.assertEqual(names, {Path(item["path"]).name for item in original.values()})
            for item in original.values():
                source = ROOT / item["path"]
                self.assertEqual((directory / source.name).read_bytes(), source.read_bytes())
            self.assertEqual({p.name for p in directory.iterdir()}, names | {"SHA256SUMS.txt"})
            with self.assertRaises(FileExistsError):
                build(directory)

    def test_both_manual_tables_match_manifest(self):
        timing = json.loads((ROOT / "outputs/profile.json").read_text("utf-8"))["current_profile"]
        for guide in (GUIDE, ROOT / "README_EN.md"):
            with self.subTest(guide=guide.name):
                table = {}
                text = guide.read_text("utf-8")
                for line in text.splitlines():
                    if line.startswith("|"):
                        cols = [value.strip() for value in line.strip("|").split("|")]
                        if len(cols) == 3:
                            table[cols[0]] = cols[1:]
                for key in ("active", "front_porch", "sync_width", "back_porch", "blanking", "total", "polarity"):
                    label = "Sync polarity" if key == "polarity" else key.replace("_", " ").capitalize()
                    expected = [str(timing[axis][key]).replace("-", "−") for axis in ("horizontal", "vertical")]
                    self.assertEqual(table.get(label), expected, label)
                self.assertIn(f"{timing['pixel_clock_mhz']:.3f} MHz", text)
                self.assertIn(f"{timing['refresh_hz']:.3f} Hz", text)

    def test_local_links_and_heading_targets(self):
        for doc in [*ROOT.glob("*.md"), *(ROOT / "outputs").glob("*.md")]:
            for link in re.findall(r"\]\(([^)]+)\)", doc.read_text("utf-8")):
                url = urlsplit(link)
                if url.scheme or url.netloc:
                    continue
                with self.subTest(file=doc.name, link=link):
                    target = (doc.parent / unquote(url.path)).resolve() if url.path else doc
                    target.relative_to(ROOT)
                    self.assertTrue(target.is_file(), link)
                    if url.fragment:
                        headings = re.findall(r"^#{1,6} +(.+)$", target.read_text("utf-8"), re.M)
                        anchors = [re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings]
                        self.assertIn(unquote(url.fragment), anchors)


if __name__ == "__main__":
    unittest.main()
