# beyond2lte handoff

Updated: 2026-12-05

## Goal

Run the ios-sweet iOS 16 stack (XNU 8796 + iPhone X 16.7.16 userland) on the
Samsung Galaxy S10+ `SM-G975F` (`beyond2lte`, Exynos 9820), as a fresh tree.
The previous `beyond2lte-ios` (XNU 12377) and `ios-on-beyond2lte` trees are
not continued; only verified hardware facts from them are carried over.

## State

- [x] Repository seeded from ios-sweet `45263be`; `upstream` remote kept.
- [x] `board/beyond2lte/board.json` describes the device and is validated by
      `tools/beyond2lte/board.py`.
- [x] Version pin: XNU 8796 + iOS 16.7.16 (20H392), checked by
      `tools/beyond2lte/board.py`. This is deliberately not an iOS 26 tree;
      the older XNU 12377 / newer-Darwin work is not the base.
- [x] Apple device-tree generator (`tools/beyond2lte/mkadt.py`) with a
      `--check` self-test and optional real D22AP `/product` import.
- [x] `B2LXNU03` payload packager/verifier and Android BOOT v0 packager, both
      with self-tests.
- [x] XNU 8796 `boot_args` ABI pinned in `boot/beyond2lte/` and compiled by
      the contract job.
- [x] Three-patch board series:
      `board/beyond2lte/patches/0082-beyond2lte-xcode16-iig.patch` (IORPC
      compatibility for Xcode 16),
      `0083-beyond2lte-board.patch` (`SWEET.h` Exynos constants, GICv2, timer
      PPI 27, three CPU clusters, early framebuffer, B2L platform/CPU
      personalities, and the `ufsroot0` guard), and
      `0084-beyond2lte-smp-gicv2.patch` (GICv2 IPI hook, PSCI firmware-ID
      mapping, Exynos CPU name).
- [x] Contract job green: run `47543474157` (2026-12-05). Both board patches
      applied after the 81 upstream patches; ADT/payload/BOOT checks passed.
- [x] Kernel job green on `macos-15-intel`: runs `47543474157` and
      `47545888602`, artifact `beyond2lte-kernel`. The linked kernel is
      `kernel.development.sweet`, 16,687,360 B, SHA-256
      `4a70545ac68653ba5e649d85796ccb1903302ee92aed28bc2a9ef560025d9aad`,
      thin arm64 `MH_EXECUTE` (`0xfeedfacf`, `CPU_TYPE_ARM64`, PIE).
      Both runs produced the same kernel hash.
- [x] Contract job green on run `47545888602` with the loader-core step
      ("Build and run the loader core").
- [ ] Run `47545651383` failed during the KDK/download phase (exit 6) and its
      artifact upload timed out; the identical code passed next run. The
      workflow now retries the KDK download and prints the build log on
      failure, but that retry step has not yet itself been exercised.
- [x] Loader ported into this tree:
      `boot/beyond2lte/loader/` (host-tested core) and
      `boot/beyond2lte/uefi/` (EDK2 application, BOOT reader, handoff). The
      core parses `B2LXNU03`, validates the thin arm64 Mach-O and fills the
      736-byte `boot_args`; `make loader` passes.
      `tools/beyond2lte/build_loader.sh` builds `XnuLoader.efi` against an
      existing Mu-Silicium workspace.
- [x] **Root cause fixed:** `b2l_parse_macho()` aligned `virtual_base` to
      2MB, but `start.s` builds the bootstrap KVA mapping from 32MB L2
      blocks. The Mach-O header was 16MB into its virtual block and only
      0x4000 into the physical block, so the post-MMU KVA mapping pointed
      16MB above the copied kernel. Align to `B2L_BOOTSTRAP_L2_SIZE`
      (32MB), matching the ios-sweet `mkpayload.py`, and update the loader
      self-test. Commit `617598d`; `make check` is green.
