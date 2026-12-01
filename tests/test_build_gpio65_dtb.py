"""Static guards for the GPIO65 DTB build; no download, build or device writes."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/build-gpio65-dtb.sh"
PATCH = ROOT / "patches/gpio65-ec-reset/0001-arm64-dts-qcom-x1e80100-dell-xps13-9345-Mark-the-EC-reset-gpio-as-reserved.patch"
DOC = ROOT / "docs/p0-gpio65-dtb-patch.md"


def pin(name):
    m = re.search(rf"^{name}=([0-9a-f]{{64}})$", SCRIPT.read_text(), re.M)
    assert m, name
    return m.group(1)


class Gpio65Patch(unittest.TestCase):
    def test_patch_hash_pinned(self):
        self.assertEqual(hashlib.sha256(PATCH.read_bytes()).hexdigest(), pin("PATCH_SHA256"))

    def test_patch_is_single_upstream_line(self):
        body = PATCH.read_text().split("\ndiff --git ", 1)[1]
        added = [l for l in body.splitlines() if l.startswith("+") and not l.startswith("+++")]
        removed = [l for l in body.splitlines() if l.startswith("-") and not l.startswith("---")]
        self.assertEqual(added, ["+\t\t\t       <65 1>, /* EC reset */"])
        self.assertEqual(removed, [])
        self.assertEqual(body.count("diff --git"), 0)  # one file only

    def test_doc_matches_pins(self):
        doc = DOC.read_text()
        for name in ("STOCK_SHA256", "CANDIDATE_SHA256", "ORIG_SHA256", "DIFF_SHA256", "PATCH_SHA256"):
            self.assertIn(pin(name), doc, name)


class Gpio65Guards(unittest.TestCase):
    def run_script(self, *args, env=None):
        return subprocess.run(["bash", str(SCRIPT), *args], capture_output=True, text=True,
                              env={**os.environ, **(env or {})})

    def test_usage(self):
        self.assertEqual(self.run_script().returncode, 2)

    @unittest.skipIf(os.geteuid() == 0, "root is refused before path checks")
    def test_refuses_system_paths(self):
        for p in ("/boot/x", "/lib/firmware/x", "/usr/lib/x", "/efi/x"):
            r = self.run_script("--cache", "/tmp/c", "--output", p)
            self.assertEqual(r.returncode, 3, p)
            self.assertIn("refusing system path", r.stderr)

    @unittest.skipIf(os.geteuid() == 0, "root is refused before path checks")
    def test_refuses_disguised_system_paths(self):
        for p in ("//boot/x", "/./boot/x", "/bin/x", "/sbin/x", "/lib64/x", "/var/tmp/x"):
            r = self.run_script("--cache", "/tmp/c", "--output", p)
            self.assertEqual(r.returncode, 3, p)
            r = self.run_script("--cache", p, "--output", "/tmp/o-gpio65-none")
            self.assertEqual(r.returncode, 3, "cache " + p)

    @unittest.skipIf(os.geteuid() == 0, "root is refused before path checks")
    def test_refuses_symlinked_parent(self):
        with tempfile.TemporaryDirectory() as d:
            link = Path(d) / "bootlink"
            link.symlink_to("/boot")
            r = self.run_script("--cache", d + "/c", "--output", str(link / "x"))
            self.assertEqual(r.returncode, 3)
            self.assertIn("refusing system path", r.stderr)

    @unittest.skipIf(os.geteuid() == 0, "root is refused before path checks")
    def test_refuses_relative_and_dotdot(self):
        self.assertEqual(self.run_script("--cache", "c", "--output", "/tmp/o").returncode, 3)
        self.assertEqual(self.run_script("--cache", "/tmp/c", "--output", "/tmp/../boot").returncode, 3)

    @unittest.skipIf(os.geteuid() == 0, "root is refused before path checks")
    def test_refuses_existing_output(self):
        with tempfile.TemporaryDirectory() as d:
            r = self.run_script("--cache", d + "/c", "--output", d)
            self.assertEqual(r.returncode, 3)

    @unittest.skipUnless(os.geteuid() == 0, "only meaningful as root")
    def test_refuses_root(self):
        r = self.run_script("--cache", "/tmp/c", "--output", "/tmp/o-gpio65")
        self.assertEqual(r.returncode, 3)
        self.assertIn("root", r.stderr)


if __name__ == "__main__":
    unittest.main()
