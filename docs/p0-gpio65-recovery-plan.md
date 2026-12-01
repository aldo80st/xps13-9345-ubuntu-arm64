# P0 — Plan de prueba y recuperación del DTB GPIO65 (un solo arranque)

**Estado:** `PLAN_READY` / `NOT_RUN`. Nada de esto se ha ejecutado. Cada paso con
`sudo` necesita la aprobación específica de Aldo (AGENTS.md, «Límites»).
Candidato y build: [p0-gpio65-dtb-patch.md](p0-gpio65-dtb-patch.md).

## Estado actual del XPS (leído sin privilegios, 30-nov-2026 20:55 CST)

| Dato | Valor |
|---|---|
| Kernel | `7.3.0-11-generic` aarch64 |
| `/boot/dtb` → `dtbs/7.3.0-11-generic/qcom/x1e80100-dell-xps13-9345.dtb` | `b9f09976…250705a` (stock) |
| `…/x1e80100-dell-xps13-9345.dtb.bak` | `b9f09976…250705a` (copia idéntica) |
| DT vivo `/proc/device-tree/soc@0/pinctrl@f100000/gpio-reserved-ranges` | `44 4 76 4 238 1` (sin GPIO65) |
| Cmdline | `… clk_ignore_unused pd_ignore_unused cma=128M efi=noruntime quiet splash …` (sin `stubble.*`) |
| GRUB | `GRUB_DEFAULT=0`, menú visible 5 s (`/etc/default/grub.d/99-xps-ec-default.cfg`) |
| `grubenv` | `next_entry=` vacío |
| Disco | Windows en `nvme0n1p3` (NTFS; el 1-dic udev la detecta como `ntfs` normal, no `BitLocker`), Ubuntu en `nvme0n1p6` (ext4, sin cifrar), ESP `nvme0n1p1` |
| Entrada antigua | `/etc/grub.d/42_xps_ec_test` apunta a kernel **-10** y DTB EC v8; no usar ni tocar |

Compilación nativa en el XPS (sin root, `~/.local/state/xps-health/gpio65-native-20261130`):
`SHA256SUMS` idéntico al de referencia (stock `b9f09976…`, candidato `4a6d1851…`,
`semantic.diff` `a0a041d0…`).

## Antes de empezar (Aldo)

1. **BitLocker:** el 1-dic-2026 Aldo indicó que Windows ya no está bloqueado, y desde Linux
   `nvme0n1p3` aparece como `ntfs` normal (sin firma `BitLocker`). Si sigue así, la clave ya no
   es requisito. Conviene confirmarlo en Windows (`manage-bde -status C:` → «Totalmente
   descifrado»). Si el descifrado no hubiera terminado, la clave sigue siendo necesaria. El plan no toca la partición de Windows ni
   el binario EFI de GRUB/shim, solo `grub.cfg` y un DTB en `/boot`. El riesgo de que
   BitLocker pida la clave es bajo, pero no es cero si Windows arranca encadenado desde GRUB.
2. Batería por encima del 50 %. **Una sola variable a la vez** (ver «Orden de pruebas»).
3. Estar frente al equipo durante el primer arranque.

## Orden de pruebas: dock D6000 vs GPIO65

Los 5 cortes abruptos registrados (28-nov 23:57, 29-nov 18:16 y 18:24, 1-dic 00:34 y 00:53 CST)
ocurrieron con el D6000 conectado. Desde el 1-dic por la tarde el XPS está **sin dock**. Si se
aplica GPIO65 a la vez que se quita el dock, cambian dos variables y no se sabrá cuál ayudó.

1. **Línea base sin dock, DTB stock, con el cargador original de Dell** (o solo batería):
   48–72 h de uso normal. El 1-dic por la tarde el XPS estaba sin dock pero con la batería
   externa USB que ha provocado fallos de pantalla; esa fuente es otra variable, así que no
   cuenta como línea base y **no se aplica GPIO65 con ella conectada**.
2. Si **hay** cortes sin dock → el dock no es condición necesaria; aplicar GPIO65 sin dock.
3. Si **no hay** cortes sin dock → reconectar el D6000 y aplicar GPIO65 con dock, para ver si
   el parche evita los cortes asociados al dock.

## Pasos (requieren `sudo`; no ejecutar sin aprobación)

