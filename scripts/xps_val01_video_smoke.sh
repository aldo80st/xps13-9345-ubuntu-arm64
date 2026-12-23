#!/usr/bin/env bash
# XPS-VAL-01: disposable H.264 CPU + optional Qualcomm Iris V4L2 smoke.
# A CPU-only run is PARTIAL, never an Iris PASS. No Chrome VA-API claim.
set -euo pipefail
umask 077

cpu_only=0
if [ "${1:-}" = "--cpu-only" ]; then
  cpu_only=1
elif [ "$#" -gt 0 ]; then
  echo "ERROR=unsupported_argument" >&2
  exit 2
fi

device_root=/sys/class/video4linux
mode=HOST
if [ "${XPS_VAL01_TEST_MODE:-}" = "1" ]; then
  mode=FIXTURE
  device_root="${XPS_VAL01_FIXTURE_VIDEO_ROOT:-/not-a-device}"
elif [ -n "${XPS_VAL01_FIXTURE_VIDEO_ROOT:-}" ]; then
  echo "ERROR=fixture_root_requires_test_mode" >&2
  exit 2
fi
echo "MODE=$mode"

for tool in gst-launch-1.0 gst-inspect-1.0 timeout mktemp stat date; do
  command -v "$tool" >/dev/null || { echo "RESULT=SKIP reason=missing_$tool"; exit 77; }
done
for element in videotestsrc x264enc h264parse filesink filesrc avdec_h264 fakesink; do
  gst-inspect-1.0 "$element" >/dev/null 2>&1 || {
    echo "RESULT=SKIP reason=missing_$element"; exit 77;
  }
done

work=$(mktemp -d "${TMPDIR:-/tmp}/xps-val01-h264.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
echo "SUITE=XPS-VAL-01-H264 DATA=synthetic RESOLUTION=1920x1080 FRAMES=120"
t0=$(date +%s%3N)
timeout 20s gst-launch-1.0 -q videotestsrc num-buffers=120 pattern=ball \
  ! 'video/x-raw,width=1920,height=1080,format=I420,framerate=30/1' \
  ! x264enc speed-preset=ultrafast tune=zerolatency bitrate=2200 key-int-max=30 threads=4 \
  ! h264parse ! 'video/x-h264,stream-format=byte-stream,alignment=au' \
  ! filesink location="$work/fixture.h264"
echo "ENCODE=PASS elapsed_ms=$(($(date +%s%3N)-t0)) bytes=$(stat -c '%s' "$work/fixture.h264")"

t0=$(date +%s%3N)
timeout 12s gst-launch-1.0 -q filesrc location="$work/fixture.h264" \
  ! h264parse ! avdec_h264 max-threads=4 ! fakesink sync=false
echo "CPU_DECODE=PASS elapsed_ms=$(($(date +%s%3N)-t0))"

if [ "$cpu_only" = 1 ]; then
  echo "IRIS_V4L2_DECODE=SKIP reason=explicit_cpu_only"
  echo "RESULT=PARTIAL reason=iris_not_tested"
  exit 0
fi

decoder=""
for p in "$device_root"/video*/name; do
  [ -r "$p" ] || continue
  [ "$(cat "$p")" = "qcom-iris-decoder" ] && decoder="/dev/$(basename "$(dirname "$p")")" && break
done

# The registered plugin currently has a read-only device property with
# default /dev/video16. Do not pass 'device=': GStreamer silently ignores it.
if [ "$decoder" = "/dev/video16" ] && gst-inspect-1.0 v4l2h264dec >/dev/null 2>&1; then
  t0=$(date +%s%3N)
  if timeout 12s gst-launch-1.0 -q filesrc location="$work/fixture.h264" \
    ! h264parse ! v4l2h264dec ! fakesink sync=false; then
    echo "IRIS_V4L2_DECODE=PASS elapsed_ms=$(($(date +%s%3N)-t0))"
  else
    echo "IRIS_V4L2_DECODE=FAIL" >&2
    echo "RESULT=FAIL" >&2
    exit 1
  fi
else
  echo "IRIS_V4L2_DECODE=SKIP reason=device_or_plugin_unavailable"
  echo "RESULT=PARTIAL reason=iris_not_tested"
  exit 0
fi

if [ "$mode" = "FIXTURE" ]; then
  echo "RESULT=FIXTURE_PASS hardware_evidence=NO"
else
  echo "RESULT=PASS cpu=PASS iris=PASS artifacts=temporary_cleaned"
fi
