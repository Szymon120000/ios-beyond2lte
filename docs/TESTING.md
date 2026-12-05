# Testing

## Host contract (no phone)

```sh
python3 tools/beyond2lte/board.py --check
python3 tools/beyond2lte/mkadt.py --check
python3 tools/beyond2lte/mkpayload.py --self-test
python3 tools/beyond2lte/package_boot.py --self-test

cc -std=c11 -Wall -Wextra -Werror -I. \
    boot/beyond2lte/test_boot_args.c -o /tmp/b2l-abi && /tmp/b2l-abi

cc -std=c11 -Wall -Wextra -Werror -Iboot/beyond2lte \
    boot/beyond2lte/loader/test_boot_core.c \
    boot/beyond2lte/loader/b2l_boot_core.c -o /tmp/b2l-loader && /tmp/b2l-loader
```

The loader test builds a synthetic thin arm64 `MH_EXECUTE`, a `B2LXNU03`
payload and a 736-byte `boot_args`, then checks the parser rejections:
truncation, wrong magic, `MH_DYLIB`, bad segment ranges, overlapping ADT,
misaligned arena, entry outside the kernel, and command-line truncation.

Generate a deterministic artifact and verify it:

```sh
mkdir -p out
python3 tools/beyond2lte/mkadt.py out/beyond2lte.adt \
    --seed "$(python3 -c 'print("5a"*64)')"
python3 - <<'PY'
import struct
open('out/macho','wb').write(
    struct.pack('<IIII', 0xfeedfacf, 0x0100000c, 0, 2) + bytes(8192))
PY
python3 tools/beyond2lte/mkpayload.py \
    --kernel out/macho --adt out/beyond2lte.adt out/beyond2lte-payload.bin
python3 tools/beyond2lte/mkpayload.py --check out/beyond2lte-payload.bin
```

## QEMU kernel smoke test

`tools/qemu-sweet.py` boots a `SWEETXNU` payload on QEMU's `virt` board. It
emulates the upstream sweet device, not Exynos, so use it as a kernel
regression check, not as evidence for the board patches:

```sh
python3 tools/mkadt.py /tmp/qemu.adt --qemu
python3 tools/mkpayload.py out/beyond2lte-kernel/kernel.development.sweet \
    /tmp/qemu.adt /tmp/payload-qemu.bin --cmdline 'debug=0x14e serial=3 cpus=1'
python3 tools/qemu-sweet.py /tmp/payload-qemu.bin /tmp/qemu-run --secs 30 \
    --kernel out/beyond2lte-kernel/kernel.development.sweet --fail-on-panic
```

`--fail-on-panic` exits 2 on a panic and 3 on a blank or undecodable screen.
Inspect `/tmp/qemu-run/fb.txt` and `fb.png` for the snapshot.

## CI

`beyond2lte.yml` runs the contract job on every push and the kernel job after
it. The kernel job is the only place the macOS SDK and Xcode 15 `iig` are
available. Record each result in `NOTES.md`:

- workflow run id;
- commit;
- artifact `kernel.development.sweet` size and SHA-256;
- the first compile error, if any.

The contract job also compiles and runs the loader core on every push, so a
payload or `boot_args` regression fails before the macOS job starts.

## Device test

The loader source exists now. Nothing in this repository has been tested on a
phone yet, so use this order:

1. Keep `persist`, `modemst1`, `modemst2`, `fsg`, `fsc`, `boot`, `dtbo` and
   `vbmeta` backed up. Confirm the exact BOOT image hash before flashing.
2. Flash with the same S-Boot/firmware revision used by the UEFI port. A
   different revision may move the GOP or the memory map.
3. Expect the loader markers first:
   - blue: image accepted, kernel copied;
   - cyan/green/yellow: ADT and `boot_args` written, cache cleaned;
   - red: loader rejection.
4. Expect the early B2L framebuffer band, then timer ticks.
5. Recover the persistent kernel log from recovery. Attach it to the result.
6. A reboot that returns to Android means the image was rejected or the
   kernel faulted before the log ring; do not call it a partial boot.

## What is not evidence

- A green CI build is not a device boot.
- Android booting after a failed flash is not progress on this tree.
- Logs from the older XNU 12377 port do not validate the 8796 loader.