```bash
W=~/.local/state/xps-health/gpio65-native-20261130/out
cd "$W" && sha256sum -c SHA256SUMS                       # debe dar OK x3

# 1) Copiar el candidato junto al stock, SIN reemplazarlo
sudo install -m 0644 candidate.dtb /boot/dtbs/7.3.0-11-generic/qcom/xps13-9345-gpio65.dtb
sha256sum /boot/dtbs/7.3.0-11-generic/qcom/xps13-9345-gpio65.dtb   # 4a6d1851…

# 2) Entrada GRUB manual (no cambia el arranque predeterminado)
sudo tee /etc/grub.d/43_xps_gpio65 >/dev/null <<'EOF'
#!/bin/sh
exec tail -n +3 "$0"
# P0 GPIO65-only trial. Manual/one-boot only; default stays Ubuntu stock.
menuentry 'Ubuntu XPS 13 9345 GPIO65 reservado (prueba)' --class ubuntu --class gnu-linux --id 'xps-gpio65-7.3.0-11' {
    insmod part_gpt
    insmod ext2
    search --no-floppy --fs-uuid --set=root ee8e1fee-e53d-401f-94b8-771035173e9b
    linux /boot/vmlinuz-7.3.0-11-generic root=UUID=ee8e1fee-e53d-401f-94b8-771035173e9b ro clk_ignore_unused pd_ignore_unused cma=128M efi=noruntime quiet splash console=tty0 crashkernel=2G-4G:320M,4G-32G:512M,32G-64G:1024M,64G-128G:2048M,128G-:4096M stubble.dtb_override=false xps_gpio65_trial=20261130
    initrd /boot/initrd.img-7.3.0-11-generic
    devicetree /boot/dtbs/7.3.0-11-generic/qcom/xps13-9345-gpio65.dtb
}
EOF
sudo chmod 0755 /etc/grub.d/43_xps_gpio65
sudo update-grub
sudo grep -n "xps-gpio65-7.3.0-11\|^set default" /boot/grub/grub.cfg   # default sigue en "0"

# 3) Un solo arranque con el candidato; el siguiente vuelve solo al stock
sudo grub-reboot 'xps-gpio65-7.3.0-11'
grub-editenv list                     # next_entry=xps-gpio65-7.3.0-11
sudo reboot
```

`grub-reboot` funciona con `GRUB_DEFAULT=0`: el `00_header` del XPS aplica `next_entry`
sin condiciones y lo borra en ese mismo arranque (comprobado leyendo `/etc/grub.d/00_header`;
`/boot` está en la raíz ext4, así que GRUB puede escribir `grubenv`).

`stubble.dtb_override=false` copia lo que hizo la entrada EC (`42_xps_ec_test`) para que
se use el DTB externo de GRUB y no uno embebido. La verificación del paso 4 confirma cuál
se cargó de verdad.

## Verificación tras el arranque de prueba (sin privilegios)

```bash
grep -o 'xps_gpio65_trial=[0-9]*' /proc/cmdline        # marca presente
od -An -tu4 --endian=big /proc/device-tree/soc@0/pinctrl@f100000/gpio-reserved-ranges
#   esperado: 44 4 76 4 65 1 238 1   (si sale sin 65, el DTB externo NO se usó: abortar)
journalctl -k -b | grep -iE 'pinctrl|tlmm|gpio.*65' | head
grub-editenv list                                       # next_entry vacío otra vez
```

Si la verificación pasa, la observación sigue la condición elegida en «Orden de pruebas»,
monitor `xps-power-display` activo y comparación contra los 3 reinicios del 28/29-nov.
El arranque **predeterminado sigue siendo el stock**. Cada nuevo arranque con el candidato
necesita otro `grub-reboot` (o elegirlo en el menú). Hacerlo predeterminado es otra
decisión, aparte de esta.

## Recuperación

| Situación | Qué hacer |
|---|---|
| Arranca pero algo falla | Reiniciar normal: `next_entry` ya se consumió y vuelve el stock. |
| Se cuelga al arrancar | Mantener el botón de encendido ~10 s, encender, y en el menú GRUB (5 s) elegir la primera entrada «Ubuntu». |
| No enciende tras el apagado forzado | Es el síntoma que describe el parche upstream cuando se mueve el reset del EC. Cargador desconectado, mantener el botón 30 s; si sigue, desconectar la batería interna (manual de servicio Dell 9345). No debería pasar: el candidato **impide** tocar esa línea. |
| Windows pide la clave BitLocker | Solo si el cifrado sigue activo: introducir la clave; no afecta a Ubuntu. |
| Quitar la prueba por completo | `sudo rm /etc/grub.d/43_xps_gpio65 /boot/dtbs/7.3.0-11-generic/qcom/xps13-9345-gpio65.dtb && sudo update-grub` |

El DTB stock (`x1e80100-dell-xps13-9345.dtb` y su `.bak`) no se toca en ningún paso.

## Aviso por actualización de kernel

La entrada apunta a `7.3.0-11` fijo. Si llega un kernel nuevo, la entrada sigue
arrancando el -11 mientras exista; para el kernel nuevo habría que reconstruir el
candidato desde su fuente exacta (el script admite actualizar los pines).
