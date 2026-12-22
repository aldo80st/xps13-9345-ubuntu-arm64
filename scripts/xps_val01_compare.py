#!/usr/bin/env python3
"""Deterministic, fail-closed comparison of two redacted XPS-VAL-01 snapshots.

Observational only: a comparison never authorizes host or firmware changes.
"""
from __future__ import annotations
import argparse
import datetime as dt
import json
import math
from pathlib import Path
import re
import sys
from typing import Any

SCHEMA = "xps-val01.v1"
MODULES = ("evdi", "qcom_iris", "dell_xps_ec", "qcom_spmi_adc_tm5_gen3")
WARN_KEYS = ("dell_ec", "adc5", "pmic_glink", "gpu", "watchdog", "panic")


def exact(obj: Any, keys: set[str], context: str) -> None:
    if not isinstance(obj, dict):
        raise ValueError(context + " must be an object")
    if set(obj) != keys:
        raise ValueError(context + " keys differ from v1 schema")


def finite_or_none(value: Any, label: str) -> None:
    if value is not None and (isinstance(value, bool) or
                              not isinstance(value, (float, int)) or not math.isfinite(value)):
        raise ValueError("invalid " + label)


def nat_or_none(value: Any, label: str) -> None:
    if value is not None and (type(value) is not int or value < 0):
        raise ValueError("invalid " + label)


def string_or_none(value: Any, label: str, pattern: str = r"[ -~]{1,100}") -> None:
    if value is not None and (not isinstance(value, str) or
                              not re.fullmatch(pattern, value)):
        raise ValueError("invalid " + label)