- [x] **Second root cause fixed:** `UefiMain()` filled `boot_args` into a
      stack-local `Args` and then passed the separate `ArgsPhysical` address
      to the kernel without copying the record there. The kernel read stale
      DRAM for `virtBase`/`physBase`/`memSize`; with a bogus entry count,
      `create_bootstrap_mapping()` spins in `create_l2_block_entries()`
      before `common_start`. That is exactly the diag12 observation (white
      entry band, no orange `common_start` band). `b2l_fill_boot_args()` now
      receives `ArgsPhysical` directly; the built loader's machine code
      stores it as the ninth argument. The ABI header asserts the four
      `start.s` offsets (8/16/24/32). `make check` is green.
- [x] **Third root cause fixed (diag13 panic):** `pe_identify_machine()`
      returns before reading `/cpus/timebase-frequency` when
      `pe_arm_get_soc_base_phys()` is 0. That helper reads the second
      64-bit word of `/arm-io/ranges`; the ADT emitted
      `<0, 0, 0x100000000>`, so the SoC base was 0 and the timebase stayed
      0. `wfe_timeout_configure()` then divided 0 by 1e6, underflowed the
      bit index and `wfe_timeout_init()` panicked with
      `_enable_timebase_event_stream: invalid bit index`. The real D22AP
      tree uses `<0, 0x200000000, 0x100000000>`, with GIC regs relative to
      the SoC base. `board.json` now pins `soc_base=0x10000000`;
      `mkadt.py` emits `ranges=<0, soc_base, 4G-soc_base>`, GIC regs
      `0x101000/0x1000` and `0x102000/0x2000`, and names the framebuffer
      node `sweet-fbcon` so `serial_init()` registers the real console.
      `make check` is green; ADT 9,984 B, SHA-256
      `1a2ebf273dfb31d12f0026bbfbddd2ac5bc6c17b75be2b0a357b271e48d1bf43`.
- [x] **Fourth root cause fixed (diag14 panic):** with the ADT fixed,
      `diag14` printed marks 1-7 (`arm_init` through `entering arm_vm_init`)
      and panicked in `arm_vm_init.c:1494` with
      `Assertion failed: (org_va & ARM_PGMASK) == 0`.
      `arm_vm_physmap_slide()` requires `topOfKernelData` to be aligned to
      XNU's 16K kernel page; the loader rounded it to 4K
      (`0x9024db000`, low bits `0x3000`). The loader now rounds both the
      Mach-O end and `topOfKernelData` to 16K (`0x9024dc000`). `make check`
      is green; loader `47b8ba3f...`, FD `0de5e3ab...`.
- [x] **diag15 result:** flashed and read back byte-identically. The
      framebuffer console and IOKit came alive. Its panic is the CPU
      topology check:
      `panic(cpu 0 caller ...): SWEET CPU: invalid topology cpu=1 mpidr=0x1
      @SweetCPU.cpp:80`. The ADT emitted `reg=(aff1<<8)|index`, but the
      measured Exynos MPIDRs are A55 `0x000..0x300`, A75 `0x400/0x500`, and
      M4 `0x100/0x101`. `diag16` emits the measured MPIDRs, reworks the
      GICv2 init/IPI path to the proven non-secure recipe (`CTLR` bit 0,
      per-CPU SGI9/PPI27 enable, banked `ITARGETSR` target discovery,
      `GICD_SGIR`), maps PSCI `CPU_ON` to `phys_id >> 8`, and boots
      `cpus=1` first to isolate CPU0 before enabling the six ARM cores.
- [x] `XnuLoader.efi` rebuilt locally against `~/Mu-Silicium` with
      `tools/beyond2lte/build_loader.sh`: 19,968 B PE32+ EFI application,
      ARM64 (`machine 0xaa64`). The current build (16K alignment fix) has
      SHA-256
      `47b8ba3f1a1e5c15f1687aa5be2d42a92285ab4930eb02a0fea01f736b0fc578`.
      The disassembly contains `and x11, x11, #0xfffffffffe000000` (the 32MB
      mask) and passes `ArgsPhysical` as the boot_args destination. It has
      not been run on the device yet; the previous build (`206ffcba...`)
      ran as diag13/diag14 and reached `arm_vm_init`.
