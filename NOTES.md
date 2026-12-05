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
- [x] `XnuLoader.efi` built locally against `~/Mu-Silicium` with
      `tools/beyond2lte/build_loader.sh`: 19,968 B PE32+ EFI application,
      ARM64 (`machine 0xaa64`), SHA-256
      `9b84435727792c8565c91f71b61f3695cbdf3c8e5753ce4646f170ea8b56191b`.
      It has not been run.
- [ ] The EFI build is not in CI; no EDK2 workspace is vendored. The package
      is staged as `Beyond2lteXnuPkg` so it never replaces another board's
      loader.
- [x] Firmware FD rebuilt with the embedded loader from this tree:
      `tools/beyond2lte/build_firmware.sh` replaces
      `beyond2ltePkg/B2LXnuEmbedded/XnuLoader.efi`, rebuilds the 4 MiB FD and
      verifies that the embedded PE32 section is byte-identical to the loader.
      FD SHA-256 `12ca96fb9f6b20ed3297282a4550dab34d83150afac974dd6123fda0c04be27e`.
- [x] Full BOOT v0 image assembled from BootShim + FD + reference DTB (kernel
      area) and the `B2LXNU03` payload (XNU + generated ADT) with
      `tools/beyond2lte/build_boot_image.sh` and a synthetic self-test in
      `make check`:
      - image 21,274,624 B, SHA-256
        `a237ea34b8ff3380d287cfcdf9570e2819c6ccbaccade39b46bb4373fd64260a`
      - payload 16,701,192 B, SHA-256
        `4041721e4cd9dd9aedf1c0601f0dce04d78cb2fcf5e3659b9bdbceba2ab055a5`
      - generated ADT 9,992 B, SHA-256
        `5d4895522806f5d4812022a3dbfff81389875bfb37e6945413c2acb8665d6e34`
      - kernel area 4,570,494 B: BootShim 112 B + FD 4,194,304 B + DTB
        376,078 B; DTB SHA-256
        `f64aa61f7cac4366db56011cedee6ade1211f2d14f31d349f0e782870534d5df`
      - reproducible with fixed ADT/payload seeds; the seed-pinned hashes are
        for this tree, not a claim that the image boots.
- [ ] No boot of this tree on the phone. Nothing here is device-verified.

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

1. First device run: flash `out/beyond2lte-boot.img` to the BOOT partition,
   then record UEFI markers, early framebuffer, first timer tick and the exact
   recovered console in this file.
2. Build the iOS 16.7.16 root image from the iPhone X IPSW. Only then storage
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
4. Can the loader hand the ADT at a kernel-virtual address that the 8796
   TTBR1 mapping already covers?