def validate(snapshot: Any) -> dt.datetime:
    top = {"schema", "captured_utc", "boot_continuity_token", "classification",
           "source", "os", "hardware", "cpu", "power", "display", "video",
           "thermal", "modules", "network", "kernel_warning_keyword_counts",
           "kernel_warning_probe", "limitations"}
    exact(snapshot, top, "snapshot")
    if snapshot["schema"] != SCHEMA or snapshot["classification"] != "OBSERVADO":
        raise ValueError("unsupported status/schema")
    if snapshot["source"] not in ("fixture/sysfs only", "sysfs + bounded tools"):
        raise ValueError("invalid source")
    if not isinstance(snapshot["captured_utc"], str):
        raise ValueError("invalid captured_utc")
    try:
        moment = dt.datetime.fromisoformat(snapshot["captured_utc"])
    except ValueError as exc:
        raise ValueError("invalid captured_utc") from exc
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError("naive UTC timestamp")
    string_or_none(snapshot["boot_continuity_token"], "boot token", r"[0-9a-f]{24}")

    osinfo = snapshot["os"]
    exact(osinfo, {"release", "kernel", "architecture"}, "os")
    for key in ("release", "kernel", "architecture"):
        string_or_none(osinfo[key], "os." + key, r"[a-zA-Z0-9 ._()+-]{1,100}")
    hardware = snapshot["hardware"]
    exact(hardware, {"model", "bios"}, "hardware")
    if hardware["model"] not in ("Dell XPS 13 9345", "unknown"):
        raise ValueError("unexpected model")
    string_or_none(hardware["bios"], "bios", r"[a-zA-Z0-9._-]{1,30}")

    cpu = snapshot["cpu"]
    exact(cpu, {"policies"}, "cpu")
    if not isinstance(cpu["policies"], list) or len(cpu["policies"]) > 48:
        raise ValueError("invalid cpu policies")
    clusters = set()
    for p in cpu["policies"]:
        exact(p, {"cluster", "driver", "governor", "min_khz", "max_khz"}, "cpu policy")
        string_or_none(p["cluster"], "cluster", r"policy[0-9]{1,3}")
        if p["cluster"] in clusters:
            raise ValueError("duplicate cpu cluster")
        clusters.add(p["cluster"])
        if p["driver"] not in ("scmi", "cppc_cpufreq", "qcom-cpufreq-hw",
                              "acpi-cpufreq", None):
            raise ValueError("invalid cpu driver")
        if p["governor"] not in ("ondemand", "schedutil", "powersave",
                                "performance", "conservative", None):
            raise ValueError("invalid governor")
        for k in ("min_khz", "max_khz"):
            nat_or_none(p[k], k)

    power = snapshot["power"]
    exact(power, {"profile", "supplies"}, "power")
    if power["profile"] not in ("balanced", "power-saver", "performance", None):
        raise ValueError("invalid power profile")
    if not isinstance(power["supplies"], list) or len(power["supplies"]) > 16:
        raise ValueError("invalid power supplies")
    for p in power["supplies"]:
        exact(p, {"type", "online", "status"}, "supply")
        if p["type"] not in ("Mains", "USB", "USB_C", "Battery", "Wireless"):
            raise ValueError("invalid supply")
        if p["online"] not in (None, 0, 1):
            raise ValueError("invalid supply online")
        if p["status"] not in ("Charging", "Not charging", "Discharging",
                               "Full", "Unknown", None):
            raise ValueError("invalid supply status")

    display = snapshot["display"]
    exact(display, {"connected", "d6000_present"}, "display")
    if not isinstance(display["connected"], list) or len(display["connected"]) > 16:
        raise ValueError("invalid connected displays")
    if display["d6000_present"] is not None and type(display["d6000_present"]) is not bool:
        raise ValueError("invalid dock probe")
    for item in display["connected"]:
        exact(item, {"class", "mode"}, "screen")
        if item["class"] not in ("internal", "external"):
            raise ValueError("invalid screen class")
        string_or_none(item["mode"], "screen mode", r"[0-9]{2,5}x[0-9]{2,5}")

    video = snapshot["video"]
    exact(video, {"iris_devices", "chrome_vaapi_validated"}, "video")
    if not isinstance(video["iris_devices"], list) or len(video["iris_devices"]) > 2 or (
        set(video["iris_devices"]) - {"qcom-iris-decoder", "qcom-iris-encoder"}
    ):
        raise ValueError("invalid Iris device list")
    if type(video["chrome_vaapi_validated"]) is not bool:
        raise ValueError("invalid vaapi validation flag")

    thermal = snapshot["thermal"]
    exact(thermal, {"valid_sensors", "min_c", "max_c"}, "thermal")
    nat_or_none(thermal["valid_sensors"], "sensor count")
    for field in ("min_c", "max_c"):
        finite_or_none(thermal[field], field)

    modules = snapshot["modules"]
    exact(modules, set(MODULES), "modules")
    if not all(type(value) is bool for value in modules.values()):
        raise ValueError("invalid module flag")

    net = snapshot["network"]
    if not isinstance(net, dict) or set(net) - {"ethernet", "wifi"}:
        raise ValueError("invalid network classes")
    for cls, item in net.items():
        exact(item, {"interfaces", "rx_packets", "rx_dropped",
                     "rx_errors", "continuity_token"}, "network." + cls)
        nat_or_none(item["interfaces"], "interfaces")
        if item["interfaces"] is None:
            raise ValueError("missing interface count")
        for field in ("rx_packets", "rx_dropped", "rx_errors"):
            nat_or_none(item[field], field)
        string_or_none(item["continuity_token"], "network token", r"[0-9a-f]{24}")

    probe = snapshot["kernel_warning_probe"]
    exact(probe, {"status", "read_bytes"}, "kernel warning probe")
    if probe["status"] not in ("COMPLETE", "TRUNCATED", "TIMEOUT", "UNAVAILABLE"):
        raise ValueError("invalid journal status")
    nat_or_none(probe["read_bytes"], "journal bytes")
    counts = snapshot["kernel_warning_keyword_counts"]
    if probe["status"] in ("COMPLETE", "TRUNCATED"):
        exact(counts, set(WARN_KEYS), "warning counts")
        for value in counts.values():
            nat_or_none(value, "warning count")
            if value is None:
                raise ValueError("missing warning count")
    elif counts is not None:
        raise ValueError("unavailable journal cannot have verified counts")

    # Limitations are known documentation strings, never compared or copied.
    if (not isinstance(snapshot["limitations"], list) or
        len(snapshot["limitations"]) > 12 or
        not all(isinstance(x, str) and len(x) <= 250 for x in snapshot["limitations"])):
        raise ValueError("invalid limitations")
    return moment


