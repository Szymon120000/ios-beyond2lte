#!/usr/bin/env bash
# Embed this tree's built XnuLoader.efi in an already-prepared beyond2lte
# firmware overlay and rebuild the 4 MiB UEFI FD.
#
# The platform overlay, EDK2 workspace and BaseTools stay external inputs; this
# script only replaces the embedded loader module and runs the FD build.
#
#   WORKSPACE=~/Mu-Silicium \
#   LOADER=~/Mu-Silicium/Build/Beyond2lteXnu/RELEASE_CLANGPDB/AARCH64/XnuLoader.efi \
#   CLANG_BIN=/usr/bin \
#       tools/beyond2lte/build_firmware.sh
set -euo pipefail

: "${WORKSPACE:?Set WORKSPACE to a prepared Mu-Silicium tree}"
: "${LOADER:?Set LOADER to the built XnuLoader.efi}"
: "${CLANG_BIN:?Set CLANG_BIN to a directory with clang and lld-link}"
: "${PYTHON_COMMAND:=python3}"
: "${BUILD_JOBS:=$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 4)}"
: "${FD_BASE:=0xC9000000}"
: "${FD_SIZE:=0x400000}"
: "${FD_BLOCKS:=0x400}"

platform="$WORKSPACE/Platforms/Samsung/beyond2ltePkg"
embedded="$platform/B2LXnuEmbedded"
dsc="$platform/beyond2lte.dsc"
inf="$embedded/B2LXnuEmbedded.inf"
[[ -f "$dsc" && -f "$inf" ]] ||
  { echo "prepared beyond2lte firmware overlay is missing under $platform" >&2; exit 1; }
[[ -f "$LOADER" ]] || { echo "missing loader: $LOADER" >&2; exit 1; }

export WORKSPACE
export PYTHON_COMMAND
export EDK_TOOLS_PATH="${EDK_TOOLS_PATH:-$WORKSPACE/Mu_Basecore/BaseTools}"
export EDK_TOOLS_BIN="${EDK_TOOLS_BIN:-$EDK_TOOLS_PATH/Source/C/bin}"
export CLANG_BIN="${CLANG_BIN%/}/"
export CONF_PATH="${CONF_PATH:-$WORKSPACE/Conf}"
export PACKAGES_PATH="$WORKSPACE/Platforms/Samsung:$WORKSPACE/Common/Mu:$WORKSPACE/Common/Mu_OEM_Sample:$WORKSPACE/Silicon/Samsung:$WORKSPACE/Silicon/Silicium:$WORKSPACE/Silicium-ACPI:$WORKSPACE/Silicium-ACPI/Platforms/Samsung:$WORKSPACE/Silicium-ACPI/SoCs/Samsung:$WORKSPACE/Mu_Basecore"
export PATH="$EDK_TOOLS_PATH/BinWrappers/PosixLike:$EDK_TOOLS_BIN:$CLANG_BIN:$PATH"

for tool in clang lld-link; do
  [[ -x "$CLANG_BIN$tool" ]] || { echo "Missing tool: $CLANG_BIN$tool" >&2; exit 1; }
done
[[ -x "$EDK_TOOLS_BIN/GenFw" ]] || { echo 'Build native BaseTools first.' >&2; exit 1; }

if command -v sha256sum >/dev/null 2>&1; then
  hash_stdin() { sha256sum; }
  hash_file() { sha256sum "$@"; }
else
  hash_stdin() { shasum -a 256; }
  hash_file() { shasum -a 256 "$@"; }
fi
file_size() { stat -c %s "$1" 2>/dev/null || stat -f %z "$1"; }

cp "$LOADER" "$embedded/XnuLoader.efi"
loader_size="$(file_size "$LOADER")"
loader_sha="$(hash_file "$LOADER" | cut -d' ' -f1)"

cd "$WORKSPACE"
"$EDK_TOOLS_PATH/BinWrappers/PosixLike/build" \
  -a AARCH64 -t CLANGPDB -b RELEASE -n "$BUILD_JOBS" \
  -p beyond2ltePkg/beyond2lte.dsc \
  -D FD_BASE="$FD_BASE" -D FD_SIZE="$FD_SIZE" -D FD_BLOCKS="$FD_BLOCKS" \
  -D ENABLE_SECUREBOOT=0 -D DEVICE_MODEL=0

FD="$WORKSPACE/Build/beyond2ltePkg/RELEASE_CLANGPDB/FV/SILICIUM_UEFI.fd"
[[ -f "$FD" ]] || { echo "firmware FD missing: $FD" >&2; exit 1; }
actual="$(file_size "$FD")"
[[ "$actual" -eq "$FD_SIZE" ]] ||
  { echo "firmware FD is $actual bytes, expected $FD_SIZE" >&2; exit 1; }

# Prove the module that was embedded is the loader we just built.
guid="$(sed -n 's/^[[:space:]]*FILE_GUID[[:space:]]*=[[:space:]]*//p' "$inf" | tr -d '\r' | head -1)"
[[ -n "$guid" ]] || { echo "no FILE_GUID in $inf" >&2; exit 1; }
guid_lc="$(printf '%s' "$guid" | tr 'A-Z' 'a-z')"
section="$(find "$WORKSPACE/Build/beyond2ltePkg/RELEASE_CLANGPDB/FV/Ffs" \
  -path "*${guid_lc}*" -name '*.pe32' -print -quit)"
[[ -f "$section" ]] || { echo "embedded loader section not found for $guid" >&2; exit 1; }
embedded_sha="$(tail -c +5 "$section" | head -c "$loader_size" | hash_stdin | cut -d' ' -f1)"
[[ "$embedded_sha" == "$loader_sha" ]] ||
  { echo "embedded loader does not match $LOADER" >&2; exit 1; }

echo "firmware FD: $FD ($actual bytes)"
echo "embedded loader: $guid sha256 $loader_sha"
hash_file "$FD"
