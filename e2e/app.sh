#!/usr/bin/env bash
# The journey with the Android app, on a pretend phone that needs no window: it is guided round a virtual room.
# Needs what `apps/mobile/setup.sh --emulator` installs, podman and the worker's images. It trains nothing.
# It takes about three minutes. SCREENSHOTS says where to leave the pictures.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."

tools="${XDG_DATA_HOME:-$HOME/.local/share}/dentro/tools"
export JAVA_HOME="$tools/jdk" ANDROID_HOME="$tools/android" ANDROID_AVD_HOME="$tools/avd"
export PATH="$ANDROID_HOME/platform-tools:$PATH"

work="$(mktemp -d)"
server='' phone=''
finish() {
  trap - EXIT
  for one in $phone $server; do { kill "$one" && wait "$one"; } 2>/dev/null || true; done
  rm -rf "$work"
}
trap finish EXIT
trap exit INT TERM

# The pretend phone and the worker take up to 12 GB between them, and when memory runs out Linux closes what it likes.
free="$(awk '/^MemAvailable/ { print int($2 / 1048576) }' /proc/meminfo)"
((free >= 15)) || { echo "Only $free GB of memory are free, and this needs 15. Close something first."; exit 1; }

free_port() { python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])'; }
export DATA=none DENTRO_DATA="$work/worker" DENTRO_TRAINER=points DENTRO_SPLAT_GPU=cpu DENTRO_PART_BYTES=5242880
PORT="$(free_port)" FILES_PORT="$(free_port)" PG_PORT="$(free_port)" line="$(free_port)" control="$(free_port)"
export PORT FILES_PORT PG_PORT

if [[ ! -d "$ANDROID_AVD_HOME/dentro.avd" ]]; then
  mkdir -p "$ANDROID_AVD_HOME"
  "$ANDROID_HOME/cmdline-tools/latest/bin/avdmanager" --silent create avd --name dentro \
    --package "system-images;android-37.0;default;x86_64" --device medium_phone <<<no
  printf '%s\n' hw.ramSize=4096M hw.cpu.ncore=6 disk.dataPartition.size=8G hw.keyboard=yes >>"$ANDROID_AVD_HOME/dentro.avd/config.ini"
fi
serial=emulator-5590
export ANDROID_SERIAL="$serial"
# Its control door only opens to this computer, and asks for a password.
"$ANDROID_HOME/emulator/emulator" -avd dentro -port "${serial#*-}" -no-window -no-audio -no-boot-anim -no-snapshot -no-metrics \
  -gpu "${GPU:-host}" -camera-back environment -camera-front none -grpc "$control" -grpc-use-token >"$work/phone.log" 2>&1 & phone=$!
apps/build.sh
./local.sh >"$work/server.log" 2>&1 & server=$!

apps/mobile/android.sh --local
adb wait-for-device
until [[ "$(adb shell getprop sys.boot_completed 2>/dev/null)" == 1* ]]; do
  kill -0 "$phone" || { cat "$work/phone.log"; exit 1; }
  sleep 1
done
adb install -r apps/mobile/android/app/build/outputs/apk/debug/app-debug.apk >/dev/null
adb reverse "tcp:$PORT" "tcp:$PORT" >/dev/null
adb reverse "tcp:$FILES_PORT" "tcp:$line" >/dev/null
until address="$(sed -n 's/^Open  //p' "$work/server.log")" && [[ -n "$address" ]]; do
  kill -0 "$server" || { cat "$work/server.log"; exit 1; }
  sleep 0.2
done

if node e2e/app.ts "$serial" "$address" "${SCREENSHOTS:-$work/screenshots}" "$FILES_PORT" "$line"; then
  # A second try can hide what went wrong in the first one.
  grep -qE ' failed: (internal|[0-9])' "$work/server.log" || exit 0
fi
echo "--- server and worker"
tail -n 30 "$work/server.log" | cut -c1-300
exit 1
