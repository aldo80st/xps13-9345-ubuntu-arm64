#!/usr/bin/env bash
# P0 GPIO65: reproducible, offline-installable DTB build from the exact Ubuntu
# source of the running kernel (linux 7.3.0-11.12). Builds the stock DTB first
# and asserts it is bit-identical to the installed /boot DTB, then applies the
# GPIO65 patch with --fuzz=0 and asserts the candidate hash.
#
# This script NEVER installs anything: it refuses root and refuses any output
# path under /boot, /efi, /lib, /usr, /etc or /var. Adopting the candidate is a
# separate, gated step (independent review + BitLocker recovery plan + owner
# approval). See docs/p0-gpio65-dtb-patch.md.
set -euo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
PATCH="$ROOT/patches/gpio65-ec-reset/0001-arm64-dts-qcom-x1e80100-dell-xps13-9345-Mark-the-EC-reset-gpio-as-reserved.patch"
MIRROR=${GPIO65_MIRROR:-https://ports.ubuntu.com/ubuntu-ports/pool/main/l/linux}

# Pinned inputs (from the signed linux_7.3.0-11.12.dsc).
DSC=linux_7.3.0-11.12.dsc
DSC_SHA256=f0051fd6558bc99dd7948f2508916e22c04bac4887a5ddaa8bc3ec954416cf9d
ORIG=linux_7.3.0.orig.tar.gz
ORIG_SHA256=f8d82362396a3a7373c3f6c2ae601e2fcc3d7ed81e03e6e10c76c648a4b52ed0
DIFF=linux_7.3.0-11.12.diff.gz
DIFF_SHA256=ce7059a9614b93198ab3fb8e07e5a9fae6d2ff9d4d8a8370eb40ecdb206d1244
PATCH_SHA256=21d73a64f10a5ebaa2fc5c7191efcbc7648749bef4cd2440d03d4bb06cfec70b

# Expected outputs.
DTB_REL=arch/arm64/boot/dts/qcom/x1e80100-dell-xps13-9345.dtb
DTS_REL=arch/arm64/boot/dts/qcom/x1e80100-dell-xps13-9345.dts
STOCK_SHA256=b9f099763da78e71fa8a1fad18869f358cabbe5591ac1a8a4fd3122d1250705a
CANDIDATE_SHA256=4a6d1851d521492edb665d895dc66ebd141931ba955b1943731821b05549597b
STOCK_RANGES='44 4 76 4 238 1'
CANDIDATE_RANGES='44 4 76 4 65 1 238 1'
TLMM=/soc@0/pinctrl@f100000

die() { local rc=$1; shift; echo "build-gpio65-dtb: $*" >&2; exit "$rc"; }
usage() {
    echo 'usage: build-gpio65-dtb.sh --cache DIR --output NEW_DIR [--check-schema] [--jobs N]' >&2
}
CACHE= OUTPUT= SCHEMA=0 JOBS=${JOBS:-$(nproc 2>/dev/null || echo 2)}
while (($#)); do
    case "$1" in
        --help|-h) usage; exit 0;;
        --check-schema) SCHEMA=1; shift;;
        --cache|--output|--jobs)
            (($# >= 2)) && [[ -n $2 && $2 != --* ]] || { usage; exit 2; }
            case "$1" in --cache) CACHE=$2;; --output) OUTPUT=$2;; --jobs) JOBS=$2;; esac
            shift 2;;
        *) usage; exit 2;;
    esac
