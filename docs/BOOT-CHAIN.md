# Boot chain

```
Samsung S-Boot
  -> BootShim
    -> beyond2lte UEFI firmware
      -> XnuLoader
        -> XNU 8796
```

The phone has no `fastboot boot`. The BOOT partition is written through
Samsung's download mode (Odin/Heimdall) or recovery. The loader is an EFI
application because the beyond2lte UEFI port already provides the memory map,
GOP, storage and the S-Boot handoff.

## BOOT image

The image is an Android BOOT v0 container:

```
+--------------------------+ 0
| BOOT v0 header (1632 B)  |
| zero padding to 2048 B   |
+--------------------------+ page
| kernel area:             |
|   BootShim               |
|   UEFI firmware FD       |
|   reference DTB          |
| zero padding to a page   |
+--------------------------+ page + align(kernel_size)
| B2LXNU03 payload trailer |
+--------------------------+
```

`tools/beyond2lte/package_boot.py` writes the container and verifies it: the
header occupies the first 2048-byte page, the kernel area starts on the next
page, and the trailer starts at `page_size + align(kernel_size)`. The kernel
area is produced by the UEFI build; this repository does not duplicate the
Mu-Silicium platform port.

### Firmware FD

`tools/beyond2lte/build_firmware.sh` embeds this tree's `XnuLoader.efi` in a
prepared `beyond2ltePkg` overlay, rebuilds the 4 MiB FD, and compares the
embedded PE32 section with the input loader:

```sh
WORKSPACE=~/Mu-Silicium \
LOADER=~/Mu-Silicium/Build/Beyond2lteXnu/RELEASE_CLANGPDB/AARCH64/XnuLoader.efi \
CLANG_BIN=/usr/bin tools/beyond2lte/build_firmware.sh
```

### Assembling the image

`tools/beyond2lte/build_boot_image.sh` validates the BootShim header
(`ARM\x64`, matching `FD_BASE`/`FD_SIZE`), the 4 MiB FD, the FDT magic, builds
the `B2LXNU03` payload (generating the ADT if needed), writes the BOOT v0
container and prints hashes:

```sh
KERNEL=kernel.development.sweet \
FIRMWARE=SILICIUM_UEFI.fd \
DTB=beyond2lte.dtb \
SHIM=BootShim.bin \
OUT=out/beyond2lte-boot.img \
  tools/beyond2lte/build_boot_image.sh
```

`ADT_SEED` and `PAYLOAD_SEED` pin the two random seeds for a reproducible
image. `tools/beyond2lte/test_boot_image.sh` runs the same path with synthetic
inputs in `make check` and rejects a BootShim whose copy size differs from the
FD.

## B2LXNU03 payload

All values are little-endian.

| Offset | Size | Field |
| --- | --- | --- |
| 0 | 8 | magic `B2LXNU03` |
| 8 | 4 | version 3 |
| 12 | 4 | header size 304 |
| 16 | 8 | kernel size |
| 24 | 8 | ADT size |
| 32 | 8 | kernel offset (304) |
| 40 | 8 | ADT offset, 4 KiB aligned after the kernel |
| 48 | 256 | `/chosen` random seed |
| 304 | ... | thin arm64 XNU Mach-O |
| ... | ... | padding |
| ... | ... | Apple device tree |

The ADT travels in the payload so the loader only validates and copies bytes.
Both the packager and the verifier reject a non-arm64 Mach-O, overlapping
sections, a misaligned ADT and a length mismatch.

## XNU 8796 boot_args

XNU 8796 uses a 736-byte `boot_args` with a 608-byte command line. The older
beyond2lte loader targets XNU 12377, whose `boot_args` is 1152 bytes with a
1024-byte command line. The shared prefix ends at `CommandLine`, but
`bootFlags` moves from 1136 to 720 and `memSizeActual` from 1144 to 728, so a
12377 loader silently corrupts the 8796 record.

`boot/beyond2lte/boot_args_8796.h` pins every offset and is compiled with
`-Werror` in CI.

## Loader implementation

| Path | Role |
| --- | --- |
| `boot/beyond2lte/loader/b2l_boot_core.c` | host-tested parser, Mach-O checks, `boot_args` |
| `boot/beyond2lte/loader/test_boot_core.c` | synthetic kernel/payload/arena test |
| `boot/beyond2lte/uefi/XnuLoader/` | EFI application, BOOT reader, handoff trampoline |
| `boot/beyond2lte/uefi/Beyond2lteXnuPkg.dsc` | EDK2 platform description |
| `tools/beyond2lte/build_loader.sh` | stage the package into a Mu-Silicium workspace |
| `tools/beyond2lte/build_firmware.sh` | embed the loader and rebuild the 4 MiB FD |
| `tools/beyond2lte/build_boot_image.sh` | assemble and verify the full BOOT v0 image |
| `tools/beyond2lte/test_boot_image.sh` | synthetic end-to-end image test |

`make loader` compiles the core on the host. Building `XnuLoader.efi` needs a
prepared EDK2 workspace:

```sh
WORKSPACE=~/Mu-Silicium CLANG_BIN=/path/to/llvm/bin \
  tools/beyond2lte/build_loader.sh
```

The EFI application allocates the whole `0xFD800000` arena at
`0x900000000` with `AllocateAddress`, verifies it is one `EfiLoaderData`
descriptor, copies every kernel segment, places the ADT and `boot_args` after
the kernel, and re-checks the map across `ExitBootServices` retries. It
starts only the boot CPU; `SweetCPU` brings the other seven up with PSCI.

`XnuLoader.efi` was built against Mu-Silicium on 2026-12-05 (19,968 B PE32+
ARM64); it has not been run on the phone.

## Loader responsibilities

1. Locate the Android BOOT partition (GPT + `BlockIo`).
2. Validate the BOOT v0 header and the `B2LXNU03` trailer.
3. Validate the Mach-O: `0xfeedfacf`, `CPU_TYPE_ARM64`, `MH_EXECUTE`, every
   segment inside the file, page-aligned and non-overlapping, entry inside an
   executable segment.
4. Allocate the `0x900000000` / `0xFD800000` arena as owned `EfiLoaderData`
   and keep firmware, EL2 and framebuffer reservations out of it.
5. Copy the kernel, the ADT and the seed; fill `boot_args`:
   `virtBase`, `physBase`, `memSize`, `topOfKernelData`, `Video`,
   `machineType`, `deviceTreeP` (kernel virtual), `deviceTreeLength`,
   `CommandLine`, `bootFlags`, `memSizeActual`.
6. `ExitBootServices` with a fresh map key, clean to PoC, invalidate to PoU,
   disable MMU/D-cache/I-cache, branch to the physical entry with `x0` =
   physical `boot_args`.

No secondary CPU is started by the loader; `SweetCPU` brings them up with
PSCI.

## First console

There is no usable serial console on the retail board (the debug UART is wired
as SPI). The kernel draws its early console into the framebuffer. The first
acceptance is a visible B2L marker followed by timer ticks, plus the persistent
log ring if storage is already up. A red marker means the loader rejected an
image; it is not a kernel fault.
