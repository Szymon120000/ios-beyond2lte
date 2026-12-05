# Port plan

## Ground rules

- Start from ios-sweet, not from the older beyond2lte trees. They are hardware
  references; code arrives as reviewed patches with a test or a source.
- Keep `xnu/patches/` intact. Board changes live in `board/beyond2lte/patches/`
  and are selected with `BEYOND2LTE_BOARD=1`.
- No device-boot claim without a recovered log or a photograph of this tree.

## Milestone 1: compilable B2L kernel (this tree)

- [x] Seed from ios-sweet `45263be`; keep `upstream` remote.
- [x] `board/beyond2lte/board.json` contract and validator.
- [x] Consolidated board patch: GICv2, timer PPI 27, three clusters, early
      framebuffer, platform/CPU personalities, `ufsroot0` guard.
- [x] Apple device-tree generator with round-trip self-test.
- [x] XNU 8796 `boot_args` ABI pinned and compile-checked.
- [x] `B2LXNU03` payload and Android BOOT v0 packagers with self-tests.
- [x] CI workflow staging both patch series.
- [x] First green kernel run: `47543474157` (2026-12-05), artifact
      `beyond2lte-kernel`; record is in `NOTES.md`.
- [x] Confirm the board patch applies after the current upstream series
      (0082/0083 applied cleanly after 81 upstream patches).

## Milestone 2: loader and first console

- Keep 16K pages for the first boot.
- [x] Port the loader core and EFI application; `make loader` covers the
      payload/Mach-O/`boot_args` contract on the host.
- [x] Build `XnuLoader.efi` against Mu-Silicium (19,968 B PE32+ ARM64,
      SHA-256 recorded in `NOTES.md`).
- [ ] Build the firmware blob and package a BOOT image.
- Acceptance on device: early B2L marker, then timer ticks. No userspace yet.

## Milestone 3: storage and userspace

- Port the Exynos UFS host driver: GPT discovery, bounded read/write, flush.
- Mount the journaled HFS+ root inside `userdata`.
- Start launchd and the dyld shared cache from the iPhone X 16.7.16 image.
- Acceptance: launchd and the system daemons start; the persistent log ring is
  readable from recovery.

## Milestone 4: display and input

- IOSurface + IOMobileFramebuffer presentation at 1125x2436.
- sec_ts touch over HSI2C.
- MAX77705 charger/fuel gauge and physical buttons.
- Acceptance: lock screen, touch, working buttons.

## Milestone 5: SMP and UI stability

- PSCI CPU_ON for A75 and M4; per-cluster placement.
- SpringBoard/backboardd stability and software CoreAnimation performance.
- Acceptance: home screen, Settings and Control Center usable.

## Non-goals for the first boot

Wi-Fi, Bluetooth, cellular, audio, camera, sensors, GPS, SEP/Face ID and GPU
acceleration are out of scope until the kernel and userspace are stable.
