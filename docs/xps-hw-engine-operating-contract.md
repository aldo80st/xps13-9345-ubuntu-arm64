# XPS-HW-01 — Contrato operativo del motor de compatibilidad

**Versión de diseño:** 0.1 (2026-11-21). **Clasificación:** propuesta arquitectónica; no implica daemon, reparación ni despliegue. Relaciones: [#50](https://github.com/aldo80st/xps13-9345-ubuntu-arm64/issues/50) (EC/PMIC/thermal), [#58](https://github.com/aldo80st/xps13-9345-ubuntu-arm64/issues/58) (compatibilidad transversal), [PR #59](https://github.com/aldo80st/xps13-9345-ubuntu-arm64/pull/59) (núcleo inicial).

## ¿Es software determinista o instrucciones para agentes?

**Es un sistema híbrido con núcleo determinista y un plano de agentes no privilegiado.** No es una colección libre de prompts ni un agente al que se conceda poder ilimitado sobre el equipo. El núcleo procesa estados y aplica reglas verificables; los agentes investigan incertidumbres y redactan propuestas. Los cambios sensibles pasan por un gate explícito fuera del modelo.

| Plano | Función | Estado 2026-11-21 | Permiso máximo |
| --- | --- | --- | --- |
| Sonda `collect` | Leer sysfs y contadores allowlist; producir snapshot JSON versionado | **IMPLEMENTADO** | lectura puntual |
| Comparador `compare` | Identificar variaciones y avisos; no inferir causalidad | **IMPLEMENTADO** | cálculo sin cambios |
| Smoke tests | Reproducir fixtures independientes de datos privados | **IMPLEMENTADO** (H.264 CPU/Iris y pruebas de privacidad) | temporales |
| Motor de políticas | Validar calidad de datos, reglas por componente y rutas NO_GO/REVIEW_REQUIRED | **POR DESARROLLAR**; `compare` hoy solo garantiza `REVIEW_REQUIRED` | recomendar, jamás autorizar |
| Coordinador Paseo | Despachar una investigación a agente existente sin duplicar issues/sesiones | **POR INTEGRAR**; no existe despacho desde las sondas | tareas no privilegiadas |
| Agentes Claude/Codex | Proponer diagnóstico, parches y pruebas, revisión cruzada | **EJECUCIÓN MANUAL AISLADA** disponible; orquestación automatizada no implementada | sandbox / PR |
| Adopción | Instalar, habilitar, retirar o revertir corrección en hardware | **NO_IMPLEMENTADO / NO_AUTORIZADO** | aprobación humana por cambio |

## Flujo de estados propuesto

1. **OBSERVAR**: un operador, CI o futuro servicio opt-in ejecuta las sondas sobre un snapshot mínimo, jamás entrega logs crudos a un agente.
2. **VALIDAR ESQUEMA**: rechazo por datos ausentes/invalidables, fecha o versión incompatibles; sin suponer que falta de eventos = éxito.
3. **COMPARAR**: regla pura `f(snapshot_anterior, snapshot_actual, politica_versionada) -> hallazgos`; evidencia tipo `OBSERVADO` y explicitación de `NO_VERIFICADO`.
4. **DESPACHAR**: deduplicación por clave estable `(subsystem, kernel, signature, issue)`, consultar issues y tareas de Paseo antes de abrir trabajo. Si Paseo está caído, registrar el bloqueo y no crear ejecución paralela.
5. **INVESTIGAR**: agente implementador y revisor independiente trabajan en worktrees aislados, determinan fuente/ABI/versiones upstream con enlaces; las hipótesis se etiquetan `INFERIDO`.
6. **PROBAR**: fixtures, pruebas de regresión, CI, reproducción en kernel/driver exacto y evidencia de rollback. Un test PASS de V4L2 **no** declara solucionado Chrome VA-API.
7. **DECIDIR**: salida conservadora `NO_GO | ESPERAR_UPSTREAM | REVIEW_REQUIRED`; `ADOPTAR` solo con pruebas en dispositivo requeridas más autorización específica separada.
8. **RECONCILIAR**: PR/issue, commit SHA, resultados de pruebas y notas de riesgo; nunca cerrar automáticamente hallazgos de otra autoridad, especialmente #21.

## Contrato de seguridad no negociable

- No acceso a sudo, credenciales, PIN, MOK, claves de recuperación BitLocker, valores secretos ni conexiones automáticas a terceros desde una sonda.
- Ningún agente puede modificar host de producción, kernel, EFI/GRUB, firmware/BIOS, configuración de red, EC/PMIC o suspend/resume por inferencia o mera CI verde.
- **Evidencia mínima**: solo métricas allowlist; nunca URL de stream o datos personales; reportes públicos se redactan y revisan.
- Si la CI falla, falta snapshot previo, el reloj es incoherente, un subproceso supera cuota o se pierde comunicación con Paseo: **fail-closed** (alertar, no actuar).
- Toda intervención física debe incorporar rollback demostrado y aprobación explícita. Un merge de GitHub jamás activa automáticamente un cambio de arranque.

## Vías de ejecución y aceptación

**Ahora (manual, sin instalación):**
```sh
python3 scripts/xps_val01_collect.py
bash scripts/xps_val01_video_smoke.sh
python3 -m unittest discover -s tests -p 'test_xps_val01.py' -v
```

Para `compare` se necesitan **dos snapshots JSON**. Guardar snapshots es opt-in del usuario y requiere decidir retención y ubicación privada; el recolector solo escribe stdout y no crea archivos.

**Siguiente entrega M1 (propuesta):** añadir evaluador de política JSON versionada, validación de schema, contratos de evidencia y pruebas de regresión para reglas de Iris/VA-API, SCMI, EVDI, PMIC y energía. Criterio: entradas idénticas producen las mismas decisiones de reglas; ninguna entrada concede por sí sola permisos de escritura en host.

**M2 (propuesta):** integración Paseo de solo lectura con recuperación/deduplicación antes de despachar, entradas redactadas, resultados en issues y PR. Criterio: una incidencia = un hilo de ejecución; daemon no disponible -> se detiene la delegación.

**M3 (propuesta):** CI reproducible y evaluación de candidatos upstream aislados con matriz exacta de versiones, parches y rollback. `GO-LAB` no equivale a `GO-HOST`.

**M4 (propuesta):** observación continua opcional con quota y mecanismo de desinstalación, solo después de revisar el impacto y obtener autorización específica. No se despliega por defecto.

## Ejemplos de reglas (conceptuales; no implementadas todavía)

| Evidencia observable | Clasificación automática prevista | Acción permitida |
| --- | --- | --- |
| Iris V4L2 H.264 PASS + Chrome `vaInitialize` ERROR | `INTEGRACION_USUARIO_PENDIENTE` | preparar ensayo aislado de adaptador VA-API |
| Solo `FFmpegVideoDecoder` y stream `DEMUXER_UNDERFLOW` | `CAUSA_NO_DEMOSTRADA` | medir origen/segmentos/red, sin declarar ISP ni GPU culpables |
| Módulo EC ausente en 7.3.0-11 y reinicio histórico | `CORRELACION_NO_CAUSAL` | comparar journal de boots de forma acotada, sin cargar EC |
| Cambio de kernel + menos políticas SCMI | `POSIBLE_REGRESION` | bloquear adopción hasta revisión del ABI/config |
| D6000 conectado, dos pantallas @60 Hz | `PANTALLAS_ENUMERADAS` | no inferir que no hay jitter de compositor |

## Criterios para llamar a la herramienta «operativa»

Se requerirá **por lo menos**: snapshots válidos y repetibles, reglas versionadas probadas, manejo de fallos y privacidad, evidencia de CI, control de acciones/autoridad, deduplicación Paseo verificable y mecanismo claro para desactivar cualquier observador persistente. Hasta cumplirlo el producto es un **toolkit de diagnóstico en evolución**, no un agente autónomo de reparación.
