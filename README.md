# ios-beyond2lte

**Apple's XNU / iOS 16 on the Samsung Galaxy S10+ (Exynos 9820).**

This is a new bring-up tree for the Galaxy S10+ `SM-G975F` (`beyond2lte`),
built on [dipa-studio/ios-sweet](https://github.com/dipa-studio/ios-sweet)
(XNU 8796 + the iPhone X iOS 16.7.16 userland) with a fresh Exynos 9820 board
layer. [oosexgang/hakios-xnu-kernel](https://github.com/oosexgang/hakios-xnu-kernel)
is the reference for the data-driven port layout, loader contract and staged
hardware bring-up.

**Pinned to iOS 16.7.16 (20H392), not iOS 26.** The kernel is XNU 8796 and
the userland is the iPhone X iOS 16 image. `board.json` records the pin and
`tools/beyond2lte/board.py --check` rejects anything that is not iOS 16.x.

> **Status: kernel bring-up scaffold.** The board contract, Apple device-tree
> generator, boot-args ABI and payload packager are in place and checked in
> CI. The Exynos board patch is staged for the CI kernel build but has not run
> there yet. **No boot of this tree on the phone is claimed.** The previous
> beyond2lte ports are intentionally not continued here; they remain hardware
> references only.

## Why a new tree

ios-sweet reaches the iOS 16 home screen on the Qualcomm SM7150 Redmi Note 10
Pro. Its portable parts are the non-Apple ARM64 machine config, the built-in
libpthread/HFS/BearSSL providers, AMFI sandbox compatibility, the
IOSurface/display services and the userspace bring-up. The Exynos side is a
different platform:

| Area | sweet (SM7150) | beyond2lte (Exynos 9820) |
| --- | --- | --- |
| Interrupts | GICv3, Group 1 IRQ | GICv2 (GIC-400), Group 1 IRQ |
| Timer | PPI 19, 19.2 MHz | PPI 27, 26 MHz |
| CPUs | 6x A55 + 2x A76, PSCI | 4x A55 + 2x A75 + 2x M4, PSCI |
| RAM | upper bank at 1 GiB | bank at `0x900000000`, 4056 MiB usable |
| Boot | Android `fastboot boot` + shim | Samsung S-Boot + UEFI + XnuLoader |
| Panel | 1080x2400 | 1440x3040 native, iPhone X 1125x2436 presented |
| Touch / power | Goodix GT9896 / PM6150 | sec_ts / MAX77705 |
| Storage | Qualcomm UFS | Exynos UFS |

The kernel machine config keeps the name `SWEET` because the upstream patch
series gates its reusable providers on it. `BEYOND2LTE_BOARD=1` selects the
Exynos paths.

## Layout

```
board/beyond2lte/        board contract, patch series, DTS, notes
boot/beyond2lte/         XNU 8796 boot_args ABI and loader contract
docs/                    architecture, hardware, boot chain, plan, testing
tools/beyond2lte/        board check, ADT generator, payload/BOOT packagers
shim/  tools/  xnu/      ios-sweet base (upstream)
.github/workflows/       contract + kernel CI
```

Everything device-specific is data. `board/beyond2lte/board.json` is the single
source of truth; `tools/beyond2lte/board.py --check` validates it and the ADT
generator reads it. Addresses are not copied into three different scripts.

## Quick start

No phone is needed for the host contract checks:

```sh
make check
```

or run them individually:

```sh
python3 tools/beyond2lte/board.py --check
python3 tools/beyond2lte/mkadt.py --check
python3 tools/beyond2lte/mkpayload.py --self-test
python3 tools/beyond2lte/package_boot.py --self-test
cc -std=c11 -Wall -Wextra -Werror -I. \
    boot/beyond2lte/test_boot_args.c -o /tmp/b2l-abi && /tmp/b2l-abi

mkdir -p out
python3 tools/beyond2lte/mkadt.py out/beyond2lte.adt --seed "$(printf '5a%.0s' {1..64})"
```

A real image needs the kernel and the firmware inputs:

```sh
# 1. Build the kernel (GitHub Actions macOS runner; see docs/UPSTREAM.md)
gh workflow run beyond2lte.yml -R Szymon120000/ios-beyond2lte
gh run download RUN_ID -R Szymon120000/ios-beyond2lte -n beyond2lte-kernel -D xnu/out

# 2. Generate the ADT, optionally with the real iPhone X /product node
BEYOND2LTE_D22AP_ADT=research/d22ap.adt \
  python3 tools/beyond2lte/mkadt.py out/beyond2lte.adt

# 3. Wrap the kernel and ADT
python3 tools/beyond2lte/mkpayload.py \
  --kernel xnu/out/kernel.development.sweet \
  --adt out/beyond2lte.adt out/beyond2lte-payload.bin

# 4. Package the firmware blob + payload trailer into a BOOT image
python3 tools/beyond2lte/package_boot.py \
  --kernel out/firmware-blob.bin \
  --trailer out/beyond2lte-payload.bin out/beyond2lte-boot.img
```

Step 4's firmware blob is produced by the beyond2lte UEFI build; the loader
side is specified in [docs/BOOT-CHAIN.md](docs/BOOT-CHAIN.md) and is the next
milestone.

## Boot chain

```
Samsung S-Boot
  -> BootShim
    -> beyond2lte UEFI firmware (Mu-Silicium platform port)
      -> XnuLoader (B2LXNU03 payload: Mach-O + ADT + seed)
        -> XNU 8796 -> Exynos UFS -> HFS+ userdata -> launchd -> SpringBoard
```

## Roadmap

1. **Kernel build** — Exynos GICv2, timer PPI 27, three CPU clusters, early
   framebuffer, personalities. *(CI scaffold in this tree)*
2. **Loader** — XNU 8796 `boot_args`, B2LXNU03 payload, UEFI application,
   first console line on device.
3. **Storage + userspace** — Exynos UFS driver, HFS+ root in `userdata`,
   launchd and the dyld shared cache.
4. **Display + input** — IOSurface/AppleCLCD presentation, sec_ts touch,
   MAX77705 buttons and battery.
5. **SMP + UI** — PSCI CPU_ON for A75/M4, SpringBoard stability, software
   CoreAnimation performance.

The detailed contract and open hardware questions are in
[docs/PORT-PLAN.md](docs/PORT-PLAN.md) and
[board/beyond2lte/README.md](board/beyond2lte/README.md).

## Safety

This is experimental. Installing an image into `userdata` erases Android user
data. Keep `persist`, `modemst1`, `modemst2`, `fsg`, `fsc`, `boot`, `dtbo` and
`vbmeta` backed up. Bootloaders, recovery, modem and persist partitions are
never modified by this project.

## Upstream and license

The tree is seeded from ios-sweet at `45263be`; its history is preserved under
the `upstream` remote. Board changes live in `board/beyond2lte/patches/` and
are applied after `xnu/patches/`. The project keeps ios-sweet's MIT license;
new files are MIT unless a file says otherwise.
