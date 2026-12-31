#!/usr/bin/env bash
# Builds the Android app. setup.sh installs what this needs.
#   android.sh                    leaves it in android/app/build/outputs/apk/debug/app-debug.apk
#   android.sh --install          and puts it on the phone plugged in by USB
#   android.sh --install --local  one that works with ./local.sh on this computer, instead of with the published service
#   android.sh --test             runs its tests, and builds it as it would be handed out
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

tools="${XDG_DATA_HOME:-$HOME/.local/share}/dentro/tools"
[[ ! -x "$tools/jdk/bin/java" ]] || export JAVA_HOME="$tools/jdk"
[[ ! -d "$tools/android/platforms" ]] || export ANDROID_HOME="$tools/android"
adb="$(command -v adb || echo "$ANDROID_HOME/platform-tools/adb")"

tasks=(assembleDebug) install='' local=''
for option in "$@"; do
  case "$option" in
    --install) install=1 ;;
    --local) local=1 DENTRO_SITE="http://localhost:${PORT:-8000}" && export DENTRO_SITE ;;
    --test) tasks+=(:dentro-capture:testDebugUnitTest :app:testDebugUnitTest :dentro-capture:lintDebug :app:lintDebug assembleRelease) ;;
    *) sed -n '2,6s/^# \?//p' "$0" && exit 1 ;;
  esac
done

[[ -d node_modules ]] || npm ci --ignore-scripts --no-audit --no-fund
npm run --silent build -- --logLevel warn
npx --no-install cap sync android >/dev/null
# Without daemons, which would keep 3 GB of memory for hours after the build.
android/gradlew --project-dir android --no-daemon -Pkotlin.compiler.execution.strategy=in-process \
  --console=plain --quiet --continue "${tasks[@]}"

apk=android/app/build/outputs/apk/debug/app-debug.apk
echo "$PWD/$apk, $(($(stat --format %s "$apk") / 1000000)) MB, for ${DENTRO_SITE:-the published service}"
if [[ -n "$install" ]]; then
  "$adb" install -r "$apk"
  # The phone finds this computer at its own address.
  [[ -z "$local" ]] || for port in "${PORT:-8000}" "${FILES_PORT:-9000}"; do "$adb" reverse "tcp:$port" "tcp:$port" >/dev/null; done
  "$adb" shell am start -n io.github.joseglezherrera.dentro/.MainActivity >/dev/null
fi
