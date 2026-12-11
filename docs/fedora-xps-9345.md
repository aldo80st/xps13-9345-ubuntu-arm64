# Fedora Workstation ARM64 — Dell XPS 13 9345

Este perfil es independiente de las instrucciones para Ubuntu. No instalar DKMS, firmware, paquetes ni parches de Ubuntu para reproducirlo.

Plan y estado del piloto: [multisprint de audio interno](fedora-xps-audio-multisprint.md).

## Línea base

Evidencia del equipo: Fedora 45 Workstation, XPS 13 9345 SKU `0C69`, firmware UEFI `2.15.0`, kernel activo `7.2.11-300.fc45.aarch64`. `7.3.8-300.fc45.aarch64` estaba instalado, pero no se arrancó como parte de la prueba.

| Área | Observación |
| --- | --- |
| Wi-Fi | `nmcli` mostró Wi-Fi conectado. No se midió rendimiento. |
| Audio | `/proc/asound/cards`: `no soundcards`; `wpctl status`: `Dummy Output`. Sin `/sound` en el DT activo ni en los DTB empaquetados de los dos kernels. |
| Controlador | Ambos kernels incluyen `snd_soc_x1e80100` con alias `qcom,x1e80100-sndcard`. En el arranque observado, ADSP estaba en estado `running`; los paquetes instalados ya aportan topología Dell y perfil UCM. Ninguno de estos datos demuestra que el driver pueda inicializar los altavoces. |
| Hibernación | `/sys/power/state` anuncia `disk`, pero solo hay swap en `/dev/zram0`. No se probó hibernación. |
| DisplayLink | Secure Boot desactivado; no había dock DisplayLink. No se reprodujo el fallo de EVDI de Ubuntu. |
| Térmico | `hwmon` enumera sensores Qualcomm y NVMe. No se validó control de ventiladores ni se instalaron parches Dell EC. |

Para repetir el diagnóstico de audio, sin escribir en el host:

```sh
uname -r
cat /proc/asound/cards
wpctl status
test -d /sys/firmware/devicetree/base/sound
modinfo -F alias snd_soc_x1e80100
journalctl -k -b --no-pager -g 'ASoC|snd|lpass|q6apm|soundwire|audioreach'
```

## Compilación aislada del Device Tree (no instalable)

La base del laboratorio es Linux **vanilla** `7.3.8`, no el árbol de fuentes del RPM Fedora ni un kernel compilado completo.[1] El cambio adapta el parche de Sibi Sankar fijado en el repositorio comunitario: tres bloques aplicaron directamente y se reubicó el bloque de pinctrl/VA sin modificar su contenido.[2] El RFC de 2025 usa otro `compatible`, acompañado de cambios en ASoC, y corrige la ruta del woofer derecho; no es intercambiable con lo ensayado aquí.[3] La variante compilada conserva el alias existente en Fedora y no es una recomendación de despliegue.

Con `cpp`, `dtc`, `fdtget`, `git` y el tarball de [1], usar un directorio privado de trabajo. En el equipo se utilizaron `cpp` y `dtc` extraídos de RPM Fedora con firma verificada, sin instalarlos. Ejecutar en Bash desde la raíz de este repo:

```bash
set -euo pipefail
patch_file="$PWD/patches/fedora-lab/xps9345-speakers-linux-7.3.8.patch"
archive=$(realpath /ruta/a/linux-7.3.8.tar.xz)
work=$(mktemp -d)
cd "$work"
printf '%s  %s\n' 92e118f37ec9971bb20f91144cc5907fac4af7899f60109681ce2462e0e22eec "$archive" | sha256sum -c -
tar -xJf "$archive" linux-7.3.8/arch/arm64/boot/dts/qcom \
    linux-7.3.8/include/dt-bindings linux-7.3.8/include/uapi/linux/input-event-codes.h
src="$PWD/linux-7.3.8"
dts="$src/arch/arm64/boot/dts/qcom/x1e80100-dell-xps13-9345.dts"
build() {
    cpp -nostdinc -undef -D__DTS__ -x assembler-with-cpp \
        -I "$src/include" "$dts" > "$1.pp"
    dtc -I dts -O dtb -o "$1.dtb" "$1.pp" 2> "$1.dtc.log"
}
build baseline
if fdtget baseline.dtb /sound compatible; then
    echo 'FAIL: la base ya tiene /sound' >&2
    exit 1
fi
(cd "$src" && git apply --check "$patch_file" && git apply "$patch_file")
build candidate
test "$(fdtget candidate.dtb /sound compatible)" = qcom,x1e80100-sndcard
fdtget -l candidate.dtb /sound
for addr in 6ab0000 6b10000; do
    node="/soc@0/soundwire@$addr"
    test "$(fdtget candidate.dtb "$node" status)" = okay
    test "$(fdtget -l candidate.dtb "$node" | sort)" = $'speaker@0,0\nspeaker@0,1'
done
diff -u <(awk -F'Warning ' 'NF>1 {print $2}' baseline.dtc.log | sort) \
        <(awk -F'Warning ' 'NF>1 {print $2}' candidate.dtc.log | sort)
sha256sum baseline.dtb candidate.dtb
```

