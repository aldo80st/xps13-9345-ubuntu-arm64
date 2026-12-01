# P0 — Parche GPIO65 (reset del EC) reproducible sobre la fuente exacta

**Estado:** `LAB_REPRODUCIBLE_PASS` / `REVIEW_PENDING` / `DEPLOY_NO_GO`.
Issues: #49 (candidato), #52 (forense), #50 y #58 (rectores).

Este documento deja listo el candidato GPIO65-only para **revisión independiente**.
No autoriza instalarlo, copiarlo a `/boot`, cambiar GRUB/EFI ni reiniciar.

## Qué cambia

Una sola línea del DTS de la XPS 13 9345, idéntica byte a byte al parche upstream de
Abel Vesa (Qualcomm), *[PATCH v3 04/13] arm64: dts: qcom: x1e80100-dell-xps13-9345:
Mark the EC reset gpio as reserved* (22-sep-2026,
<https://lists.openwall.net/linux-kernel/2026/09/22/918>):

```diff
 &tlmm {
 	gpio-reserved-ranges = <44 4>,  /* SPI11 (TPM) */
 			       <76 4>,  /* SPI19 (TZ Protected) */
+			       <65 1>, /* EC reset */
 			       <238 1>; /* UFS Reset */
```

Motivo upstream: el EC usa TLMM GPIO65 como línea de reset; en algunos equipos,
conmutarla deja la máquina sin arrancar hasta desconectar la batería. Reservarla impide
que Linux la solicite o la reconfigure. **Es prevención de un reset accidental, no una
causa raíz demostrada** de los reinicios del P0.

Parche: [`patches/gpio65-ec-reset/0001-…-Mark-the-EC-reset-gpio-as-reserved.patch`](../patches/gpio65-ec-reset/0001-arm64-dts-qcom-x1e80100-dell-xps13-9345-Mark-the-EC-reset-gpio-as-reserved.patch)
(autoría y `Signed-off-by` originales conservados; nota de backport: la línea añadida es
idéntica; cambian el offset del hunk, `@@ -1093` upstream → `@@ -1319` aquí, y la línea de
contexto final, porque el diff de Ubuntu modifica este DTS).
SHA256 del parche: `21d73a64f10a5ebaa2fc5c7191efcbc7648749bef4cd2440d03d4bb06cfec70b`.

## Fuente exacta

Kernel instalado en la XPS: Ubuntu `7.3.0-11.12` (`-generic`, serie *stonking*).
Paquete fuente `linux` 7.3.0-11.12 de `ports.ubuntu.com`:

| Archivo | SHA256 |
|---|---|
| `linux_7.3.0-11.12.dsc` | `f0051fd6558bc99dd7948f2508916e22c04bac4887a5ddaa8bc3ec954416cf9d` |
| `linux_7.3.0.orig.tar.gz` | `f8d82362396a3a7373c3f6c2ae601e2fcc3d7ed81e03e6e10c76c648a4b52ed0` |
| `linux_7.3.0-11.12.diff.gz` | `ce7059a9614b93198ab3fb8e07e5a9fae6d2ff9d4d8a8370eb40ecdb206d1244` |

Los hashes de `orig` y `diff` coinciden con los que lista el `.dsc` firmado. La firma
PGP del `.dsc` es del equipo de kernel de Ubuntu; no se verificó contra su clave
(no está en el keyring del archivo). Esto es **la variante generic**: no mezclar con
el DTB `qcom-x1e` 7.3.0-31.31 (difieren en domain-idle-states de PSCI; ver #49).

## Resultados (30-nov-2026, contenedor x86_64, cross `ARCH=arm64`, DTC del árbol)

| Comprobación | Resultado |
|---|---|
| DTB stock compilado desde fuente = `/boot/dtb-7.3.0-11-generic` (y `-10`) | **PASS**, bit a bit: `b9f099763da78e71fa8a1fad18869f358cabbe5591ac1a8a4fd3122d1250705a` |
| Parche aplica con `patch --fuzz=0` y `git apply --check` | **PASS** |
| DTB parcheado = candidato offline previo (`fdtput`, 25-nov, #49) | **PASS**, bit a bit: `4a6d1851d521492edb665d895dc66ebd141931ba955b1943731821b05549597b` |
| `fdtget /soc@0/pinctrl@f100000 gpio-reserved-ranges` | stock `44 4 76 4 238 1` → candidato `44 4 76 4 65 1 238 1` (mismo orden que upstream) |
| Diff semántico `dtc -s` stock vs candidato | **PASS**: exactamente una propiedad cambia |
| Consumidores de `tlmm 65` en el DTS/dtsi | Ninguno activo. `hamoa.dtsi` lista `gpio65` en los estados `qup_i2c16`/`qup_spi16`, pero `i2c@880000` y `spi@880000` están `disabled` |
| `dtbs_check` (dtschema 2026.9) | **PASS** relativo: las mismas 2 advertencias preexistentes en stock y candidato (`tcsr` supplies, `sound channels-swapped`); el parche no añade ninguna |

Que el candidato reconstruido desde la fuente sea idéntico al generado antes con
`fdtput` cierra la brecha "candidato binario aislado, no source exacto" de #49.

## Reproducir

```bash
# Como usuario normal; el script rechaza root y rutas de sistema.
scripts/build-gpio65-dtb.sh --cache "$HOME/.cache/xps-gpio65" \
    --output "$HOME/xps-gpio65-out" --check-schema
```

Necesita `curl sha256sum realpath tar patch make gcc flex bison dtc fdtget` (y `dtschema`,
que aporta `dt-validate`, para `--check-schema`). Rechaza root y cualquier ruta que, ya
resuelta (symlinks, `/bin`→`/usr/bin`, `//`, `/./`), caiga en `/boot`, `/efi`, `/lib*`,
`/usr`, `/etc`, `/var`, `/bin` o `/sbin`. Descarga los tres archivos fijados, verifica SHA256, aplica el diff de
Ubuntu con `--fuzz=0`, compila el DTB stock y exige `b9f09976…`, aplica el parche con
`--fuzz=0`, compila el candidato y exige `4a6d1851…`, y comprueba que el diff semántico
toca solo `gpio-reserved-ranges`. Deja `stock.dtb`, `candidate.dtb`, `semantic.diff`
y `SHA256SUMS` en el directorio de salida; **no instala nada**.

`SHA256SUMS` de la ejecución de referencia:

```
b9f099763da78e71fa8a1fad18869f358cabbe5591ac1a8a4fd3122d1250705a  stock.dtb
4a6d1851d521492edb665d895dc66ebd141931ba955b1943731821b05549597b  candidate.dtb
a0a041d0b25dda0167e0ec659586f603c7a9faf82731ad76b774866aa5d452eb  semantic.diff
```

## Lista para el revisor independiente

1. Confirmar que el parche es el upstream v3 04/13 sin cambios de contenido.
2. Ejecutar el script en una máquina distinta (idealmente la XPS, sin root) y comparar
   `SHA256SUMS`.
3. Confirmar que `b9f09976…` es el DTB que realmente carga la XPS hoy
   (`/sys/firmware/fdt` o `/boot/dtb-$(uname -r)`; solo lectura).
4. Revisar que reservar GPIO65 no deja sin control ninguna función usada (no hay
   consumidores en el DTS; el driver EC v8 no está cargado).
5. Dictamen: `PASS` / `CHANGES_REQUIRED`, registrado en #49.

## Revisión independiente (1-dic-2026 UTC)

La hizo una sesión de Claude separada, sin el contexto del autor, en lugar de Codex
(no despachable). Aldo delegó esa decisión ("toma tú las decisiones", 30-nov 20:58 CST).
Reconstruyó por su cuenta y con el script. Dictamen inicial `CHANGES_REQUIRED`, solo por
el endurecimiento del script; parche y hashes **correctos**. Re-revisión de `c9a9981`: **PASS**.

- Línea añadida idéntica a upstream; stock `b9f09976…` y candidato `4a6d1851…`
  reproducidos; `SHA256SUMS` idéntico; diff semántico de una sola propiedad.
- Efecto en tiempo de ejecución (gpiolib + `pinctrl-msm.c`): GPIO65 sale de las líneas
  válidas; pedirla como GPIO, exportarla o usarla como IRQ falla, y el pinmux la rechaza.
  Linux deja de tocar el pin; el EC y el firmware no cambian. El orden de los rangos no importa.
- Corregido tras la revisión: rutas resueltas con `realpath` (antes pasaban `//boot`,
  `/./boot`, `/bin`, `/sbin` y padres con symlink), conteo del diff semántico que no
  ignora líneas vacías, `--check-schema` exige `dt-validate` y salida real, `gpgv` ya no
  oculta una firma mala, y la nota del backport menciona la línea de contexto.

El revisor no tuvo acceso al XPS. Lo siguiente lo comprobó el autor en el XPS el
30-nov-2026 hacia las 20:55 CST (solo lectura y build sin root): `/boot/dtb-7.3.0-11-generic`
= `b9f09976…`, DT vivo sin GPIO65 reservado, y la compilación nativa ARM64 dio el mismo
`SHA256SUMS`.

## Gates pendientes antes de aplicar (fuera de este PR)

- Revisión independiente (arriba).
- Plan de recuperación: entrada GRUB de un solo arranque con el DTB stock como
  predeterminado, clave de recuperación BitLocker confirmada a mano, y forma de volver
  atrás si la XPS no arranca.
- Aprobación específica de Aldo para la prueba física, con una sola variable (por
  ejemplo, sin cambiar a la vez el dock D6000 ni el cargador).

Hasta entonces: `DEPLOY_NO_GO`. El HOLD PARCIAL del P0 sigue vigente.