def compare(before: dict, after: dict) -> dict[str, Any]:
    older = validate(before)
    newer = validate(after)
    if newer < older:
        raise ValueError("snapshots out of order")
    changes: list[dict] = []
    findings: list[dict] = []

    def changed(name: str, left: Any, right: Any) -> None:
        if left != right:
            changes.append({"field": name, "before": left, "after": right})

    changed("os.kernel", before["os"]["kernel"], after["os"]["kernel"])
    changed("os.release", before["os"]["release"], after["os"]["release"])
    changed("hardware.bios", before["hardware"]["bios"], after["hardware"]["bios"])
    if before["os"]["kernel"] != after["os"]["kernel"]:
        findings.append({"kind": "KERNEL_CHANGED_REQUIRES_BASELINE"})
    if after["os"]["kernel"] is None:
        findings.append({"kind": "INCOMPLETE_KERNEL_EVIDENCE"})

    bp = {x["cluster"]: x for x in before["cpu"]["policies"]}
    ap = {x["cluster"]: x for x in after["cpu"]["policies"]}
    for cls in sorted(set(bp) | set(ap)):
        changed("cpu." + cls, bp.get(cls), ap.get(cls))
    if len(ap) < len(bp):
        findings.append({"kind": "SCMI_CLUSTER_COUNT_DECREASED_REVIEW"})

    changed("modules", before["modules"], after["modules"])
    if (not before["modules"]["dell_xps_ec"] and after["modules"]["dell_xps_ec"]):
        findings.append({"kind": "DELL_EC_MODULE_LOADED_REVIEW"})
    changed("thermal.valid_sensors", before["thermal"]["valid_sensors"], after["thermal"]["valid_sensors"])
    changed("thermal.min_c", before["thermal"]["min_c"], after["thermal"]["min_c"])
    changed("thermal.max_c", before["thermal"]["max_c"], after["thermal"]["max_c"])
    if (before["thermal"]["valid_sensors"] > 0 and
        after["thermal"]["valid_sensors"] == 0):
        findings.append({"kind": "THERMAL_SENSORS_DISAPPEARED"})

    changed("video.iris_devices", before["video"]["iris_devices"], after["video"]["iris_devices"])
    if "qcom-iris-decoder" not in after["video"]["iris_devices"]:
        findings.append({"kind": "IRIS_DECODER_NOT_ENUMERATED"})
    changed("display.connected", before["display"]["connected"], after["display"]["connected"])
    changed("display.d6000_present", before["display"]["d6000_present"],
            after["display"]["d6000_present"])

    same_boot = (bool(before["boot_continuity_token"]) and
                 before["boot_continuity_token"] == after["boot_continuity_token"])
    for cls in sorted(set(before["network"]) | set(after["network"])):
        b = before["network"].get(cls)
        a = after["network"].get(cls)
        if not (a and b):
            findings.append({"kind": "NETWORK_TOPOLOGY_CHANGED", "interface_class": cls})
            continue
        comparable = (same_boot and before["source"] == after["source"] and
                      bool(a["continuity_token"]) and
                      a["continuity_token"] == b["continuity_token"] and
                      a["interfaces"] == b["interfaces"])
        if not comparable:
            findings.append({"kind": "NETWORK_COUNTERS_INDETERMINATE",
                             "interface_class": cls})
            continue
        for key in ("rx_packets", "rx_dropped", "rx_errors"):
            left, right = b[key], a[key]
            if left is None or right is None:
                findings.append({"kind": "NETWORK_COUNTER_UNAVAILABLE",
                                 "interface_class": cls, "counter": key})
            elif right < left:
                findings.append({"kind": "COUNTER_RESET_OR_REBOOT",
                                 "interface_class": cls, "counter": key})
            elif right > left and key != "rx_packets":
                findings.append({"kind": "NETWORK_COUNTER_INCREASE",
                                 "interface_class": cls, "counter": key,
                                 "delta": right - left})

    bprobe = before["kernel_warning_probe"]
    aprobe = after["kernel_warning_probe"]
    if same_boot and bprobe["status"] == aprobe["status"] == "COMPLETE":
        for key in WARN_KEYS:
            b, a = before["kernel_warning_keyword_counts"][key], after["kernel_warning_keyword_counts"][key]
            if b != a:
                changed("kernel_warning." + key, b, a)
            if a > b:
                findings.append({"kind": "KERNEL_WARNING_COUNT_INCREASE",
                                 "category": key, "delta": a - b})
            if a < b:
                findings.append({"kind": "KERNEL_WARNING_COUNTER_RESET",
                                 "category": key})
    else:
        findings.append({"kind": "KERNEL_WARNING_COUNTS_INDETERMINATE"})
    return {
        "schema": SCHEMA,
        "decision": "REVIEW_REQUIRED",
        "adoption_authorized": False,
        "cause_confirmed": False,
        "changes": changes,
        "findings": findings,
        "note": "Observational only. Never infer cause or authorize a host change.",
    }


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--before", type=Path, required=True)
    p.add_argument("--after", type=Path, required=True)
    a = p.parse_args()
    try:
        result = compare(json.loads(a.before.read_text()), json.loads(a.after.read_text()))
        print(json.dumps(result, sort_keys=True, indent=2))
        return 0
    except (ValueError, TypeError, AttributeError, KeyError, OSError) as exc:
        # Never echo raw input, paths or exception message (may carry sensitive data).
        print(json.dumps({"schema": SCHEMA, "decision": "NO_GO",
                          "adoption_authorized": False,
                          "kind": type(exc).__name__}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
