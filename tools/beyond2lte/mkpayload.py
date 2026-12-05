#!/usr/bin/env python3
"""Build and verify the B2LXNU03 trailer consumed by the beyond2lte loader.

Layout (all little-endian):

    offset  size  field
    0       8     magic "B2LXNU03"
    8       4     version 3
    12      4     header size 304
    16      8     kernel size
    24      8     ADT size
    32      8     kernel offset (304)
    40      8     ADT offset (4 KiB aligned after the kernel)
    48      256   /chosen random seed
    304     ...   Mach-O kernel
    ...     ...   padding to the ADT offset
    ...     ...   Apple device tree

The ADT travels in the payload so the loader only copies bytes; it does not
regenerate the device tree in firmware.

Usage:
    python3 tools/beyond2lte/mkpayload.py --kernel K --adt A OUT
    python3 tools/beyond2lte/mkpayload.py --check OUT
    python3 tools/beyond2lte/mkpayload.py --self-test
"""
from __future__ import annotations

import argparse
import os
import struct
import sys
import tempfile

MAGIC = b"B2LXNU03"
VERSION = 3
HEADER_SIZE = 304
SEED_SIZE = 256
HEADER = struct.Struct("<8sIIQQQQ")
ADT_ALIGN = 0x1000
MH_MAGIC_64 = 0xFEEDFACF
CPU_TYPE_ARM64 = 0x0100000C


class PayloadError(ValueError):
    pass


def _read_kernel(path):
    data = open(path, "rb").read()
    if len(data) < 32:
        raise PayloadError("kernel is too small to be a Mach-O")
    magic, cputype = struct.unpack_from("<II", data, 0)
    if magic != MH_MAGIC_64:
        raise PayloadError(f"{path}: not a thin 64-bit Mach-O (magic {magic:#x})")
    if cputype != CPU_TYPE_ARM64:
        raise PayloadError(f"{path}: not arm64 (cputype {cputype:#x})")
    return data


def build(kernel_path, adt_path, seed=None):
    kernel = _read_kernel(kernel_path)
    adt = open(adt_path, "rb").read()
    if not adt:
        raise PayloadError("ADT is empty")
    if seed is None:
        seed = os.urandom(SEED_SIZE)
    if len(seed) != SEED_SIZE:
        raise PayloadError(f"seed must be {SEED_SIZE} bytes")

    adt_offset = HEADER_SIZE + len(kernel)
    adt_offset = (adt_offset + ADT_ALIGN - 1) & ~(ADT_ALIGN - 1)
    header = HEADER.pack(MAGIC, VERSION, HEADER_SIZE, len(kernel), len(adt),
                         HEADER_SIZE, adt_offset) + seed
    assert len(header) == HEADER_SIZE
    payload = header + kernel
    payload += b"\0" * (adt_offset - len(payload))
    payload += adt
    return payload


def parse(payload):
    if len(payload) < HEADER_SIZE:
        raise PayloadError("payload shorter than its header")
    magic, version, header_size, kernel_size, adt_size, kernel_off, adt_off = \
        HEADER.unpack_from(payload, 0)
    if magic != MAGIC:
        raise PayloadError(f"bad magic {magic!r}, expected {MAGIC!r}")
    if version != VERSION or header_size != HEADER_SIZE:
        raise PayloadError(f"unsupported version/header {version}/{header_size}")
    if kernel_off != HEADER_SIZE:
        raise PayloadError("kernel offset is not the end of the header")
    if adt_off % ADT_ALIGN:
        raise PayloadError("ADT offset is not page aligned")
    if adt_off < kernel_off + kernel_size:
        raise PayloadError("ADT overlaps the kernel")
    if adt_off + adt_size != len(payload):
        raise PayloadError("payload length does not match header sizes")
    if kernel_size < 32:
        raise PayloadError("kernel too small")
    magic, cputype = struct.unpack_from("<II", payload, kernel_off)
    if magic != MH_MAGIC_64 or cputype != CPU_TYPE_ARM64:
        raise PayloadError("payload does not contain a thin arm64 Mach-O")
    if adt_size == 0:
        raise PayloadError("empty ADT")
    return {
        "version": version,
        "kernel_size": kernel_size,
        "adt_size": adt_size,
        "adt_offset": adt_off,
        "seed": bytes(payload[HEADER.size:HEADER_SIZE]),
    }


def self_test():
    with tempfile.TemporaryDirectory() as tmp:
        kernel = os.path.join(tmp, "kernel")
        adt = os.path.join(tmp, "adt")
        out = os.path.join(tmp, "payload")
        # Synthetic thin arm64 Mach-O: header plus one page of segment bytes.
        open(kernel, "wb").write(struct.pack("<IIII", MH_MAGIC_64, CPU_TYPE_ARM64, 0, 2)
                                 + bytes(8192))
        open(adt, "wb").write(b"adt-test" * 64)
        blob = build(kernel, adt, seed=b"\xa5" * SEED_SIZE)
        info = parse(blob)
        assert info["kernel_size"] == 8208
        assert info["adt_size"] == 512
        assert info["adt_offset"] % ADT_ALIGN == 0
        assert info["seed"] == b"\xa5" * SEED_SIZE
        open(out, "wb").write(blob)
        assert parse(open(out, "rb").read())["kernel_size"] == 8208
        # Every truncated form must be rejected.
        for cut in (0, 16, HEADER_SIZE - 1, len(blob) - 1):
            try:
                parse(blob[:cut])
            except PayloadError:
                pass
            else:
                raise AssertionError(f"truncated payload at {cut} accepted")
    print("B2LXNU03 self-test OK")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", nargs="?")
    parser.add_argument("--kernel")
    parser.add_argument("--adt")
    parser.add_argument("--seed", help="256-byte seed, hex")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)

    if args.self_test:
        self_test()
        return 0
    if args.check:
        if not args.output:
            parser.error("--check needs a payload path")
        try:
            info = parse(open(args.output, "rb").read())
        except (OSError, PayloadError) as exc:
            print(f"payload: {exc}", file=sys.stderr)
            return 1
        print(f"payload OK: kernel {info['kernel_size']} B, ADT {info['adt_size']} B "
              f"at {info['adt_offset']:#x}")
        return 0
    if not (args.output and args.kernel and args.adt):
        parser.error("need --kernel, --adt and an output path")
    seed = bytes.fromhex(args.seed) if args.seed else None
    try:
        payload = build(args.kernel, args.adt, seed)
    except (OSError, PayloadError) as exc:
        print(f"payload: {exc}", file=sys.stderr)
        return 1
    with open(args.output, "wb") as handle:
        handle.write(payload)
    print(f"{args.output}: {len(payload)} bytes", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
