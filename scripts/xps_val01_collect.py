#!/usr/bin/env python3
"""XPS-VAL-01: privacy-preserving, one-shot hardware snapshot.

No privilege escalation, persistent state, raw logs or public hardware identifiers.
"""
from __future__ import annotations
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import selectors
import subprocess
import time
from typing import Any

SCHEMA = "xps-val01.v1"
MODULES = ("evdi", "qcom_iris", "dell_xps_ec", "qcom_spmi_adc_tm5_gen3")
ERROR_PATTERNS = {
    "dell_ec": r"dell[-_]xps[-_]ec",
    "adc5": r"qcom[-_]spmi[-_]adc5[-_]gen3",
    "pmic_glink": r"pmic[-_]glink",
    "gpu": r"\b(adreno|msm.*gpu)\b",
    "watchdog": r"watchdog",
    "panic": r"kernel panic",
}
ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C"}


def read_text(path: Path, limit: int = 256) -> str | None:
    try:
        if not path.is_file():
            return None
        return path.read_text(encoding="utf-8", errors="replace")[:limit].strip() or None
    except (OSError, UnicodeError):
        return None


def cmd(*args: str, seconds: float = 3.0) -> str | None:
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=seconds, env=ENV)
        return p.stdout[:4096] if p.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def integer(value: str | None) -> int | None:
    try:
        return int(value) if value is not None else None
    except (ValueError, TypeError):
        return None


def safe_enum(value: str | None, allowed: set[str]) -> str | None:
    return value if value in allowed else None


def network_class(name: str) -> str | None:
    if name.startswith(("wl", "wlan")):
        return "wifi"
    if name.startswith(("en", "eth")):
        return "ethernet"
    return None


def read_release(root: Path) -> str | None:
    s = read_text(root / "etc/os-release", 3000) or ""
    m = re.search(r'^PRETTY_NAME="?(.*?)"?$', s, re.M)
    if not m:
        return None
    return m.group(1) if re.fullmatch(r"[a-zA-Z0-9 ._()+-]{1,80}", m.group(1)) else None


def continuity_token(root: Path, purpose: str, names: list[str]) -> str | None:
    """Hashed, per-boot pseudonym; never output raw boot UUID or network names."""
    boot_id = read_text(root / "proc/sys/kernel/random/boot_id", 64)
    if not boot_id or not re.fullmatch(r"[0-9a-fA-F-]{36}", boot_id):
        return None
    payload = "\x00".join(("xps-val01.v1", purpose, boot_id, *names))
    return hashlib.sha256(payload.encode()).hexdigest()[:24]


def journal_count_bounded(limit_bytes: int = 250000, timeout_seconds: float = 4) -> dict[str, Any]:
    """Count kernel warnings with bounded memory/time; mark any incomplete sample.

    Does not persist or return raw log text. When truncated, counts are lower bounds.
    """
    counts = {name: 0 for name in ERROR_PATTERNS}
    regex = {name: re.compile(pattern, re.I) for name, pattern in ERROR_PATTERNS.items()}
    try:
        proc = subprocess.Popen(
            ("journalctl", "-k", "-b", "--no-pager", "-p", "warning", "--output=cat"),
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=ENV)
    except OSError:
        return {"status": "UNAVAILABLE", "keyword_counts": None, "read_bytes": 0}
    if proc.stdout is None:
        proc.kill()
        proc.wait()
        return {"status": "UNAVAILABLE", "keyword_counts": None, "read_bytes": 0}
    sel = selectors.DefaultSelector()
    sel.register(proc.stdout, selectors.EVENT_READ)
    started = time.monotonic()
    amount = 0
    partial = b""
    status = "COMPLETE"

    def count(line: bytes) -> None:
        decoded = line.decode("utf-8", errors="replace")
        for name, pattern in regex.items():
            if pattern.search(decoded):
                counts[name] += 1

    try:
        while True:
            remaining = timeout_seconds - (time.monotonic() - started)
            if remaining <= 0 or not sel.select(timeout=remaining):
                status = "TIMEOUT"
                break
            chunk = os.read(proc.stdout.fileno(), min(8192, limit_bytes - amount + 1))
            if not chunk:
                break
            if amount + len(chunk) > limit_bytes:
                status = "TRUNCATED"
                chunk = chunk[:max(0, limit_bytes - amount)]
            amount += len(chunk)
            partial += chunk
            while b"\n" in partial:
                line, partial = partial.split(b"\n", 1)
                count(line)
            if len(partial) > 8192:
                status = "TRUNCATED"
            if status == "TRUNCATED":
                break
        if status == "COMPLETE" and partial:
            count(partial)
    finally:
        sel.close()
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=1)
        proc.stdout.close()
    if status == "COMPLETE" and proc.returncode != 0:
        status = "UNAVAILABLE"
    return {"status": status,
            "keyword_counts": counts if status in ("COMPLETE", "TRUNCATED") else None,
            "read_bytes": amount}


