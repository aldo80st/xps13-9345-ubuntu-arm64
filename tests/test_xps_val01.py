"""Hermetic privacy and regression tests for XPS-VAL-01 read-only tooling."""
from __future__ import annotations
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
COLLECT = ROOT / "scripts/xps_val01_collect.py"
COMPARE = ROOT / "scripts/xps_val01_compare.py"


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


class XpsVal01Tests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.file("etc/os-release", 'PRETTY_NAME="Ubuntu 26.10"\n')
        self.file("proc/sys/kernel/random/boot_id", "11111111-2222-4333-8444-555555555555")
        self.file("sys/class/dmi/id/product_name", "XPS 13 9345")
        self.file("sys/class/dmi/id/bios_version", "2.14.0")
        for cluster in (0, 4, 8):
            for key, value in {"scaling_driver": "scmi", "scaling_governor": "ondemand",
                               "scaling_min_freq": "710400", "scaling_max_freq": "3417600"}.items():
                self.file(f"sys/devices/system/cpu/cpufreq/policy{cluster}/{key}", value)
        self.file("sys/class/thermal/thermal_zone0/temp", "56000")
        self.file("sys/class/video4linux/video16/name", "qcom-iris-decoder")
        self.file("sys/class/video4linux/video17/name", "qcom-iris-encoder")
        self.file("sys/class/drm/card5-eDP-1/status", "connected")
        self.file("sys/class/drm/card5-eDP-1/mode", "2880x1800")
        for key, value in {"ifindex": 7, "rx_packets": 300,
                           "rx_dropped": 1, "rx_errors": 0}.items():
            path = ("sys/class/net/wlP4p1s0/" + (
                "statistics/" + key if key.startswith("rx_") else key))
            self.file(path, str(value))
        self.file("sys/class/power_supply/usb/type", "USB")
        self.file("sys/class/power_supply/usb/online", "1")
        self.collector = load(COLLECT, "xps_val01_collect")
        self.comparator = load(COMPARE, "xps_val01_compare")

    def file(self, path, value):
        target = self.root / path
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_text(value)

    def snapshot(self):
        return self.collector.inventory(self.root, False)

    def clone(self, x):
        return json.loads(json.dumps(x))

    def kinds(self, result):
        return {f["kind"] for f in result["findings"]}

    def test_fixture_isolation(self):
        result = subprocess.run([sys.executable, str(COLLECT),
                                 "--root", str(self.root), "--no-commands"],
                                capture_output=True, text=True, timeout=8)
        self.assertEqual(result.returncode, 0)
        obj = json.loads(result.stdout)
        self.assertIsNone(obj["os"]["kernel"])
        self.assertEqual(len(obj["cpu"]["policies"]), 3)
        self.assertEqual(obj["hardware"]["bios"], "2.14.0")
        self.assertEqual(obj["video"]["iris_devices"],
                         ["qcom-iris-decoder", "qcom-iris-encoder"])
        self.assertIsNone(obj["display"]["d6000_present"])
        self.assertEqual(obj["kernel_warning_probe"]["status"], "UNAVAILABLE")

    def test_fixture_without_no_commands_is_rejected(self):
        output = subprocess.run([sys.executable, str(COLLECT), "--root", str(self.root)],
                                capture_output=True, text=True, timeout=8)
        self.assertNotEqual(output.returncode, 0)

    def test_no_raw_ids_or_logs_in_allowlisted_output(self):
        self.file("sys/class/net/wlP4p1s0/ssid", "SENSITIVE_NETWORK")
        self.file("sys/class/dmi/id/product_serial", "SENSITIVE_SERIAL")
        self.file("sys/class/drm/card5-eDP-1/edid", "SENSITIVE_EDID")
        text = json.dumps(self.snapshot())
        for secret in ("SENSITIVE_NETWORK", "SENSITIVE_SERIAL", "SENSITIVE_EDID",
                       "wlP4p1s0", self.root.as_posix(),
                       "11111111-2222-4333-8444-555555555555"):
            self.assertNotIn(secret, text)
        self.assertRegex(self.snapshot()["boot_continuity_token"], r"^[a-f0-9]{24}$")
        self.assertIn('"wifi"', text)

    def test_invalid_temperature_and_bios_sanitized(self):
        self.file("sys/class/thermal/thermal_zone1/temp", "999999")
        self.file("sys/class/dmi/id/bios_version", "SECRET/../oops")
        result = self.snapshot()
        self.assertIsNone(result["hardware"]["bios"])
        self.assertEqual(result["thermal"]["valid_sensors"], 1)

    def test_missing_data_remains_unknown(self):
        self.file("sys/class/net/wlP4p1s0/statistics/rx_dropped", "notanumber")
        result = self.snapshot()
        self.assertIsNone(result["network"]["wifi"]["rx_dropped"])
        self.assertIsNone(result["display"]["d6000_present"])
        with patch.object(self.collector, "cmd", return_value=None), patch.object(
                self.collector, "journal_count_bounded",
                return_value={"status": "UNAVAILABLE", "keyword_counts": None,
                              "read_bytes": 0}):
            result = self.collector.inventory(self.root, True)
        self.assertIsNone(result["display"]["d6000_present"])

    def test_missing_sysfs_is_observed_unknown(self):
        result = self.collector.inventory(self.root / "absent", False)
        self.assertEqual(result["cpu"]["policies"], [])
        self.assertEqual(result["video"]["iris_devices"], [])
        self.assertFalse(result["video"]["chrome_vaapi_validated"])

    def test_identical_snapshot_not_auto_authorized(self):
        x = self.snapshot()
        r = self.comparator.compare(x, x)
        self.assertEqual(r["changes"], [])
        self.assertEqual(r["decision"], "REVIEW_REQUIRED")
        self.assertFalse(r["adoption_authorized"])
        self.assertFalse(r["cause_confirmed"])

    def test_change_kernel_and_network_are_not_causal(self):
        x = self.snapshot()
        y = self.clone(x)
        x["os"]["kernel"], y["os"]["kernel"] = "7.3.0-10", "7.3.0-11"
        y["network"]["wifi"]["rx_dropped"] = 4
        result = self.comparator.compare(x, y)
        self.assertIn("KERNEL_CHANGED_REQUIRES_BASELINE", self.kinds(result))
        self.assertIn("NETWORK_COUNTER_INCREASE", self.kinds(result))
        self.assertFalse(result["cause_confirmed"])

    def test_changed_interface_membership_blocks_delta(self):
        x = self.snapshot()
        y = self.clone(x)
        y["network"]["wifi"]["continuity_token"] = "0" * 24
        y["network"]["wifi"]["rx_dropped"] = 10000
        result = self.comparator.compare(x, y)
        self.assertIn("NETWORK_COUNTERS_INDETERMINATE", self.kinds(result))
        self.assertNotIn("NETWORK_COUNTER_INCREASE", self.kinds(result))

    def test_counter_reset_is_not_improvement(self):
        x = self.snapshot()
        y = self.clone(x)
        y["network"]["wifi"]["rx_packets"] = 1
        r = self.comparator.compare(x, y)
        self.assertIn("COUNTER_RESET_OR_REBOOT", self.kinds(r))

    def test_changed_boot_token_blocks_deltas(self):
        x = self.snapshot()
        y = self.clone(x)
        y["boot_continuity_token"] = "0" * 24
        y["network"]["wifi"]["rx_dropped"] = 123
        self.assertIn("NETWORK_COUNTERS_INDETERMINATE",
                      self.kinds(self.comparator.compare(x, y)))

    def test_missing_counter_is_not_zero(self):
        x = self.snapshot()
        y = self.clone(x)
        y["network"]["wifi"]["rx_dropped"] = None
        self.assertIn("NETWORK_COUNTER_UNAVAILABLE", self.kinds(self.comparator.compare(x, y)))

    def test_ec_module_and_thermal_regressions_are_reported(self):
        x = self.snapshot()
        y = self.clone(x)
        y["modules"]["dell_xps_ec"] = True
        y["thermal"] = {"valid_sensors": 0, "min_c": None, "max_c": None}
        kinds = self.kinds(self.comparator.compare(x, y))
        self.assertIn("DELL_EC_MODULE_LOADED_REVIEW", kinds)
        self.assertIn("THERMAL_SENSORS_DISAPPEARED", kinds)

    def test_journal_changes_only_for_complete_same_boot(self):
        x = self.snapshot()
        y = self.clone(x)
        for v in (x, y):
            v["kernel_warning_probe"] = {"status": "COMPLETE", "read_bytes": 42}
            v["kernel_warning_keyword_counts"] = {k: 0 for k in self.collector.ERROR_PATTERNS}
        y["kernel_warning_keyword_counts"]["adc5"] = 100
        self.assertIn("KERNEL_WARNING_COUNT_INCREASE", self.kinds(self.comparator.compare(x, y)))
        y["kernel_warning_probe"]["status"] = "TRUNCATED"
        kinds = self.kinds(self.comparator.compare(x, y))
        self.assertIn("KERNEL_WARNING_COUNTS_INDETERMINATE", kinds)
        self.assertNotIn("KERNEL_WARNING_COUNT_INCREASE", kinds)

    def test_error_snapshots_and_extra_private_fields_rejected(self):
        x = self.snapshot()
        for invalid in ({"schema": self.collector.SCHEMA, "status": "ERROR"},
                        {**x, "os": None},
                        {**x, "status": "ERROR"}):
            with self.assertRaises(ValueError):
                self.comparator.compare(invalid, x)
        y = self.clone(x)
        y["cpu"]["policies"][0]["raw_log"] = "/home/private MAC=11:22:33:44:55:66"
        with self.assertRaises(ValueError):
            self.comparator.compare(x, y)

    def test_malformed_snapshot_cli_returns_no_go_without_private_input(self):
        secret = "/home/private MAC=11:22:33:44:55:66"
        before = self.root / "before.json"
        after = self.root / "after.json"
        bad = self.snapshot()
        bad["cpu"]["policies"][0]["extra"] = secret
        before.write_text(json.dumps(self.snapshot()))
        after.write_text(json.dumps(bad))
        proc = subprocess.run([sys.executable, str(COMPARE), "--before", str(before),
                               "--after", str(after)], capture_output=True,
                              text=True, timeout=8)
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(json.loads(proc.stdout)["decision"], "NO_GO")
        self.assertNotIn(secret, proc.stdout + proc.stderr)

    def test_invalid_schema_rejected(self):
        with self.assertRaises(ValueError):
            self.comparator.compare({"schema": "invalid"}, self.snapshot())

    def test_changed_iris_flagged(self):
        x = self.snapshot()
        y = self.clone(x)
        y["video"]["iris_devices"] = []
        self.assertIn("IRIS_DECODER_NOT_ENUMERATED", self.kinds(self.comparator.compare(x, y)))

    def test_journal_streaming_marks_cutoff_incomplete(self):
        original = subprocess.Popen
        program = "import sys;sys.stdout.write('a'*180+'\\n'+'dell-xps-ec: -110\\n')"
        def fake_popen(*_args, **_kwargs):
            return original([sys.executable, "-c", program],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        with patch.object(self.collector.subprocess, "Popen", side_effect=fake_popen):
            result = self.collector.journal_count_bounded(limit_bytes=80)
        self.assertEqual(result["status"], "TRUNCATED")
        self.assertEqual(result["read_bytes"], 80)
        self.assertEqual(result["keyword_counts"]["dell_ec"], 0)

    def test_journal_unavailable_not_false_zero(self):
        with patch.object(self.collector.subprocess, "Popen", side_effect=OSError):
            result = self.collector.journal_count_bounded()
        self.assertEqual(result["status"], "UNAVAILABLE")
        self.assertIsNone(result["keyword_counts"])

    def test_report_cannot_copy_extra_fields(self):
        x = self.snapshot()
        y = self.clone(x)
        y["network"]["wifi"]["mac"] = "11:22:33:44:55:66"
        with self.assertRaises(ValueError):
            self.comparator.compare(x, y)


if __name__ == "__main__":
    unittest.main()
