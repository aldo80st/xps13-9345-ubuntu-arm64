# XPS 13 9345 — Bitácora pública de estabilidad Ubuntu ARM64

Repositorio comunitario de problemas, diagnósticos, soluciones reproducibles y procedimientos de reversión para **Dell XPS 13 9345 (Snapdragon X Elite)**.

## Estado actual — 2026-12-22
Kernel `7.3.0-23-generic`, BIOS 2.15.0 y Secure Boot desactivado. DisplayLink funciona solo así, a la espera de [LP #2172878](https://bugs.launchpad.net/bugs/2172878). El resumen por componente está en la tabla del [README en inglés](README.md#tracked-investigations). Los reinicios inesperados siguen abiertos (#50, #52).

## Estado inicial observado — 2026-11-01
- Ubuntu 26.10, kernel `7.3.0-10-generic`, Secure Boot activado.
- EVDI 1.15 firmado con un certificado MOK inscrito, pero rechazado por el kernel.
- `systemd-modules-load.service` falla al cargar EVDI.
- DisplayLink D6000: servicio inactivo, historial de reinicios fallidos.
- Falta el archivo `qcom/x1e80100/dell/xps13-9345/qcvss8380.mbn` solicitado por IRIS; **ya fue extraído del controlador oficial Dell y verificado contra el archivo comunitario**, pendiente instalación y pruebas tras reinicio.
- Audio, Wi-Fi y cámara aparecen enumerados; esto **no** demuestra funcionamiento completo.

## Guías
- [Fedora Workstation ARM64: línea base y laboratorio de audio (sin instalar)](docs/fedora-xps-9345.md)
- [DisplayLink + Secure Boot](docs/secure-boot-evdi.md)
- [Firmware de video IRIS](docs/qcom-iris.md)
- [Ventiladores / EC](docs/thermal-ec.md)
- [GPIO65 y DTB del EC: paquete xps-gpio65](packages/xps-gpio65/README.md)
- [Diagnóstico XPS-VAL-01](docs/xps-val01-execution-20261121.md)
- [API local con Ollama](docs/local-llm-api.md)
- [GPU Adreno y NPU en GNOME Resources](docs/qualcomm-adreno-npu.md)
- [Audio y SoundWire](docs/audio.md)
- [Diagnóstico seguro](scripts/diagnose-readonly.sh)
- [Hibernación ARM64: diagnóstico y plan seguro](docs/hibernation-arm64.md)
- [Hibernación: auditoría M1 de kernel y parches](docs/hibernate-kernel-m1.md)
- [Hibernación: auditoría automatizada de configuración](docs/hibernate-config-audit.md)
- [M2: Toolchain ARM64 reproducible y validación de Kconfig](docs/hibernate-m2-toolchain.md)
- [M3: Matriz de compatibilidad hibernación, Dell EC y SCMI](docs/hibernate-thermal-m3.md)
- [Reproducción del controlador térmico Dell EC v8 en laboratorio](docs/thermal-hibernation-integration.md)
- [Epic XPS-HIB-01: milestones, agentes y seguimiento](docs/hibernate-epic-tracking.md)
- [Hibernación: revisión independiente de parches (Paseo)](docs/hibernate-patch-review-20261107.md)
- [H1 Qualcomm: matriz y manifiesto de parches](docs/hibernate-qualcomm-h1.md)
- [H1: migración upstream-first a Canonical qcom-x1e](docs/superpowers/plans/2026-11-07-upstream-first-hibernation-pivot.md)
- [H1: auditoría real de kernel Canonical qcom-x1e](docs/hibernate-canonical-base.md)
- [I1: paquete fuente exacto Canonical qcom-x1e 7.3.0-31.31](docs/hibernate-canonical-source-i1.md)
- [H1: matriz de reutilización upstream y dependencias PDC/clocks](docs/hibernate-upstream-reuse-matrix.md)
- [ADR-0001: integración upstream-first del XPS 9345](docs/adr/ADR-0001-upstream-first-xps-hibernation.md)
- [I0: proyectos upstream, commits fijados e inicio operativo](docs/hibernate-upstream-onboarding.md)
- [H1 PCIe: reconciliación v2/v7 y puerta NO_GO](docs/hibernate-pcie-h1-v7-reconciliation.md)
- [H1 PCIe: diagnóstico atómico de aplicación en fuentes Ubuntu](docs/hibernate-pcie-h1-applicability.md)
- [H1 SMP2P/remoteproc: contrato de recuperación y bloqueos](docs/hibernate-remoteproc-h1.md)
- [H2: compilación aislada Dell EC v8 y Device Tree](docs/hibernate-ec-build-h2.md)
- [H2: procedencia y prueba de ABI del módulo Dell EC](docs/hibernate-ec-module-abi-h2.md)

## Política de pruebas
Cada solución deberá documentar versiones, síntomas, causa, referencias upstream, método, evidencia posterior y cómo deshacerla. Ninguna prueba puede desactivar Secure Boot, copiar certificados privados a GitHub ni realizar cambios irreversibles sin decisión explícita.

**No alojamos firmware propietario de Dell o Qualcomm.** Se documenta procedencia y verificación de integridad; cada persona debe obtenerlo de fuentes autorizadas.

## Ejecutar diagnóstico de solo lectura
```bash
bash scripts/diagnose-readonly.sh
```
El resultado se muestra por pantalla: no se guarda ni se publica automáticamente.
