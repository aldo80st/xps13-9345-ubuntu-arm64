#!/bin/bash
# Pruebas sin root en un árbol simulado.
cd "$(dirname "$0")"; P=$PWD/root; T=$P/usr/lib/xps-gpio65/gpio65-dtb; export XPS_ROOT; XPS_ROOT=$(mktemp -d); trap 'rm -rf "$XPS_ROOT"' EXIT
Q=/boot/dtbs/7.3.0-15-generic/qcom; N=7.4.0-3-generic; O=7.3.0-15-generic; PIN=/soc@0/pinctrl@f100000; f=0
ok(){ if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; f=1; fi; }
mk(){ local d=$XPS_ROOT/boot/dtbs/$1/qcom; rm -rf "$d"; mkdir -p "$d" "$XPS_ROOT/lib/modules/$1/updates/dkms"; echo x >"$XPS_ROOT/boot/vmlinuz-$1"; echo x >"$XPS_ROOT/boot/initrd.img-$1"; touch "$XPS_ROOT/lib/modules/$1/updates/dkms/dell-xps-ec.ko.zst"; cp $Q/x1e80100-dell-xps13-9345.dtb "$d/"; cp $Q/xps13-9345-ec-v9.dtb "$d/"; D=$d; }
ent(){ XPS_TOOL=$T GRUB_DEVICE_UUID=00000000-0000-4000-8000-000000000000 $P/etc/grub.d/47_xps_gpio65_auto; }
def(){ ent | grep -B0 -A6 -- "--id 'xps-gpio65-auto'" | grep -o 'vmlinuz-[^ ]*'; }
ok "sin kernels: sin entradas" '[[ -z $(ent) ]]'
mk $O; $T generar $O
ok "idéntico al DTB que ya arrancó" 'cmp -s $D/xps13-9345-gpio65-auto.dtb $Q/xps13-9345-ec-v9-gpio65.dtb'
mk $N; $T generar $N
ok "kernel nuevo pasa a predeterminado" '[[ $(def) == vmlinuz-$N && $(ent | grep -c ^menuentry) == 2 ]]'
ent > $XPS_ROOT/g; ok "sintaxis GRUB" 'grub-script-check $XPS_ROOT/g'
malo(){ ok "$1: falla, retira el DTB y sigue el kernel anterior" '! $T generar $N 2>/dev/null && [[ ! -e $D/xps13-9345-gpio65-auto.dtb && $(def) == vmlinuz-$O ]]'; mk $N; $T generar $N >/dev/null; }
fdtput -t i $D/xps13-9345-ec-v9.dtb $PIN gpio-reserved-ranges 44 4 80 4 238 1; malo "rangos distintos"
rm $D/xps13-9345-ec-v9.dtb; malo "sin DTB EC"
rm $XPS_ROOT/lib/modules/$N/updates/dkms/*; malo "sin módulo EC"
echo basura > $D/xps13-9345-ec-v9.dtb; malo "DTB corrupto"
rm $D/x1e80100-dell-xps13-9345.dtb; malo "sin DTB de Ubuntu"
touch -d '1 hour ago' $D/xps13-9345-ec-v9.dtb; malo "DTB EC viejo"
fdtput -t s $D/xps13-9345-ec-v9.dtb $PIN/ec-int-n-state pins gpio65; malo "pin ya usado"
fdtput -t s $D/xps13-9345-ec-v9.dtb /soc@0/geniqup@8c0000/i2c@880000 status okay; malo "i2c16 encendido"
fdtput -t x $D/xps13-9345-ec-v9.dtb /soc@0/geniqup@bc0000/i2c@b94000/embedded-controller@3b reset-gpios $(fdtget -t x $D/xps13-9345-ec-v9.dtb $PIN phandle) 41 1; malo "reset-gpios en el 65"
fdtput -d $D/xps13-9345-ec-v9.dtb $PIN gpio-reserved-ranges; malo "sin rangos"
cp $D/xps13-9345-gpio65-auto.dtb $D/x1e80100-dell-xps13-9345.dtb; rm $D/xps13-9345-ec-v9.dtb
ok "Ubuntu ya trae EC y GPIO65" '$T generar $N >/dev/null && cmp -s $D/x1e80100-dell-xps13-9345.dtb $D/xps13-9345-gpio65-auto.dtb'
rm $XPS_ROOT/boot/initrd.img-$N; ok "sin initrd no es arrancable" '[[ $(def) == vmlinuz-$O ]]'
exit $f