- [ ] The EFI build is not in CI; no EDK2 workspace is vendored. The package
      is staged as `Beyond2lteXnuPkg` so it never replaces another board's
      loader.
- [x] Firmware FD rebuilt with the embedded loader from this tree:
      `tools/beyond2lte/build_firmware.sh` replaces
      `beyond2ltePkg/B2LXnuEmbedded/XnuLoader.efi`, rebuilds the 4 MiB FD and
      verifies that the embedded PE32 section is byte-identical to the loader.
      FD SHA-256
      `0de5e3abc201d52e2a4cb896b09137d41cb802b3e9eea6e950a652084aeef0c0`
      (previous FD `87ba2f91...`).
- [x] Clean BOOT v0 image with the fixed loader assembled from BootShim + FD
      + reference DTB (kernel area) and the `B2LXNU03` payload (XNU +
      generated ADT) with `tools/beyond2lte/build_boot_image.sh` and the
      synthetic self-test in `make check`:
      - image `out/beyond2lte-boot-fix.img`, 21,274,624 B, SHA-256
        `d33bde3c3d26529aa90c61cbe2c37c82332ab46ecbf19fceaaff1afa24713b8e`
      - payload 16,701,192 B, SHA-256
        `4041721e4cd9dd9aedf1c0601f0dce04d78cb2fcf5e3659b9bdbceba2ab055a5`
      - generated ADT 9,992 B, SHA-256
        `5d4895522806f5d4812022a3dbfff81389875bfb37e6945413c2acb8665d6e34`
      - kernel area 4,570,494 B: BootShim 112 B + FD 4,194,304 B + DTB
        376,078 B; DTB SHA-256
        `f64aa61f7cac4366db56011cedee6ade1211f2d14f31d349f0e782870534d5df`
      - embedded kernel 16,687,360 B, SHA-256
        `4a70545ac68653ba5e649d85796ccb1903302ee92aed28bc2a9ef560025d9aad`
      - the payload is identical to the first image; only the loader/FD changed
- [x] The fixed image was flashed and read back byte-identically. It reached
      the loader handoff (magenta line at y=250) but produced no white text,
      so `arm_init` was not observed. `diag12` then showed only the white
      entry band at y=1500 and no orange `common_start` band, localizing the
      failure to the bootstrap mapping before `common_start`. That led to the
      missing boot_args copy above.
- [x] `diag13` (corrected loader, same kernel ladder) was flashed and read
      back byte-identically. It reached `arm_init` and printed
      `SWEET EARLY PANIC: _enable_timebase_event_stream: invalid bit index`,
      which is after `PE_init_platform` and before `ml_parse_cpu_topology`.
      That is the ADT SoC-base bug above, not the loader. `diag14` fixed the
      ADT and printed marks 1-7, then panicked in `arm_vm_init.c:1494` with
      `Assertion failed: (org_va & ARM_PGMASK) == 0`. That is the loader's
      4K-rounded `topOfKernelData`, not the kernel. `diag15` fixes it and is
      waiting for explicit permission to flash.

## Device runs

The phone is a `beyond2lte` SM-G975F with TWRP and root adb. The stock BOOT
partition was backed up before the first flash; the backup is
`out/device/boot-stock-G975FXXUHHXJ1.img` (57,671,680 B, SHA-256
`375d1c68faa9ea6e5b248b40169744332ce0063c17afebb77335f26cc8c9c596`). Every
test image was written with `dd` to `/dev/block/sda14`, synced, and read back
with the same SHA-256.

