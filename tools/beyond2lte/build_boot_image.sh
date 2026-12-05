#!/usr/bin/env bash
# Assemble a complete beyond2lte BOOT image:
#
#   Android kernel area = BootShim + 4 MiB UEFI FD + reference DTB
#   trailer             = B2LXNU03 (XNU kernel + generated Apple DeviceTree)
#
# All inputs are pre-built artifacts. This script does not build firmware and
# does not touch a phone; it only writes and verifies the container.
#
#   KERNEL=kernel.development.sweet \
#   FIRMWARE=SILICIUM_UEFI.fd \
#   DTB=beyond2lte.dtb \
#   SHIM=BootShim.bin \
#   OUT=out/beyond2lte-boot.img \
#       tools/beyond2lte/build_boot_image.sh
#
# ADT may be overridden; otherwise it is generated from board.json.
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
: "${KERNEL:?Set KERNEL to the linked XNU kernel}"
: "${FIRMWARE:?Set FIRMWARE to the 4 MiB SILICIUM_UEFI.fd}"
: "${DTB:?Set DTB to the reference beyond2lte DTB}"
: "${SHIM:?Set SHIM to the BootShim arm64 binary}"
: "${OUT:?Set OUT to the boot image to write}"
: "${ADT:=$repo_root/out/beyond2lte.adt}"
: "${PAYLOAD:=$repo_root/out/b2l-payload.bin}"
: "${PYTHON_COMMAND:=python3}"
: "${FD_BASE:=0xc9000000}"
: "${FD_SIZE:=0x400000}"
: "${CMDLINE:=}"
: "${NAME:=beyond2lte}"
: "${ADT_SEED:=}"
: "${PAYLOAD_SEED:=}"

if command -v sha256sum >/dev/null 2>&1; then
  hash_file() { sha256sum "$@"; }
else
  hash_file() { shasum -a 256 "$@"; }
fi

for f in "$KERNEL" "$FIRMWARE" "$DTB" "$SHIM"; do
  [[ -f "$f" ]] || { echo "missing input: $f" >&2; exit 1; }
done
mkdir -p "$(dirname "$OUT")" "$(dirname "$ADT")" "$(dirname "$PAYLOAD")"

"$PYTHON_COMMAND" - "$SHIM" "$FIRMWARE" "$DTB" "$FD_BASE" "$FD_SIZE" <<'PY'
import struct, sys

shim_path, fw_path, dtb_path, base, size = sys.argv[1:]
base, size = int(base, 0), int(size, 0)
shim = open(shim_path, "rb").read()
fw = open(fw_path, "rb").read()
dtb = open(dtb_path, "rb").read()

if len(shim) < 64 or shim[56:60] != b"ARM\x64":
    raise SystemExit("BootShim is not an arm64 boot stub")
shim_base, shim_size = struct.unpack_from("<QQ", shim, 8)
if shim_base != base or shim_size != size:
    raise SystemExit(
        "BootShim copies 0x%x/0x%x but the FD is 0x%x/0x%x"
        % (shim_base, shim_size, base, size))
if len(fw) != size:
    raise SystemExit("firmware FD is %d bytes, expected 0x%x" % (len(fw), size))
if dtb[:4] != b"\xd0\x0d\xfe\xed":
    raise SystemExit("DTB does not start with the FDT magic")
print("inputs OK: shim %d B, firmware %d B, dtb %d B"
      % (len(shim), len(fw), len(dtb)))
PY

if [[ ! -f "$ADT" ]]; then
  adt_args=()
  [[ -n "$ADT_SEED" ]] && adt_args+=(--seed "$ADT_SEED")
  "$PYTHON_COMMAND" "$repo_root/tools/beyond2lte/mkadt.py" "${adt_args[@]}" "$ADT"
fi
payload_args=()
[[ -n "$PAYLOAD_SEED" ]] && payload_args+=(--seed "$PAYLOAD_SEED")
"$PYTHON_COMMAND" "$repo_root/tools/beyond2lte/mkpayload.py" \
  --kernel "$KERNEL" --adt "$ADT" "${payload_args[@]}" "$PAYLOAD"
"$PYTHON_COMMAND" "$repo_root/tools/beyond2lte/mkpayload.py" --check "$PAYLOAD"

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cat "$SHIM" "$FIRMWARE" "$DTB" > "$tmp/android-kernel"

"$PYTHON_COMMAND" "$repo_root/tools/beyond2lte/package_boot.py" \
  --kernel "$tmp/android-kernel" --trailer "$PAYLOAD" \
  --cmdline "$CMDLINE" --name "$NAME" "$OUT"
"$PYTHON_COMMAND" "$repo_root/tools/beyond2lte/package_boot.py" --check "$OUT"
hash_file "$OUT" "$PAYLOAD" | tee "$OUT.sha256"
