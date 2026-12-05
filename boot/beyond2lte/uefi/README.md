# XnuLoader (UEFI)

Standalone AArch64 UEFI application that turns the BOOT partition into an XNU
8796 handoff.

## What it does

1. Finds the GPT `BOOT` partition through `BlockIo`/`DiskIo`.
2. Reads the Android BOOT v0 header and locates the `B2LXNU03` trailer.
3. Validates the payload and the thin arm64 `MH_EXECUTE` kernel.
4. Allocates the fixed `0x900000000` / `0xFD800000` arena as `EfiLoaderData`.
5. Copies every kernel segment, then the ADT and the 736-byte `boot_args`.
6. Cleans to PoC, invalidates to PoU, disables the MMU/caches and branches to
   the physical entry with `x0` = physical `boot_args`.

Only the boot CPU is started; `SweetCPU` brings the other seven up with PSCI.

## Build

The firmware platform is external. Point the script at an existing
Mu-Silicium/EDK2 workspace:

```sh
WORKSPACE=~/Mu-Silicium \
CLANG_BIN=/path/to/llvm/bin \
  tools/beyond2lte/build_loader.sh
```

Output:

```
$WORKSPACE/Build/Beyond2lteXnu/RELEASE_CLANGPDB/AARCH64/XnuLoader.efi
```

The script stages this directory unchanged, so the relative includes
(`../../loader/...`) resolve exactly as in git. It does not download or
modify the Mu-Silicium platform.

## Host test

`make loader` compiles `../loader/b2l_boot_core.c` with a synthetic kernel,
payload and arena. No EDK2 is needed and no device is touched.

## Files

| File | Role |
| --- | --- |
| `XnuLoader.c` | GOP setup, arena ownership, placement, `ExitBootServices` |
| `BootPayload.c` | read-only BOOT partition scan and payload load |
| `XnuHandoff.S` | cache clean and MMU-off branch |
| `boot_core.c` | EDK2 wrapper around the host-tested core |
| `Beyond2lteXnuPkg.dsc` | platform description for the EDK2 build |

## Status

Source-complete for the first console, built against Mu-Silicium on
2026-12-05 (`XnuLoader.efi`, 19,968 B PE32+ ARM64). It has **not** been run;
the core is host-tested, the EFI application is not device-tested.
