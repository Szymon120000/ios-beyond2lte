# Hardware contract

The machine-readable copy is `board/beyond2lte/board.json`; this page explains
where the values come from and which ones are still uncertain.

## Exynos 9820 / Galaxy S10+

| Block | Value | Confidence |
| --- | --- | --- |
| SoC | `samsung,exynos9820` | confirmed by the live device tree |
| CPU clusters | 4x Cortex-A55, 2x Cortex-A75, 2x Samsung M4 | confirmed |
| MPIDR affinity | A55 `Aff1=0`, A75 `Aff1=1`, M4 `Aff1=2` | confirmed by PSCI on the older port |
| Counter | 26 MHz architected timer, virtual PPI 27 | confirmed |
| Interrupt controller | ARM GIC-400, distributor `0x10101000`, CPU interface `0x10102000` | confirmed |
| Owned RAM | `0x900000000` + `0xFD800000` (4056 MiB) | confirmed by the firmware memory profile |
| Panic log | top 1 MiB of the owned arena | design choice, matches ios-sweet |
| Framebuffer | `0xCA000000`, 20 MiB, 1440x3040, stride 5760 | firmware GOP; panel/firmware dependent |
| UFS | HCI `0x13d60000`, vendor page `0x13d61000` | vendor kernel source |
| Touch | sec_ts on HSI2C `0x104b0000` | vendor kernel source |
| PMIC | MAX77705 on HSI2C `0x15d60000`, pinctrl `0x15c30000` | vendor kernel source |

The RAM arena deliberately starts at the third DDR bank, above the low-bank
firmware, modem, camera and secure-world carve-outs. The kernel only owns what
the loader marks as `EfiLoaderData`; it does not assume the whole DRAM map.

## Identity presented to iOS

The userland is the iPhone X iOS 16.7.16 image. The ADT therefore presents:

| Property | Value | Why |
| --- | --- | --- |
| product | `iPhone10,3` | D22AP userland, gesture UI |
| target | `D22AP` | MobileGestalt and artwork |
| chip-id | `0x8015` | A11 |
| ECID | synthetic `0x42324C0000000001` | never the phone's real ECID |
| display-scale | 3 | 1125x2436 -> 375x812 points |
| security status | production 0, security mode 1 | development-fused activation path |

Do not put a real ECID, serial, IMEI or calibration blob in this repository.

## Panel note

The native panel is 1440x3040. The iOS framebuffer service is told to present
1125x2436 (iPhone X) and the CPU presentation path scales into the native
scanout. The framebuffer address is whatever the UEFI GOP leaves; the current
constant must be confirmed against the live GOP on each firmware revision.

## Still uncertain

1. The GOP base/size on S-Boot firmware other than the tested revision.
2. Whether the Exynos 9820 accepts 16K translation granules in EL1 on real
   hardware (the design keeps 16K from ios-sweet until measured).
3. The exact secure-world and EL2 reservations that must stay out of the ADT
   arena.
4. The UFS host register programming needed after the UEFI handoff; the old
   port's driver is a reference, not a drop-in for XNU 8796.
