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
- [x] Two-patch board series:
      `board/beyond2lte/patches/0082-beyond2lte-xcode16-iig.patch` (IORPC
      compatibility for Xcode 16) and
      `0083-beyond2lte-board.patch` (`SWEET.h` Exynos constants, GICv2, timer
      PPI 27, three CPU clusters, early framebuffer, B2L platform/CPU
      personalities, and the `ufsroot0` guard).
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
- [x] `XnuLoader.efi` rebuilt locally against `~/Mu-Silicium` with
      `tools/beyond2lte/build_loader.sh`: 20,480 B PE32+ EFI application,
      ARM64 (`machine 0xaa64`), SHA-256
      `6b44e31a6778ab000f62b09e2190d4fbb45a75719bed60bc069835f7d2cff177`.
      The disassembly contains `and x11, x11, #0xfffffffffe000000`, i.e. the
      32MB mask is in the shipped binary. It has not been run.
- [ ] The EFI build is not in CI; no EDK2 workspace is vendored. The package
      is staged as `Beyond2lteXnuPkg` so it never replaces another board's
      loader.
- [x] Firmware FD rebuilt with the embedded loader from this tree:
      `tools/beyond2lte/build_firmware.sh` replaces
      `beyond2ltePkg/B2LXnuEmbedded/XnuLoader.efi`, rebuilds the 4 MiB FD and
      verifies that the embedded PE32 section is byte-identical to the loader.
      FD SHA-256 `5429c1b7f81be172fb0537a4899273a125a008859e383bc82e4b530cb31c1133`.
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
      so `arm_init` was not observed. The diagnostic image `diag12` is ready
      and is waiting for explicit permission to flash.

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

The clean kernel's only pre-MMU marker is the stage-0 band at y=3008
(bottom of the panel, partly obscured), and its first post-MMU marker is
`sweet_early_mark(1)` at `arm_init` entry, which should draw white text at
the top-left through the `0xCA000000` V=P alias. Seeing neither means the
kernel is failing before `arm_init`, not that the alignment fix was wrong.

The pre-MMU markers are inconsistent, but diag2 and diag10 prove the CPU
enters XNU and executes the early `start.s` code. The 32MB alignment bug is
the first source-confirmed explanation for the failure after the MMU is
enabled. It is not yet device-verified.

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

1. **Waiting for user permission to flash the diagnostic image.** Do not
   flash without an explicit go. `out/beyond2lte-diag12.img`, 21,274,624 B,
   SHA-256 `1cfaf3dcf1fb6e61cbc30372a3d82abe5a472f2ee545bc55d72532c01cbffdc8`;
   embedded kernel SHA-256
   `3ca92a39561e4198ef568c13e46c2a2f3186120479759feae01b5d56d128f17f`.
   It is the clean kernel plus three binary patches:
   - stage-0 band moved from y=3008 to y=1500 (white; proves entry),
   - orange 64x32 band at y=1600 at `common_start` entry (proves the
     bootstrap page tables were built),
   - purple 64x32 band at y=1700 immediately after `SCTLR_EL1` enables the
     MMU (proves the V=P mapping and the first post-MMU fetch),
   - the existing `sweet_early_mark(1)` white text at the top-left proves
     the KVA branch to `arm_init`.
2. Interpret the ladder: white 1500 only = entry ran but `common_start` was
   not reached; white+orange only = MMU enable/first V=P fetch failed;
   white+orange+purple but no top-left text = KVA mapping/`ret` to
   `arm_init` failed; top-left text = `arm_init` reached and the failure is
   later in early VM setup.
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
