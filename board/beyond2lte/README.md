# beyond2lte board layer

Target: Samsung Galaxy S10+ `SM-G975F`, Exynos 9820.

The XNU machine config stays named `SWEET` because the ios-sweet provider
patches are gated on it. `BEYOND2LTE_BOARD=1` selects the Exynos paths without
renaming the machine config.

## Files

| File | Purpose |
| --- | --- |
| `board.json` | the only copy of the device addresses and topology |
| `patches/0082-beyond2lte-xcode16-iig.patch` | `IORPC.kernelContent` for newer Xcode `iig` |
| `patches/0083-beyond2lte-board.patch` | XNU 8796 board layer |
| `dts/beyond2lte.dts` | documentation-grade hardware tree |

## Patch contents

`0082-beyond2lte-xcode16-iig.patch` adds the `kernelContent` member to
`IORPC` under `KERNEL`, matching what Xcode 16's `iig` emits. It is harmless
with Xcode 15 and keeps the build working on `macos-15-intel`.

`0083-beyond2lte-board.patch` applies after the full `xnu/patches/` series:

- `makedefs/MakeInc.def`: adds `-DBEYOND2LTE_BOARD=1` to the `SWEET` flags.
- `pexpert/pexpert/arm64/SWEET.h`: GICv2 bases `0x10101000`/`0x10102000`,
  timer PPI 27, 26 MHz counter, framebuffer `0xCA000000`; disables
  `HAS_GIC_V3`.
- `pexpert/pexpert/arm64/board_config.h`: three CPU clusters (A55/A75/M4).
- `pexpert/pexpert/arm/beyond2lte_gicv2.h` and `pexpert/arm/pe_fiq.c`:
  GICv2 distributor and CPU-interface setup, Group 1.
- `osfmk/arm64/sleh.c`: GICv2 acknowledge/EOI IRQ dispatch.
- `osfmk/arm64/start.s`, `sweet_early.c`, `arm_vm_init.c`: early framebuffer
  at `0xCA000000`, 1440x3040, stride 5760.
- `iokit/KernelConfigTables.cpp`: `D22AP` platform and `samsung,exynos9820`
  CPU personalities.
- `iokit/bsddev/IOKitBSDInit.cpp`: `ufsroot0` remains sweet-only.

## Hardware contract

| Item | Value |
| --- | --- |
| RAM arena | `0x900000000` + `0xFD800000`, panic log carved from the top |
| GIC distributor | `0x10101000`, 4 KiB |
| GIC CPU interface | `0x10102000`, 8 KiB |
| Timer | virtual PPI 27, 26 MHz |
| CPU clusters | A55 `Aff1=0`, A75 `Aff1=1`, M4 `Aff1=2` |
| Framebuffer | `0xCA000000`, 20 MiB |
| Native panel | 1440x3040, 5760-byte stride |
| Presented iOS panel | 1125x2436 |

`tools/beyond2lte/board.py --check` is the authority; this table is a reading
aid and must match `board.json`.

## Known gaps

- 16K pages are retained from the SWEET machine config. The Exynos cores
  advertise the granule, but it is unverified on this kernel. A 4K switch
  needs matching `start.s` and `arm_vm_init.c` changes.
- The early framebuffer assumes the UEFI GOP leaves a 1440x3040 BGRA surface
  at `0xCA000000`. Confirm against the live GOP before trusting it.
- Qualcomm-only sweet drivers still compile in; their entry points are not
  reachable under `BEYOND2LTE_BOARD`. They only touch hardware behind boot
  arguments.
- No Exynos UFS driver, touch driver, display service or loader exists in this
  tree yet.
- The board patch has not been through a green CI run in this repository.
- No on-device boot of this tree is claimed.
