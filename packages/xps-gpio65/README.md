# xps-gpio65

Fuente del paquete local 1.0 instalado en la XPS desde el 19-dic-2026. Para cada kernel que
instala apt genera un DTB con el nodo del EC (v9) y GPIO65 reservado, comprueba que no cambió
nada más y deja ese kernel como predeterminado. Si algo no cuadra, el arranque anterior no cambia.

**Estado (22-dic-2026):** Ubuntu ya incluye la reserva de GPIO65 desde `linux 7.3.0-23.23`.
Su DTB, extraído de `linux-modules-7.3.0-23-generic`, es idéntico bit a bit al candidato del
[PR #66](https://github.com/aldo80st/xps13-9345-ubuntu-arm64/pull/66):

| DTB de Ubuntu | SHA-256 | `gpio-reserved-ranges` |
| --- | --- | --- |
| 7.3.0-15 | `b9f09976…250705a` | `44 4 76 4 238 1` |
| 7.3.0-23 | `4a6d1851…549597b` | `44 4 76 4 65 1 238 1` |

Desde 7.3.0-23 el paquete solo hace falta por el EC, que Ubuntu todavía no trae. Cuando el DTB
y el módulo del EC vengan de Ubuntu, se puede quitar con `sudo apt purge xps-gpio65`.

GPIO65 **no resolvió los reinicios**: hubo un corte el 20-dic con el pin reservado. La causa
sigue abierta en #50 y #52.

Pruebas, sin root y en la XPS (usan los DTB de `/boot/dtbs/7.3.0-15-generic`): `bash pruebas.sh`.
Construir: `dpkg-deb --root-owner-group --build root xps-gpio65_1.0_arm64.deb`.
Depende de `/usr/local/sbin/xps-ec-dtb-sync.sh` y del módulo DKMS `dell-xps-ec`, que no están aquí.