done
[[ -n $CACHE && -n $OUTPUT ]] || { usage; exit 2; }
[[ $JOBS =~ ^[0-9]+$ ]] || die 2 'invalid --jobs'
(( EUID != 0 )) || die 3 'refusing to run as root'
SYSTEM_DIRS=(/boot /efi /lib /lib64 /usr /etc /var /bin /sbin)
safe_path() {
    [[ $1 =~ ^/[A-Za-z0-9._/+@-]+$ ]] || die 3 "unsafe absolute path: $1"
    [[ /$1/ != */../* && /$1/ != */./* && $1 != *//* ]] || die 3 "unsafe absolute path: $1"
    # Check both the literal path and the fully resolved one (symlinked parents,
    # /bin -> /usr/bin, etc.) against every system dir and its resolved target.
    local real d rd
    real=$(realpath -m -- "$1") || die 3 "cannot resolve path: $1"
    for d in "${SYSTEM_DIRS[@]}"; do
        rd=$(realpath -m -- "$d")
        case "$1/" in "$d"/*|"$rd"/*) die 3 "refusing system path: $1";; esac
        case "$real/" in "$d"/*|"$rd"/*) die 3 "refusing system path: $1 -> $real";; esac
    done
}
safe_path "$CACHE"; safe_path "$OUTPUT"
CACHE=$(realpath -m -- "$CACHE"); OUTPUT=$(realpath -m -- "$OUTPUT")
[[ ! -e $OUTPUT ]] || die 3 'output must not exist'
for tool in curl sha256sum realpath tar patch make gcc flex bison dtc fdtget; do
    command -v "$tool" >/dev/null || die 4 "missing tool: $tool"
done
if ((SCHEMA)); then
    command -v dt-validate >/dev/null || die 4 'missing tool: dt-validate (pip install dtschema)'
fi

check_sha() { [[ $(sha256sum "$1" | cut -d' ' -f1) == "$2" ]] || die 5 "SHA256 mismatch: $1"; }

check_sha "$PATCH" "$PATCH_SHA256"
mkdir -p -- "$CACHE"
for pair in "$DSC:$DSC_SHA256" "$ORIG:$ORIG_SHA256" "$DIFF:$DIFF_SHA256"; do
    f=${pair%%:*} h=${pair#*:}
    if [[ ! -f $CACHE/$f ]]; then
        curl -fsSL --retry 3 -o "$CACHE/$f.part" "$MIRROR/$f"
        mv -- "$CACHE/$f.part" "$CACHE/$f"
    fi
    check_sha "$CACHE/$f" "$h"
done
# The .dsc carries the archive checksums; check they agree with our pins.
grep -q " $ORIG_SHA256 [0-9]* $ORIG\$" "$CACHE/$DSC" || die 5 '.dsc does not list pinned orig hash'
grep -q " $DIFF_SHA256 [0-9]* $DIFF\$" "$CACHE/$DSC" || die 5 '.dsc does not list pinned diff hash'
# Trust rests on the pinned SHA256 values and on rebuilding the installed /boot
# DTB bit-for-bit. The .dsc PGP signature (Ubuntu kernel team key
# 39D301AC5273897591E5EFAB91D86A5B641A0426) is reported, never silently assumed.
if command -v gpgv >/dev/null && [[ -r /usr/share/keyrings/ubuntu-archive-keyring.gpg ]]; then
    if gpg_out=$(gpgv --keyring /usr/share/keyrings/ubuntu-archive-keyring.gpg "$CACHE/$DSC" 2>&1); then
        echo 'gpgv: .dsc signature OK'
    elif grep -q 'BAD signature' <<<"$gpg_out"; then
        die 5 'gpgv: BAD .dsc signature'
    else
        echo "gpgv: .dsc signature NOT verified (informational): $(grep -m1 -o 'No public key\|Can.t check signature.*' <<<"$gpg_out" || echo unknown)"
    fi
else
    echo 'gpgv: .dsc signature NOT verified (gpgv or keyring missing)'
fi

mkdir -p -- "$OUTPUT"
SRC="$OUTPUT/src"
mkdir -- "$SRC"
tar -xzf "$CACHE/$ORIG" -C "$SRC" --strip-components=1
(cd "$SRC" && gzip -dc "$CACHE/$DIFF" | patch -p1 -s --fuzz=0)

build() {
    make -C "$SRC" -s ARCH=arm64 defconfig >/dev/null
    local extra=()
    ((SCHEMA)) && extra=(CHECK_DTBS=y)
    make -C "$SRC" -s ARCH=arm64 -j"$JOBS" "${extra[@]}" \
        "${DTB_REL#arch/arm64/boot/dts/}" >"$OUTPUT/$1.build.log" 2>&1 \
        || { cat "$OUTPUT/$1.build.log" >&2; die 6 "build failed: $1"; }
    cp -- "$SRC/$DTB_REL" "$OUTPUT/$1.dtb"
}

build stock
check_sha "$OUTPUT/stock.dtb" "$STOCK_SHA256"
[[ $(fdtget -t u "$OUTPUT/stock.dtb" "$TLMM" gpio-reserved-ranges) == "$STOCK_RANGES" ]] \
    || die 7 'stock ranges unexpected'

(cd "$SRC" && patch -p1 -s --fuzz=0 <"$PATCH")
build candidate
check_sha "$OUTPUT/candidate.dtb" "$CANDIDATE_SHA256"
[[ $(fdtget -t u "$OUTPUT/candidate.dtb" "$TLMM" gpio-reserved-ranges) == "$CANDIDATE_RANGES" ]] \
    || die 7 'candidate ranges unexpected'

# Semantic diff: exactly one changed line, the gpio-reserved-ranges property.
dtc -q -I dtb -O dts -s "$OUTPUT/stock.dtb" >"$OUTPUT/stock.dts"
dtc -q -I dtb -O dts -s "$OUTPUT/candidate.dtb" >"$OUTPUT/candidate.dts"
diff -u --label stock.dts --label candidate.dts "$OUTPUT/stock.dts" "$OUTPUT/candidate.dts" >"$OUTPUT/semantic.diff" || true
changed=$(grep -E '^[-+]' "$OUTPUT/semantic.diff" | grep -cvE '^(---|\+\+\+) ' || true)
[[ $changed == 2 ]] || die 8 "semantic diff touches $changed lines, expected 2"
grep -q '^-.*gpio-reserved-ranges = <0x2c 0x04 0x4c 0x04 0xee 0x01>;$' "$OUTPUT/semantic.diff" || die 8 'unexpected removed line'
grep -q '^+.*gpio-reserved-ranges = <0x2c 0x04 0x4c 0x04 0x41 0x01 0xee 0x01>;$' "$OUTPUT/semantic.diff" || die 8 'unexpected added line'
if ((SCHEMA)); then
    for l in stock candidate; do
        grep -q 'from schema \$id:' "$OUTPUT/$l.build.log" \
            || die 9 "dtbs_check produced no schema output for $l (dt-validate did not run?)"
    done
    filt() { grep -v -e '^  [A-Z]' -e 'Makefile:' "$1" || true; }
    diff <(filt "$OUTPUT/stock.build.log") <(filt "$OUTPUT/candidate.build.log") >/dev/null \
        || die 9 'dtbs_check warnings differ between stock and candidate'
fi

(cd "$OUTPUT" && sha256sum stock.dtb candidate.dtb semantic.diff >SHA256SUMS)
rm -rf -- "$SRC"
echo "PASS stock=$STOCK_SHA256 candidate=$CANDIDATE_SHA256 schema=$SCHEMA output=$OUTPUT"
echo 'Nothing was installed. Adoption requires the gates in docs/p0-gpio65-dtb-patch.md.'
