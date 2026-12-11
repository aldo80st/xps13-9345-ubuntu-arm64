# Plan maestro — Dell XPS 13 9345 en Fedora Workstation ARM64

Estado: **propuesto / sin despliegue**. Cubre Fedora como sistema de uso diario. No sustituye el plan histórico Ubuntu ni autoriza migraciones, cambios de arranque, pruebas físicas, instalación del piloto AUTHZ o apertura del P0 de estabilidad.

## Objetivo y línea base

Llegar a una XPS utilizable en Fedora con una ruta de recuperación comprobada y una matriz verificable por kernel, firmware y periférico. Prioridad: evitar regresiones de arranque y estabilidad, recuperar audio interno, validar funciones de uso diario y dejar hibernación como objetivo condicionado. Preferir correcciones Fedora/upstream; no mantener otro driver ni un fork permanente.

Snapshot de solo lectura: Dell XPS 13 9345 (`dell,xps13-9345` / `qcom,x1e80100`), Fedora 45 Workstation, kernel activo `7.3.8-300.fc45.aarch64`, Secure Boot desactivado, `qcom-firmware` y `linux-firmware` `20261124-1.fc45`. Es la línea base observada, no una versión recomendada ni un requisito de congelar actualizaciones.

| Área | Observado en Fedora | No demostrado |
| --- | --- | --- |
| Arranque / recuperación | Fedora activo en GRUB; el piloto detectó que initramfs, BLS y ESP requieren lectura privilegiada. | Ruta alternativa comprobada en vivo; comportamiento de un candidato y retorno seguro. |
| Audio interno | Sin `/sound` en el DT activo y sin tarjeta ALSA. ADSP activo. El candidato DTB + ASoC se validó offline en el PR #67. | Probe real, HiFi, cuatro canales, micrófono y ausencia de errores SoundWire/PA. |
| Gráficos / cámara | Panel eDP conectado; sin monitores DP externos ni nodos V4L2 observados. | Renderizado acelerado, decodificación Iris/VA-API, cámara y Wayland en flujos reales. |
| D6000 / USB-C | D6000 ausente del inventario USB de la sesión. | Salidas externas, Ethernet, audio del dock, PD y carga/descarga de EVDI. El fallo Ubuntu #1 no se extrapola. |
| Red / NPU | Wi-Fi conectado; CDSP activo. | Reconexión, Bluetooth, NPU funcional y métricas válidas. |
| Energía / temperatura | `mem_sleep` selecciona `deep`; `disk` aparece en `/sys/power/state`; solo `/dev/zram0` como swap. Sin hwmon de Dell/ventilador/SCMI en el inventario de nombres. | Suspensión restaurable, destino persistente de reanudación, ventiladores/SCMI funcionales y causa de reinicios históricos. |

## Programa de sprints

El índice S0–S7 define dependencias, no fechas fijas. P0/P1/P2 indican prioridad dentro de Fedora; no cambian la prioridad ni el estado de los issues históricos.

| Sprint | Prioridad y frente | Trabajo y criterio de salida | Dependencia y estado |
| --- | --- | --- | --- |
| S0 | P0: baseline, seguridad y recuperación | Etiquetar la revisión Fedora; inventariar kernel/DTB/firmware, almacenamiento y arranque; separar artefactos y logs. Verificar una ruta Fedora stock independiente de cualquier candidato y documentar cómo volver sin tocar Windows/Ubuntu. | Snapshot inicial hecho. Lectura privilegiada y verificación física de retorno pendientes. |
| S1 | P1: altavoces y micrófono | Consumir el multisprint del PR #67, no duplicarlo. Verificar DT y módulo arrancados, ALSA/HiFi, izquierda/derecha, cuatro canales y captura breve a volumen bajo; repetir en frío y demostrar retorno stock. | Pruebas offline completadas; piloto físico depende de S0. |
| S2 | P1: panel, gráficos, cámara y video | Medir primero render y reproducción local con Fedora stock; separar GPU, Iris/V4L2, VA-API, cámara y navegador. Usar archivos de prueba locales; registrar caída de cuadros y fallback. Reutilizar #2/#15 como antecedentes, no copiar firmware Ubuntu. | Inventario pasivo puede avanzar en paralelo con S1. No se ha validado aceleración ni captura. |
| S3 | P1: docks, conectividad y periféricos | Validar USB-C/DP nativo antes de D6000. Con el dock real: dos pantallas, Ethernet, audio, PD y reconexión; distinguir fallos de host y dock. Comparar Wi-Fi y Bluetooth con/sin dock. Si EVDI es necesario, comprobar origen Fedora/ARM64 y compatibilidad exacta antes de plantear instalarlo. | Diagnóstico stock tras S0; requiere periféricos para aceptación. Secure Boot se trata separadamente y nunca se desactiva para pasar una prueba. |
| S4 | P0 ante regresión: estabilidad, EC, SCMI y suspensión | Solo observación pasiva y reconciliación por ahora: journald accesible, arranques, batería y sensores. Comparar evidencia Fedora con #50/#52 y los antecedentes de #3/#12. Con autorización futura, validar suspensión/retorno antes de ensayos térmicos. | **HOLD** para cambios activos, estrés o parches. Una corrección Ubuntu sobre GPIO/EC no aprueba su adopción Fedora. |
| S5 | P2: NPU y observabilidad | Distinguir CDSP operativo, detección de dispositivo, ejecución de una carga mínima y telemetría. Reutilizar #13/#15; indicar si un contador es por proceso o global. | Observación en paralelo tras S0; no bloquea audio ni uso diario. No reportar porcentajes inferidos. |
| S6 | P2: hibernación Fedora | Diseñar primero solo offline: swap persistente, resume, cifrado, protección del arranque dual y compatibilidad del hardware tras reanudación. Aceptación futura: restaurar la misma sesión en tres ciclos y verificar audio, Wi-Fi, NVMe y control térmico tras cada uno. | **NO_GO físico**: zram únicamente, sin plan de resume aceptado; depende de S0 y estabilidad/suspensión S4. Reutilizar #21 como registro, no su kernel Canonical. |
| S7 | P1: adopción y mantenimiento | Matriz Fedora por kernel con PASS/FAIL/NOT_RUN, revertibilidad y problemas residuales; dictamen ADOPTAR/ESPERAR/NO_GO por cambio. Tras actualizar kernel, volver a ejecutar el subconjunto crítico sin convertir un candidato en predeterminado. | Incremental por frente; no se espera a hibernación para cerrar el audio ni a NPU para aceptar uso diario. |

