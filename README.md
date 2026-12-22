# Dell XPS 13 9345 — Ubuntu ARM64 field notes

[Español](README.es.md) · Community troubleshooting notebook for Ubuntu 26.10 and Snapdragon X Elite (X1E80100).

**Goal:** reproducible, reviewable fixes that preserve Secure Boot. No experimental kernel patches, security bypasses or vendor firmware binaries are redistributed here.

## Hardware and tested baseline
- Dell XPS 13 9345 (ARM64, Snapdragon X Elite); Ubuntu 26.10; first tested on Linux `7.3.0-10-generic`.
- Current state (2026-12-22): Linux `7.3.0-23-generic`, BIOS 2.15.0, Secure Boot off.
- Initial observed state: Secure Boot enabled; `evdi` 1.15 DKMS module signed but not accepted by kernel; `qcom-iris` video firmware missing.
- A second device might behave differently. **Do not assume the procedures are universally validated.**

## Tracked investigations

| Problem | Evidence | Status | Documentation |
| --- | --- | --- | --- |
| DisplayLink D6000: EVDI fails under Secure Boot | `efi=noruntime` stops the kernel from importing the enrolled MOK | **Works with Secure Boot off; fix pending in Ubuntu ([LP #2172878](https://bugs.launchpad.net/bugs/2172878)).** | [EVDI/MOK](docs/secure-boot-evdi.md) |
| Qualcomm IRIS video firmware | Missing `qcvss8380.mbn` | **Dell firmware installed; V4L2 H.264 decoding PASS on 2026-11-21. Chrome VA-API still fails.** | [Video firmware](docs/qcom-iris.md) |
| Fan control / thermal throttling | EC driver not in Ubuntu 7.3.0-23 | **EC v9 loaded through DKMS; no fan reading exposed, cooling not validated.** | [Thermal control](docs/thermal-ec.md) |
| Qualcomm Adreno GPU and Hexagon/CDSP | Adreno identified but GPU metrics N/A; CDSP running without DRM NPU accel | **90 Rust PASS locally and on GitHub ARM64; GPU UI labels verified via AT-SPI (real temperature/frequency, unavailable usage N/A). NPU kernel driver pending (#13).** | [GPU/NPU](docs/qualcomm-adreno-npu.md) |
| Qualcomm Adreno: DRM msm por cliente | Resources 51 descarta datos `drm-engine-gpu`, mapea la tarjeta de forma incorrecta cuando DisplayLink ocupa `card0` y compila su helper original | **MSM fdinfo + interfaz de procesos: 91 pruebas Resources, 21 process-data y 7 Python PASS; 23 celdas GPU verificadas por AT-SPI con N/A/cero/actividad real. GPU global permanece N/A.** | [DRM fdinfo](docs/msm-fdinfo.md) |
| GNOME Resources 51.0: Qualcomm/Oryon CPU telemetry | Resources displays N/A for CPU temperature | **Patch tested on upstream 51.0; distro app unchanged. Three SCMI cpufreq policies are now exposed by the kernel.** | [Resources ARM64](docs/gnome-resources-arm64.md) |
| Speaker channel mapping | PipeWire exposes FL/FR/RL/RR; real speaker output not fully validated | **Investigation** | [Audio](docs/audio.md) |
| EC reset line (GPIO65) not reserved | Linux could toggle the EC reset | **Fixed in Ubuntu 7.3.0-23. It did not stop the unexpected reboots (#50, #52).** | [xps-gpio65](packages/xps-gpio65/README.md) |
| Local LLM API | Ollama on CPU, loopback only | **Verified, including service restart. No NPU.** | [Local API](docs/local-llm-api.md) |

## Safe workflow

1. Run `bash scripts/diagnose-readonly.sh` (does not modify the system).
2. Review the evidence against the relevant issue guide.
3. Back up the affected configuration; verify version, hash, source and rollback.
4. Apply one change at a time and reboot only when needed.
5. Test the actual feature, capture before/after results and publish an anonymized write-up.

> Do not publish unredacted `journalctl` logs, `dmesg` dumps, machine serial numbers, MAC/IP addresses, usernames, private keys, BitLocker recovery keys or EFI variable contents.

## Sources
- [Dell XPS 9345 support patches and hardware matrix](https://github.com/alexVinarskis/linux-x1e80100-dell-tributo)
- [Ubuntu Secure Boot documentation](https://documentation.ubuntu.com/security/security-features/platform-protections/secure-boot/)
- [Canonical kernel patch for misrouted MOK certificates — LP 2131181](https://lists.ubuntu.com/archives/kernel-team/2026-October/172721.html)
- [Ubuntu bug 2171351 — missing qcvss8380 firmware](https://go.mail-archive.com/ubuntu-bugs%40lists.ubuntu.com/msg6324429.html)
- [Dell XPS BIOS 2.15.0](https://www.dell.com/support/home/en-us/drivers/driversdetails?driverid=PK3V5)
- [EC / fan patch v8](https://lkml.rescloud.iu.edu/2610.3/01866.html)

Contributions are welcome. Please distinguish **observed**, **inferred**, **tested**, and **resolved**.