def inventory(root: Path, allow_commands: bool) -> dict[str, Any]:
    sysroot = root / "sys"
    policies = []
    for p in sorted((sysroot / "devices/system/cpu/cpufreq").glob("policy*")):
        if not p.name[6:].isdigit():
            continue
        policies.append({
            "cluster": p.name,
            "driver": safe_enum(read_text(p / "scaling_driver"),
                                {"scmi", "cppc_cpufreq", "qcom-cpufreq-hw", "acpi-cpufreq"}),
            "governor": safe_enum(read_text(p / "scaling_governor"),
                                  {"ondemand", "schedutil", "powersave", "performance", "conservative"}),
            "min_khz": integer(read_text(p / "scaling_min_freq")),
            "max_khz": integer(read_text(p / "scaling_max_freq")),
        })

    supplies = []
    for p in sorted((sysroot / "class/power_supply").glob("*")):
        kind = read_text(p / "type")
        if kind not in {"Mains", "USB", "USB_C", "Battery", "Wireless"}:
            continue
        supplies.append({
            "type": kind,
            "online": integer(read_text(p / "online")),
            "status": safe_enum(read_text(p / "status"),
                                {"Charging", "Not charging", "Discharging", "Full", "Unknown"}),
        })

    displays = []
    for p in sorted((sysroot / "class/drm").glob("card*-*")):
        if read_text(p / "status") != "connected":
            continue
        kind = p.name.split("-", 1)[1] if "-" in p.name else "other"
        mode = read_text(p / "mode")
        if mode and not re.fullmatch(r"\d{2,5}x\d{2,5}", mode):
            mode = None
        displays.append({"class": "internal" if kind.startswith("eDP") else "external",
                         "mode": mode})

    iris = []
    for p in sorted((sysroot / "class/video4linux").glob("video*")):
        name = read_text(p / "name")
        if name in ("qcom-iris-decoder", "qcom-iris-encoder"):
            iris.append(name)

    network: dict[str, dict[str, Any]] = {}
    names_by_class: dict[str, list[str]] = {}
    for p in sorted((sysroot / "class/net").glob("*")):
        kind = network_class(p.name)
        if not kind:
            continue
        idx = integer(read_text(p / "ifindex"))
        names_by_class.setdefault(kind, []).append(p.name + ":" + str(idx))
        result = network.setdefault(kind, {"interfaces": 0, "rx_packets": 0,
                                            "rx_dropped": 0, "rx_errors": 0,
                                            "continuity_token": None})
        result["interfaces"] += 1
        for key in ("rx_packets", "rx_dropped", "rx_errors"):
            value = integer(read_text(p / "statistics" / key))
            result[key] = None if value is None or value < 0 or result[key] is None else result[key] + value
    for kind, result in network.items():
        members = names_by_class.get(kind, [])
        if all(not x.endswith(":None") for x in members):
            result["continuity_token"] = continuity_token(root, "network:" + kind, members)

    temps = []
    for p in sorted((sysroot / "class/thermal").glob("thermal_zone*")):
        value = integer(read_text(p / "temp"))
        if value is not None and -40000 <= value <= 150000:
            temps.append(value / 1000)

    version = read_text(sysroot / "class/dmi/id/bios_version")
    if version and not re.fullmatch(r"[a-zA-Z0-9._-]{1,30}", version):
        version = None
    profile = (cmd("powerprofilesctl", "get") or "").strip() if allow_commands else None
    usb = cmd("lsusb", "-d", "17e9:6006") if allow_commands else None
    journal = (journal_count_bounded() if allow_commands else
               {"status": "UNAVAILABLE", "keyword_counts": None, "read_bytes": 0})
    return {
        "schema": SCHEMA,
        "captured_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "boot_continuity_token": continuity_token(root, "boot", []),
        "classification": "OBSERVADO",
        "source": "sysfs + bounded tools" if allow_commands else "fixture/sysfs only",
        "os": {"release": read_release(root),
               "kernel": platform.release() if allow_commands else None,
               "architecture": platform.machine() if allow_commands else None},
        "hardware": {"model": "Dell XPS 13 9345" if "9345" in (read_text(sysroot / "class/dmi/id/product_name") or "") else "unknown",
                     "bios": version},
        "cpu": {"policies": policies},
        "power": {"profile": safe_enum(profile, {"balanced", "power-saver", "performance"}),
                  "supplies": supplies},
        "display": {"connected": displays,
                    "d6000_present": None if usb is None else bool(usb)},
        "video": {"iris_devices": sorted(set(iris)), "chrome_vaapi_validated": False},
        "thermal": {"valid_sensors": len(temps),
                    "min_c": min(temps) if temps else None,
                    "max_c": max(temps) if temps else None},
        "modules": {m: (sysroot / "module" / m).exists() for m in MODULES},
        "network": network,
        "kernel_warning_keyword_counts": journal["keyword_counts"],
        "kernel_warning_probe": {"status": journal["status"], "read_bytes": journal["read_bytes"]},
        "limitations": [
            "Snapshot does not establish cause of reboot, throttling, media stutter, or stable hardware behavior.",
            "Journal keyword counts are partial if probe is TRUNCATED; never infer zero from unavailable data.",
            "Continuity tokens are hashed and rotate per boot; do not publish raw boot ID or interfaces.",
            "No raw journal, serial, SSID, IP, MAC, UID, path or service name exported.",
            "No kernel, firmware, thermal, boot, service or network configuration changes.",
        ],
    }


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("/"))
    p.add_argument("--no-commands", action="store_true")
    a = p.parse_args()
    if a.root != Path("/") and not a.no_commands:
        p.error("--root fixture requires --no-commands")
    try:
        print(json.dumps(inventory(a.root, not a.no_commands), sort_keys=True,
                         indent=2, ensure_ascii=False))
        return 0
    except (OSError, PermissionError) as exc:
        print(json.dumps({"schema": SCHEMA, "status": "ERROR", "kind": type(exc).__name__}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