Ruta operativa: **S0 → piloto S1 → S7 para audio**. En paralelo, inventario y diagnóstico pasivo de S2/S3/S4/S5. Una regresión de arranque, pérdida de datos o apagado inesperado bloquea pruebas físicas hasta contenerla. S6 queda fuera de la ruta crítica.

## Puertas y responsables

- **G0 — Identidad y trazabilidad.** Ingeniería confirma modelo, distro, kernel realmente arrancado, versión/SRPM, DT activo/paquetizado y firmware. Cada resultado declara qué no se probó.
- **G1 — Laboratorio.** Usar la fuente exacta del RPM, comparar control/candidato y ejecutar pruebas negativas donde proceda. Registrar hashes, diferencias, dependencias y rollback. Revisión independiente antes de promover cualquier candidato crítico. Un contenedor, una CI verde o un artefacto compilado no prueban hardware.
- **G2 — Autorización y recuperación.** El propietario autoriza por separado lectura privilegiada, escritura en un medio de prueba, un arranque y cualquier despliegue. No cambiar el arranque por defecto, EFI/BLS/GRUB, Secure Boot/MOK, firmware, BitLocker, particiones o módulos activos por implícito. Conservar el equipo stock seleccionable y verificar el retorno; si no hay ruta de recuperación comprobada, no arrancar un candidato. El piloto AUTHZ no sustituye estos permisos.
- **G3 — Aceptación en la XPS.** Una variable por prueba, ventana acotada, evidencia antes/después; el propietario valida escucha, pantallas y acciones físicas. Ante fallo, volver a stock y separar el síntoma de la causa. El siguiente intento necesita un cambio probado, no repetir el mismo ensayo.
- **G4 — Adopción.** Repetir el caso, demostrar reversión y confirmar que la mejora no rompe otras áreas. Mantener separados Fedora y Ubuntu; redactar logs, comandos de arranque, IDs y datos de terceros. Publicar reportes upstream o coordinar despliegue solo con autorización.

## Trazabilidad y checkpoint

- Issue [#58](https://github.com/aldo80st/xps13-9345-ubuntu-arm64/issues/58): integración de compatibilidad y estados; [#50](https://github.com/aldo80st/xps13-9345-ubuntu-arm64/issues/50) conserva autoridad sobre EC/PMIC/térmico/reinicios. No se crean epics paralelos.
- Audio: [#4](https://github.com/aldo80st/xps13-9345-ubuntu-arm64/issues/4), [PR #67](https://github.com/aldo80st/xps13-9345-ubuntu-arm64/pull/67). Hibernación: [#21](https://github.com/aldo80st/xps13-9345-ubuntu-arm64/issues/21). DisplayLink: [#1](https://github.com/aldo80st/xps13-9345-ubuntu-arm64/issues/1). El repositorio sigue siendo la fuente de verdad del estado de cada frente.
- Cada sprint actualiza una entrada por versión: `frente / kernel / firmware / prueba / resultado / evidencia / rollback / bloqueo`. Reusar el issue rector; no cerrar incidencias por inventario, ensamblaje o prueba sintética.
- **Siguiente decisión del propietario:** autorizar o no únicamente la inspección privilegiada de initramfs, entradas de arranque y ESP para cerrar la puerta de recuperación. Eso no autoriza instalación ni reinicio. Mientras tanto se mantienen abiertas las tareas pasivas de inventario y comparación stock.
