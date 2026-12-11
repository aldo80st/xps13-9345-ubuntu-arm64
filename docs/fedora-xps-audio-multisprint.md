# XPS 13 9345 / Fedora: multisprint de audio interno

Seguimiento: #4 (audio), #58 (compatibilidad ARM64), PR #67 (evidencia). Reutiliza el [perfil Fedora](fedora-xps-9345.md). No reabre el P0 en pausa de #50 ni incorpora EC, hibernación, cámara, BIOS o firmware.

El objetivo es confirmar reproducción interna y micrófono en Fedora con reversión demostrable, sin sustituir el arranque original. «Validado offline» no significa «seguro para arrancar» ni «audio reparado».

| Sprint | Entrega | Puerta de salida | Estado |
| --- | --- | --- | --- |
| S1 — Diagnóstico y build | Fuente exacta, DTB de control idéntico al RPM, candidato Dell y módulo correspondiente | Esquemas limpios con control negativo; mapa de canales comprobado; mismo `vermagic` | Cerrado offline: 12 casos, sin diagnósticos en el DTB, sin BTF en el módulo |
| S2 — Ensamble y prerrequisitos de reversión | Resolución del módulo en un árbol aislado, round-trip de secciones PE, inventario de rutas de recuperación | El contenedor devuelve los tres insumos sin cambios; para pasar al equipo, initramfs real y medio separado verificados | Ensamble cerrado offline; initramfs, BLS/GRUB y ESP requieren lectura privilegiada; no hay medio de prueba confirmado |
| S3 — Arranque aislado y aceptación | Un único arranque manual desde un medio separado; primero identificación y probe, luego escucha | Fedora original disponible sin el medio; confirmar DT activo y módulo; ALSA/HiFi presentes; canales y micrófono a volumen bajo sin nuevos fallos relevantes | No ejecutado. Requiere autorización explícita, acceso físico y superar S2 |
| S4 — Repetición y cierre | Prueba repetible y evidencia mínima para Fedora/upstream | Segundo ciclo en frío, reversión al Fedora original, evidencia anonimizada y decisión sobre empaquetado. Si hay fallos, documentar la primera capa que falla y volver a S1/S2 | No ejecutado; depende de S3 |

## S2: evidencia ejecutada sin privilegios

- El arranque actual usa Fedora/GRUB y la imagen instalada `vmlinuz-7.3.8-300.fc45.aarch64` es un cargador PE con `.linux` y múltiples `.dtbauto`. Se copió a scratch y se extrajo el kernel EFI interno; no se anidó el cargador Fedora ni se alteró su imagen en `/boot`. SHA-256 del kernel interno: `b81587cbfd18cb3ae388f85660691adc356520b22d81622daab7abfb0b5b3648`.
- Se copiaron los módulos a un árbol privado, se añadió el módulo Dell en `updates/` y se regeneraron índices con `depmod -b`. Control negativo: en el árbol original no resuelve `of:N*T*Cdell,xps13-9345-sndcard`. En el árbol aislado, `modprobe -C /dev/null -d <raíz-privada> -S 7.3.8-300.fc45.aarch64 --show-depends <alias>` mostró 13 inserciones previstas y seleccionó `updates/snd-soc-x1e80100.ko`. No se cargó ningún módulo.
- Con `ukify` y stub ARM64 de RPMs Fedora `262.2-1.fc45` verificados, se construyó un PE de laboratorio con `.linux`, `.dtb` explícita y `.initrd` sintética. `ukify inspect`, `objcopy` y `cmp` confirmaron que las tres secciones recuperan sus insumos byte por byte; `cpio` recuperó el módulo correcto. SHA-256 del contenedor: `e4db85e0d76d0892ed4a0681e4bf42658455e9e06c5c764008be225b4a54d4ad`. Es deliberadamente **no arrancable**: no contiene `/init`, no contiene el initramfs Fedora y no se distribuye como artefacto de instalación. No se validó que el firmware real acepte o respete el DT bajo este método.
- `efibootmgr` en modo lectura confirmó la entrada Fedora en uso. El usuario de la sesión no puede leer el initramfs real, las entradas BLS, el entorno GRUB ni la ESP. No se pudo verificar el arranque de respaldo ni generar una imagen arrancable con los insumos reales. No se cambió UEFI, Secure Boot, GRUB, módulos instalados ni el arranque por defecto. En el sistema activo siguen ausentes `/sound` y la tarjeta ALSA.

## Gates S2 → S3

1. Pedir autorización específica para leer el initramfs y metadatos de arranque con privilegios, y por separado para preparar y arrancar un medio de prueba. No modificar `BootOrder`, entradas GRUB/BLS, ESP interna ni archivos del kernel instalado como parte del piloto. Preferir un medio removible y el menú UEFI manual; descartar la ruta si el equipo o las políticas de arranque no la admiten.
2. Revisar el arranque Fedora actual, el kernel alternativo y qué método conserva la cadena de arranque tal como está; no alterar Secure Boot. Confirmar espacio/medio, acceso físico, arranque Fedora sin el medio y disponibilidad de recuperación si la configuración de arranque lo exige. No publicar línea de comandos completa, identificadores de disco ni contenido del initramfs.
3. Construir el candidato real solo después del inventario: usar el mismo kernel, datos de arranque requeridos por el host, DTB validado y un initramfs que realmente resuelva y cargue el módulo Dell y dependencias. Confirmar `/init`, dependencias de almacenamiento y firmware, hashes, selección del módulo antes de cambiar a la raíz real y que los insumos de Fedora original quedaron intactos. El PE sintético no satisface ninguno de esos requisitos operativos.

## S3/S4: protocolo y parada

- Antes de reproducir, identificar `uname -r`, `/sys/firmware/devicetree/base/sound/compatible`, el módulo cargado y sus metadatos, `/proc/asound/cards`, `wpctl status` y los mensajes del arranque sobre ASoC, LPASS, SoundWire y PA. Ante arranque incompleto, identidad no verificable, probe fallido o errores de bus/amplificador, no reproducir.
- Verificar HiFi y comenzar con muestras breves a volumen bajo. Confirmar izquierda/derecha por escucha y, cuando la prueba y los controles lo permitan, los cuatro canales por separado; probar captura de micrófono brevemente. Detener ante distorsión, silencio en un canal, temperatura anómala o nuevos fallos de bus/amplificador. No subir ganancia ni desactivar protecciones para obtener un resultado favorable.
- Apagar y retirar el medio para volver al Fedora original; verificar arranque y estado base antes de repetir. Documentar exactamente qué casos pasaron. Si falla una capa, conservar los logs y cambiar solo esa capa en la siguiente revisión. No cerrar #4 por el mero registro de una tarjeta ni promover una imagen como arranque normal en este piloto.
