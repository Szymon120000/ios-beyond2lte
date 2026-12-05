#!/usr/bin/env bash
# Build the standalone XNU 8796 loader against a prepared Mu-Silicium (EDK2)
# workspace.  The firmware platform itself is an external dependency; this
# script only stages this tree's loader package and invokes the EDK2 build.
#
#   WORKSPACE=~/Mu-Silicium CLANG_BIN=/path/to/llvm/bin \
#       tools/beyond2lte/build_loader.sh
#
# The host-tested loader core is built by `make loader` and needs no EDK2.
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
: "${WORKSPACE:?Set WORKSPACE to a prepared Mu-Silicium build tree}"
: "${CLANG_BIN:?Set CLANG_BIN to a directory with clang, llvm-lib, llvm-rc and lld-link}"
: "${PYTHON_COMMAND:=python3}"
: "${BUILD_JOBS:=$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 4)}"

export WORKSPACE
export PYTHON_COMMAND
export EDK_TOOLS_PATH="${EDK_TOOLS_PATH:-$WORKSPACE/Mu_Basecore/BaseTools}"
export EDK_TOOLS_BIN="${EDK_TOOLS_BIN:-$EDK_TOOLS_PATH/Source/C/bin}"
export CLANG_BIN="${CLANG_BIN%/}/"
export CONF_PATH="${CONF_PATH:-$WORKSPACE/Conf}"
export PACKAGES_PATH="$WORKSPACE/Mu_Basecore${PACKAGES_PATH:+:$PACKAGES_PATH}"
export PATH="$EDK_TOOLS_PATH/BinWrappers/PosixLike:$EDK_TOOLS_BIN:$CLANG_BIN:$PATH"

for tool in clang llvm-lib llvm-rc lld-link; do
  [[ -x "$CLANG_BIN$tool" ]] || { echo "Missing tool: $CLANG_BIN$tool" >&2; exit 1; }
done
[[ -x "$EDK_TOOLS_BIN/GenFw" ]] || { echo 'Build native BaseTools first.' >&2; exit 1; }

mkdir -p "$CONF_PATH"
for template in tools_def build_rule target; do
  [[ -f "$CONF_PATH/$template.txt" ]] ||
    cp "$EDK_TOOLS_PATH/Conf/$template.template" "$CONF_PATH/$template.txt"
done

# Stage the tree unchanged so the relative includes in the loader package
# resolve exactly as they do in git.
rm -rf "$WORKSPACE/Beyond2lteXnuPkg"
mkdir -p "$WORKSPACE/Beyond2lteXnuPkg/boot/beyond2lte"
cp -R "$repo_root/boot/beyond2lte/uefi" "$WORKSPACE/Beyond2lteXnuPkg/boot/beyond2lte/"
cp -R "$repo_root/boot/beyond2lte/loader" "$WORKSPACE/Beyond2lteXnuPkg/boot/beyond2lte/"
cp "$repo_root/boot/beyond2lte/boot_args_8796.h" "$WORKSPACE/Beyond2lteXnuPkg/boot/beyond2lte/"
cp "$repo_root/boot/beyond2lte/uefi/Beyond2lteXnuPkg.dsc" "$WORKSPACE/Beyond2lteXnuPkg/"

cd "$WORKSPACE"
"$EDK_TOOLS_PATH/BinWrappers/PosixLike/build" \
  -a AARCH64 -t CLANGPDB -b RELEASE -n "$BUILD_JOBS" \
  -p Beyond2lteXnuPkg/Beyond2lteXnuPkg.dsc

echo "loader: $WORKSPACE/Build/Beyond2lteXnu/RELEASE_CLANGPDB/AARCH64/XnuLoader.efi"
