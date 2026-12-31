#!/usr/bin/env bash
# Installs what builds the Android app, inside your user account: a JDK and Google's Android SDK. Safe to run again.
#   setup.sh             enough to build the app and run its tests (about 1.5 GB)
#   setup.sh --emulator  also a pretend phone, to try the app without a real one
# Google asks you to accept its licence the first time: https://developer.android.com/studio/terms
set -euo pipefail

tools="${XDG_DATA_HOME:-$HOME/.local/share}/dentro/tools"
sdk="$tools/android"
image="system-images/android-37.0/default/x86_64"

# fetch ADDRESS CHECKSUM: leaves the file, once it is known to be the right one, in $got
fetch() {
  got="$(mktemp -d)/${1##*/}"
  curl --fail --silent --show-error --location --output "$got" "$1"
  echo "$2  $got" | "sha${3:-256}sum" --check --quiet
}

if [[ ! -x "$tools/jdk/bin/javac" ]]; then
  echo "Installing the JDK"
  fetch https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.13.1%2B2/OpenJDK21U-jdk_x64_linux_hotspot_21.0.13.1_2.tar.gz \
    bb8a93f9ae6e7a693b2b721e85dbeff26ae1a77447985a8d7afcdd9c7cf6222e
  mkdir -p "$tools/jdk"
  tar --extract --file "$got" --directory "$tools/jdk" --strip-components 1
  rm -r "$(dirname "$got")"
fi
export JAVA_HOME="$tools/jdk"

if [[ ! -x "$sdk/cmdline-tools/latest/bin/android" ]]; then
  echo "Installing the Android SDK's own installer"
  fetch https://dl.google.com/android/repository/commandlinetools-linux-17093898_latest.zip \
    004febf4fc1c08a429c3a8bb9811ce5b48c69652 1
  mkdir -p "$sdk/cmdline-tools"
  unzip -q "$got" -d "$(dirname "$got")"
  mv "$(dirname "$got")/cmdline-tools" "$sdk/cmdline-tools/latest"
  rm -r "$(dirname "$got")"
fi

packages=(platform-tools platforms/android-37.0 build-tools/37.0.0)
[[ "${1:-}" == "--emulator" ]] && packages+=(emulator "$image")
echo "Installing: ${packages[*]}"
# Google's installer tells Google which commands are used, unless it is asked not to.
"$sdk/cmdline-tools/latest/bin/android" --no-metrics --sdk="$sdk" sdk install "${packages[@]}"