| Image | Kernel diagnostic | Observation |
| --- | --- | --- |
| diag2 | OSLAR NOP; white stage-0 band moved to y=1500 | white line visible: CPU enters XNU and runs `_start_first_cpu` |
| diag4/5/6 | entry and V=P markers; K0/K1 in the code cave | reached K0 at `0x74822c0`, not K1 at `0x74822e4` |
| diag9 | additional bars | no new bars |
| diag10 | additional bars | big white plus a thin white line about 25% of the way to magenta |
| diag11 | additional bars | no white line |
| fix | 32MB-aligned `virtual_base`; clean kernel | magenta handoff line at y=250 only; no white text at top-left |
| diag12 | entry + `common_start` + post-SCTLR ladder | white entry band at y=1500 only; no orange at y=1600 -> died in the bootstrap mapping |
| diag13 | corrected loader; same ladder | reached `arm_init`; then `SWEET EARLY PANIC: _enable_timebase_event_stream: invalid bit index` |
| diag14 | fixed ADT; same kernel/loader | marks 1-7 printed; then `SWEET EARLY PANIC: arm_vm_init.c:1494 Assertion failed: (org_va & ARM_PGMASK) == 0` |

The clean kernel's only pre-MMU marker is the stage-0 band at y=3008
(bottom of the panel, partly obscured), and its first post-MMU marker is
`sweet_early_mark(1)` at `arm_init` entry, which should draw white text at
the top-left through the `0xCA000000` V=P alias. `diag12` moved the entry
band to y=1500 and added bands at `common_start` and after `SCTLR_EL1`.
It showed the white entry band but no orange band, so the CPU enters
`_start_first_cpu` and dies in the bootstrap mapping before `common_start`.

The cause was the loader's missing boot_args copy: the kernel read stale
DRAM for `memSize`/`virtBase`/`physBase`, and `create_bootstrap_mapping()`
can spin in `create_l2_block_entries()` with a zero or bogus entry count.
That also explains why the earlier marker runs were inconsistent and why
the 32MB alignment fix alone changed nothing. `diag13` writes boot_args to
`ArgsPhysical` and uses the same kernel ladder.

`diag13` then reached `arm_init`, which confirms the loader fix. Its panic
is the ADT SoC-base bug: with `/arm-io/ranges` parent 0,
`pe_identify_machine()` returns before it reads the 26 MHz
`timebase-frequency`, so `wfe_timeout_configure()` underflows the event
index. `diag14` fixes the ADT; it does not change the kernel.

`diag14` then printed marks 1-7, so the timebase and CPU-topology path are
fixed. Its panic is `arm_vm_physmap_slide()` asserting
`(orig_va & ARM_PGMASK) == 0`: `topOfKernelData` was rounded to 4 KiB
(`0x9024db000`) while XNU 8796 uses 16 KiB pages, so the remainder-of-RAM
slide started at an unaligned virtual address. The loader now rounds both
the Mach-O end and `topOfKernelData` to 16 KiB (`0x9024dc000`); `diag15`
carries that loader with the same kernel and ADT.

## QEMU smoke test of the CI kernel

The CI kernel artifact was booted on the host to separate kernel problems
from the Exynos loader. This emulates the upstream SWEET board (GICv3,
`cortex-a76`), not the Exynos GICv2 path, so it does not validate the board
patches. It does show that the linked 8796 kernel runs past `arm_init`,
brings up the platform expert, the framebuffer and the VM subsystem.

```sh
python3 tools/mkadt.py /tmp/qemu.adt --qemu
python3 tools/mkpayload.py /tmp/opencode/newtree/kernel.development.sweet \
    /tmp/qemu.adt /tmp/payload-qemu.bin \
    --cmdline 'debug=0x14e serial=3 cpus=1 keepsyms=1 -enable_kprintf_spam'
python3 tools/qemu-sweet.py /tmp/payload-qemu.bin /tmp/qemu-run --secs 30 \
    --kernel /tmp/opencode/newtree/kernel.development.sweet --fail-on-panic
```