Resultado: la base no declara `/sound`; el candidato declara `qcom,x1e80100-sndcard`, enlaces WSA/VA y cuatro altavoces repartidos en dos buses SoundWire habilitados. DTC emitió las mismas 37 advertencias en ambos. El DTB candidato tiene SHA-256 `4597b1dcd695c5730aeeea860a61c4240b79f27300fc69f4fce7a44f6c1249ab`. Esto valida estructura, no compatibilidad con el paquete Fedora, registros de ALSA ni seguridad acústica.

**No instalar ni arrancar este DTB.** El parche incluido arriba es un control de laboratorio, no el candidato de seguimiento: dirige el woofer derecho a `WSA2 WSA_SPK2 OUT`, igual que el tweeter derecho.

## Seguimiento: fuente exacta de Fedora y mapa de canales

La XPS ya arrancó con `7.3.8-300.fc45.aarch64` entre ambas sesiones. Se confirmó de nuevo: el árbol activo sigue sin `/sound`, ALSA no enumera tarjetas y PipeWire solo ofrece `Dummy Output`. El arranque no fue iniciado por este laboratorio.

1. Se descargó el [SRPM de Fedora][fedora-srpm], se verificó la firma con `rpmkeys --checksig` y se confirmó el NVR `7.3.8-300.fc45`. SHA-256 del SRPM: `96159217a8463f2ed6b9b54fc62f3aab3b299d0ac7d4bb63c12b556428ac0d2b`. Se extrajo su tarball y se aplicó `patch-7.3-redhat.patch` según `kernel.spec`; `linux-kernel-test.patch` estaba vacío. Con `dtc -@`, el DTB de control fue idéntico byte por byte al DTB instalado: `d2503ef5af6a8342be98d7f0d2d6f1e016df4313b16337c5213f61332bc4f4aa`.
2. En lugar de apilar cambios sobre el control antiguo, se aplicó desde la base Fedora la [serie comunitaria de seis parches, revisión fijada][series], comprobando `git apply --check` antes de cada uno. El nuevo DTB declara `dell,xps13-9345-sndcard`, conecta el woofer derecho a `WSA2 WSA_SPK1 OUT` y mantiene el tweeter derecho en `WSA2 WSA_SPK2 OUT`. El hash del DTB es `27d7308a1d8cd9222e0e4d224bc5be62b6ccbe7d5b8c9b10a0416fe94a296f06`. No añadió advertencias de DTC. `dt-validate` no produjo diagnósticos para la base ni el candidato con los bindings del árbol parcheado; un control negativo con una propiedad inválida en `/sound` sí fue detectado.
3. Se compiló el driver ASoC modificado como módulo externo con `W=1`, GCC 16.2 y el `kernel-devel` exacto. El `.ko` declara el alias Dell y su `vermagic` coincide con el módulo de Fedora. No se generó BTF por falta del `vmlinux` correspondiente y no se cargó el módulo. Se ejecutó la función real de mapeo en un arnés aislado: 12 casos pasaron (configuración genérica y Dell, tamaños de 0 a 5, códigos de error y límites de escritura). Para cuatro canales, Dell produce `FR,RB,FL,LB`; de uno a tres conserva el mapa genérico.
4. El código fuente del códec WSA884x de Fedora coincide con el del tarball incluido en su SRPM y no contiene la recuperación PA downstream señalada en el [reporte de Omarchy][codec]. No se añadió el reemplazo de códec de esa otra distribución; el reporte tampoco demuestra que Fedora esté libre de fallos SoundWire al reproducir.

**Decisión:** el DTB de seguimiento y el módulo pasan las comprobaciones offline, pero no constituyen una imagen de arranque validada. Para una prueba física, preparar una entrada de arranque separada y seleccionable una sola vez que cargue juntos el DTB y el módulo del mismo kernel, comprobar que Fedora original sigue disponible como opción de recuperación y obtener autorización antes de tocar el arranque o reiniciar. Validar primero ALSA y HiFi, luego canales y micrófono a volumen bajo. Detenerse ante errores SoundWire/PA, distorsión o inicialización fallida. No hay aceptación física ni prueba de protección de altavoces. Seguimiento: #4 y #58.

[fedora-srpm]: https://dl.fedoraproject.org/pub/fedora/linux/updates/45/Everything/source/tree/Packages/k/kernel-7.3.8-300.fc45.src.rpm
[series]: https://gist.github.com/42lizard/9acc6ba15a263ba392d162bc0c3c6d5f/e7a6dd9ed3cf560cd863f20f9cbc3c5c8e519885
[codec]: https://github.com/omacom/omarchy-pkgs/issues/2293

## Sources:

[1] [Linux kernel archives — serie 7.x](https://cdn.kernel.org/pub/linux/kernel/v7.x/)
[2] [Parche comunitario fijado en 2c5a578](https://github.com/alexVinarskis/linux-x1e80100-dell-tributo/blob/2c5a57875dc4bc62e179a785e290a91bebfde2c6/0009-arm64-dts-qcom-x1e80100-dell-xps13-9345-Add-Left-Rig.patch)
[3] [RFC 3/3 — altavoces Dell XPS 13 9345](https://lkml.iu.edu/hypermail/linux/kernel/2510.2/09943.html)
