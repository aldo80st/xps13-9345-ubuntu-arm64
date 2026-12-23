"""Mocked branch tests for video smoke reporting; not hardware evidence."""
from __future__ import annotations
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SMOKE = ROOT / "scripts/xps_val01_video_smoke.sh"


class SmokeBranchTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.devices = self.root / "devices"
        self.devices.mkdir()
        self.executable("gst-inspect-1.0", """#!/usr/bin/env python3
import os,sys
if sys.argv[-1] == 'v4l2h264dec' and os.environ.get('MOCK_NO_IRIS_PLUGIN') == '1':
    sys.exit(1)
""")
        self.executable("gst-launch-1.0", """#!/usr/bin/env python3
import os,sys
from pathlib import Path
args = sys.argv[1:]
if 'filesink' in args:
    path = next(a.split('=',1)[1] for a in args if a.startswith('location='))
    Path(path).write_bytes(b'fixture_fake_not_real_video')
if 'v4l2h264dec' in args and os.environ.get('MOCK_IRIS_FAIL') == '1':
    sys.exit(1)
""")

    def executable(self, name, content):
        file = self.bin / name
        file.write_text(content)
        file.chmod(0o755)

    def device(self, number):
        target = self.devices / ("video" + str(number))
        target.mkdir()
        (target / "name").write_text("qcom-iris-decoder")

    def run_smoke(self, args=(), **flags):
        env = os.environ.copy()
        env["PATH"] = str(self.bin) + os.pathsep + env.get("PATH", "")
        env["XPS_VAL01_TEST_MODE"] = "1"
        env["XPS_VAL01_FIXTURE_VIDEO_ROOT"] = str(self.devices)
        env["TMPDIR"] = str(self.root)
        env.update(flags)
        result = subprocess.run(["bash", str(SMOKE), *args], env=env,
                                text=True, capture_output=True, timeout=10)
        self.assertEqual(list(self.root.glob("xps-val01-h264.*")), [])
        return result

    def test_fixture_success_never_claims_host_hardware(self):
        self.device(16)
        p = self.run_smoke()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("CPU_DECODE=PASS", p.stdout)
        self.assertIn("IRIS_V4L2_DECODE=PASS", p.stdout)
        self.assertIn("RESULT=FIXTURE_PASS hardware_evidence=NO", p.stdout)
        self.assertNotIn("RESULT=PASS ", p.stdout)

    def test_hardware_missing_reports_partial_not_pass(self):
        p = self.run_smoke()
        self.assertEqual(p.returncode, 0)
        self.assertIn("IRIS_V4L2_DECODE=SKIP", p.stdout)
        self.assertIn("RESULT=PARTIAL", p.stdout)
        self.assertNotIn("RESULT=PASS", p.stdout)

    def test_other_v4l2_node_reports_partial(self):
        self.device(17)
        p = self.run_smoke()
        self.assertIn("RESULT=PARTIAL", p.stdout)
        self.assertNotIn("IRIS_V4L2_DECODE=PASS", p.stdout)

    def test_missing_plugin_reports_partial(self):
        self.device(16)
        p = self.run_smoke(MOCK_NO_IRIS_PLUGIN="1")
        self.assertIn("RESULT=PARTIAL", p.stdout)

    def test_cpu_only_optout_reports_partial(self):
        self.device(16)
        p = self.run_smoke(("--cpu-only",))
        self.assertIn("IRIS_V4L2_DECODE=SKIP reason=explicit_cpu_only", p.stdout)
        self.assertIn("RESULT=PARTIAL", p.stdout)

    def test_real_decoding_branch_failure_cannot_pass(self):
        self.device(16)
        p = self.run_smoke(MOCK_IRIS_FAIL="1")
        self.assertEqual(p.returncode, 1)
        self.assertIn("RESULT=FAIL", p.stderr)

    def test_fixture_override_rejected_in_host_mode(self):
        env = os.environ.copy()
        env["XPS_VAL01_FIXTURE_VIDEO_ROOT"] = str(self.devices)
        env.pop("XPS_VAL01_TEST_MODE", None)
        p = subprocess.run(["bash", str(SMOKE)], env=env,
                           capture_output=True, text=True, timeout=5)
        self.assertEqual(p.returncode, 2)
        self.assertIn("fixture_root_requires_test_mode", p.stderr)


if __name__ == "__main__":
    unittest.main()
