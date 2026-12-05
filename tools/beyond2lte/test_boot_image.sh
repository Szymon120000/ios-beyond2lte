#!/usr/bin/env bash
# Host self-test for tools/beyond2lte/build_boot_image.sh using synthetic
# artifacts. It never builds XNU or firmware and never touches a phone.
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
python="${PYTHON_COMMAND:-python3}"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

"$python" - "$tmp" <<'PY'
import struct, sys
from pathlib import Path

root = Path(sys.argv[1])
base, size = 0xC9000000, 0x400000
shim = bytearray(112)
shim[0:4] = struct.pack("<I", 0x10000381)  # arbitrary ARM64 instructions
struct.pack_into("<QQ", shim, 8, base, size)
shim[56:60] = b"ARM\x64"
(root / "shim.bin").write_bytes(shim)
(root / "firmware.fd").write_bytes(bytes(size))
(root / "board.dtb").write_bytes(b"\xd0\x0d\xfe\xed" + struct.pack(">I", 64) + bytes(56))
(root / "kernel").write_bytes(
    struct.pack("<IIII", 0xfeedfacf, 0x0100000c, 0, 2) + bytes(8192 - 16))
PY

KERNEL="$tmp/kernel" \
FIRMWARE="$tmp/firmware.fd" \
DTB="$tmp/board.dtb" \
SHIM="$tmp/shim.bin" \
ADT="$tmp/b2l.adt" \
PAYLOAD="$tmp/b2l-payload.bin" \
OUT="$tmp/boot.img" \
CMDLINE="debug=0x8" \
  "$repo_root/tools/beyond2lte/build_boot_image.sh" >/dev/null

"$python" - "$tmp/boot.img" "$repo_root/tools/beyond2lte" <<'PY'
import sys
sys.path.insert(0, sys.argv[2])
import package_boot

info = package_boot.parse(open(sys.argv[1], "rb").read())
assert info["name"] == "beyond2lte"
assert info["cmdline"] == "debug=0x8"
assert info["kernel_size"] == 112 + 0x400000 + 64
assert info["trailer_offset"] == 2048 + package_boot._align(112 + 0x400000 + 64)
PY

# A BootShim that copies a different FD size must be rejected, not packaged.
if FD_SIZE=0x200000 KERNEL="$tmp/kernel" FIRMWARE="$tmp/firmware.fd" \
   DTB="$tmp/board.dtb" SHIM="$tmp/shim.bin" ADT="$tmp/b2l.adt" \
   PAYLOAD="$tmp/b2l-payload.bin" OUT="$tmp/bad.img" \
   "$repo_root/tools/beyond2lte/build_boot_image.sh" >/dev/null 2>&1; then
  echo "build_boot_image accepted a mismatched BootShim" >&2
  exit 1
fi

echo "boot image assembly self-test OK"
