# Architecture

The port has four layers. Each one has a single owner of its data.

```
board/beyond2lte/board.json          hardware contract (addresses, CPUs, panel)
        |
        +--> tools/beyond2lte/board.py       validate
        +--> tools/beyond2lte/mkadt.py       generate Apple device tree
        +--> tools/beyond2lte/mkpayload.py   kernel + ADT + seed trailer
        |
board/beyond2lte/patches/*.patch     XNU 8796 board code
        |
xnu/patches/*.patch                  ios-sweet providers (untouched)
        |
boot/beyond2lte/                     loader ABI (boot_args, payload, BOOT)
```

## Kernel layer

The machine config is still called `SWEET`; ios-sweet's provider patches
(HFS, libpthread, BearSSL, AMFI, IOSurface) are gated on that name. Adding a
second machine config name would mean maintaining a parallel copy of the whole
series. The board is selected with `-DBEYOND2LTE_BOARD=1` instead, which only
changes the Exynos-specific branches.

The board patch adds:

- `pexpert/pexpert/arm64/SWEET.h`: GICv2 bases, timer PPI 27, 26 MHz counter,
  framebuffer base, and `HAS_GIC_V3` disabled.
- `pexpert/pexpert/arm64/board_config.h`: three CPU clusters.
- `pexpert/arm/pe_fiq.c` and `pexpert/arm/beyond2lte_gicv2.h`: GICv2
  distributor/CPU-interface setup and acknowledge/EOI helpers.
- `osfmk/arm64/sleh.c`: Group 1 IRQ dispatch through the GICv2 CPU interface.
- `osfmk/arm64/start.s`, `sweet_early.c`, `arm_vm_init.c`: early framebuffer
  at `0xCA000000`, 1440x3040.
- `iokit/KernelConfigTables.cpp`: `SweetPlatformExpert` matches `D22AP` and
  `SweetCPU` matches `samsung,exynos9820`.
- `iokit/bsddev/IOKitBSDInit.cpp`: `ufsroot0` stays a sweet-only root option,
  so B2L never probes Qualcomm UFS/GENI/RPMh MMIO.

16K pages are retained for the first bring-up because ios-sweet's bootstrap
page-table arithmetic is proven at that granule. A 4K switch is a separate
change and must update `start.s` and `arm_vm_init.c` together.

## Device-tree layer

`mkadt.py` emits the tree XNU reads early: `/chosen`, `/cpus`, `/arm-io/gic`,
the framebuffer node, buttons, `/pram` and `/defaults`. The `/product` node is
copied from a real iPhone X (D22AP) device tree extracted from the IPSW. It is
an Apple artifact and is never committed; without it MobileGestalt falls back
to a generic identity.

The tree is data, not code: every address comes from `board.json`, and the
contract job parses the generated blob back and asserts the values.

## Boot layer

The phone cannot use `fastboot boot`. Samsung S-Boot loads the BOOT partition,
which contains BootShim, the beyond2lte UEFI firmware and a reference DTB, with
the `B2LXNU03` payload appended as a trailer. The UEFI application reads the
payload, owns the Exynos RAM arena, fills the XNU 8796 `boot_args`, exits boot
services and branches to the kernel. See [BOOT-CHAIN.md](BOOT-CHAIN.md).

The loader is split so most of it is testable on the host:

- `boot/beyond2lte/loader/b2l_boot_core.c` has no EFI calls. It validates the
  payload and Mach-O and fills the 736-byte `boot_args`; `make loader` runs it
  against a synthetic image.
- `boot/beyond2lte/uefi/XnuLoader/` is the EDK2 application. It reads the BOOT
  partition through `BlockIo`/`DiskIo`, allocates the fixed arena, calls the
  core and performs the MMU-off handoff.
- `tools/beyond2lte/build_loader.sh` stages both into an existing Mu-Silicium
  workspace. The firmware platform remains external.

The payload carries the ADT instead of regenerating it in firmware, so
`mkadt.py` remains the single source of truth.

## CI

`.github/workflows/beyond2lte.yml` has two jobs:

1. `contract` (Linux): board validation, ADT round-trip, payload and BOOT
   self-tests, boot-args compile check, loader-core test.
2. `kernel` (macOS 15 Intel, Xcode 15 preferred): fetch the pinned
   darwin-xnu-build, stage `xnu/patches/` then `board/beyond2lte/patches/`,
   build with `MACHINE_CONFIG=SWEET BEYOND2LTE_BOARD=1`, upload the kernel
   and log.

No job runs a device. A green kernel artifact is a compile result, not a boot
claim.