Result (2026-12-05):

- kernel `4a70545a...` (16,687,360 B), same hash as the CI artifact;
- QEMU 11.1.3, `-M virt,gic-version=3 -cpu cortex-a76`, 30 s, exit 0, no
  panic and an empty `qemu.log`;
- decoded console (75 lines) reaches `SWEET: platform expert registered`,
  `SWEET FB: AppleCLCD 1080x2400`, `SWEET HID: touch registered`,
  `VM bootstrap done` and `ATM subsystem is initialized`;
- `result.json` says `incomplete_decode` only because 14 glyphs in the
  circular snapshot were unknown to the decoder (`snapshot_only: true`).

## Local checks that passed

```sh
python3 tools/beyond2lte/board.py --check
python3 tools/beyond2lte/mkadt.py --check
python3 tools/beyond2lte/mkpayload.py --self-test
python3 tools/beyond2lte/package_boot.py --self-test
tools/beyond2lte/test_boot_image.sh   # synthetic full BOOT image
cc -std=c11 -Wall -Wextra -Werror -I. boot/beyond2lte/test_boot_args.c -o /tmp/b2l-abi
make loader   # B2L loader core self-test OK: 736-byte boot_args
make check    # all of the above
```

## Next actions (in order)

1. **Build `diag16` (no flash yet).** Board patches 0083/0084 and the loader
   `cpus=1` change are staged. Push, let the kernel job build, download
   `kernel.development.sweet`, rebuild the loader/FD/BOOT image, and record
   every SHA-256 here. Do not flash without an explicit go.
2. Expected: marks 1..7, then 15 (`arm_vm_init returned`), 16/19
   (`serial_init`), 20 (`kprintf startup complete`), the
   `BEYOND2LTE GIC: cpu=0 timer PPI 27 SGI 9 ...` line, the framebuffer
   console and IOKit. If CPU0 passes, `diag17` raises the loader to `cpus=6`
   to bring up the six ARM cores; M4 stays deferred.
3. Build the iOS 16.7.16 root image from the iPhone X IPSW. Only then storage
   (Exynos UFS), HFS+ root and launchd.

## Hardware facts carried over

These values are in `board/beyond2lte/board.json`; sources are the live
Exynos 9820 device tree and the vendor firmware profile used by the older
beyond2lte ports.

| Item | Value |
| --- | --- |
| Owned RAM arena | `0x900000000` + `0xFD800000`, top 1 MiB panic log |
| GIC distributor | `0x10101000`, 4 KiB |
| GIC CPU interface | `0x10102000`, 8 KiB |
| Virtual timer | PPI 27, 26 MHz counter |
| Clusters | 4x A55 (`Aff1=0`), 2x A75 (`Aff1=1`), 2x M4 (`Aff1=2`) |
| Framebuffer | `0xCA000000`, 20 MiB, 1440x3040, stride 5760 |
| Present to iOS | iPhone X 1125x2436, scale 3 |
| UFS | HCI `0x13d60000`, vendor page `0x13d61000` |
| Touch | sec_ts on HSI2C `0x104b0000` |
| PMIC | MAX77705 on HSI2C `0x15d60000` |

## Open questions

1. Does S-Boot/UEFI leave a usable GOP at `0xCA000000` on every panel and
   firmware revision?
2. Does the Exynos 9820 accept 16K translation granules in practice? The
   first boot keeps 16K because ios-sweet's bootstrap maths is proven there.
3. Which secure-world/EL2 carve-outs must stay out of the ADT memory arena?
4. ~~Can the loader hand the ADT at a kernel-virtual address that the 8796
   TTBR1 mapping already covers?~~ Resolved by the 32MB-aligned base: the
   ADT is at `virtBase + (virtual_end - virtual_base)` and the KVA mapping
   covers the whole 4GB from the aligned block.
