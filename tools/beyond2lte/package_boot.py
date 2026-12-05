#!/usr/bin/env python3
"""Package a kernel blob and an optional trailer into an Android BOOT v0 image.

The beyond2lte boot chain puts BootShim, the UEFI firmware and the reference
DTB in the kernel area, and appends the B2LXNU03 payload as a trailer. This
tool only writes the container; it does not create the firmware or claim the
result boots.

Usage:
    python3 tools/beyond2lte/package_boot.py --kernel K --trailer T OUT.img
    python3 tools/beyond2lte/package_boot.py --check OUT.img
    python3 tools/beyond2lte/package_boot.py --self-test
"""
from __future__ import annotations

import argparse
import hashlib
import os
import struct
import sys
import tempfile

MAGIC = b"ANDROID!"
NAME_SIZE = 16
CMDLINE_SIZE = 512
EXTRA_SIZE = 1024
HEADER_SIZE = 1632
PAGE = 2048

HEADER = struct.Struct(
    "<8s10I16s512s32s1024s"
)


def _align(value, page=PAGE):
    return (value + page - 1) & ~(page - 1)


def build(kernel_path, trailer_path=None, cmdline=b"", name=b"beyond2lte",
          kernel_addr=0x10008000, tags_addr=0x10000100, page_size=PAGE):
    kernel = open(kernel_path, "rb").read()
    trailer = open(trailer_path, "rb").read() if trailer_path else b""
    if not kernel:
        raise ValueError("kernel blob is empty")
    if page_size not in (2048, 4096):
        raise ValueError("page size must be 2048 or 4096")
    name = name[:NAME_SIZE].ljust(NAME_SIZE, b"\0")
    cmdline = cmdline[:CMDLINE_SIZE].ljust(CMDLINE_SIZE, b"\0")
    extra = b"\0" * EXTRA_SIZE
    digest = hashlib.sha1(kernel + trailer).digest().ljust(32, b"\0")
    header = HEADER.pack(
        MAGIC, len(kernel), kernel_addr, 0, 0, 0, 0, tags_addr, page_size,
        0, 0, name, cmdline, digest, extra)
    assert len(header) == HEADER_SIZE
    # Standard BOOT v0 placement: the header occupies one page, the kernel
    # starts on the next page, and the trailer starts at page +
    # align(kernel_size).  The UEFI loader relies on exactly this rule.
    blob = header + b"\0" * (page_size - HEADER_SIZE) + kernel
    blob += b"\0" * ((-len(blob)) % page_size)
    assert len(blob) == page_size + _align(len(kernel), page_size)
    blob += trailer
    return blob + b"\0" * ((-len(blob)) % page_size)


def parse(image):
    if len(image) < HEADER_SIZE:
        raise ValueError("image shorter than the BOOT header")
    fields = HEADER.unpack_from(image, 0)
    (magic, kernel_size, kernel_addr, ramdisk_size, ramdisk_addr, second_size,
     second_addr, tags_addr, page_size, header_version, os_version,
     name, cmdline, digest, extra) = fields
    if magic != MAGIC:
        raise ValueError(f"bad magic {magic!r}")
    if page_size not in (2048, 4096):
        raise ValueError("bad page size")
    if header_version != 0:
        raise ValueError("only BOOT v0 is supported")
    if ramdisk_size or second_size:
        raise ValueError("beyond2lte images carry no ramdisk or second stage")
    if kernel_size == 0 or page_size + kernel_size > len(image):
        raise ValueError("kernel size does not fit the image")
    trailer = page_size + _align(kernel_size, page_size)
    if trailer > len(image):
        raise ValueError("kernel padding runs past the image")
    if trailer != len(image) and image[trailer:trailer + 8] != b"B2LXNU03":
        raise ValueError("trailer is not a B2LXNU03 payload")
    return {
        "kernel_size": kernel_size,
        "kernel_addr": kernel_addr,
        "tags_addr": tags_addr,
        "page_size": page_size,
        "trailer_offset": trailer,
        "name": name.rstrip(b"\0").decode(errors="replace"),
        "cmdline": cmdline.rstrip(b"\0").decode(errors="replace"),
    }


def self_test():
    with tempfile.TemporaryDirectory() as tmp:
        kernel = os.path.join(tmp, "kernel")
        trailer = os.path.join(tmp, "trailer")
        image = os.path.join(tmp, "boot.img")
        open(kernel, "wb").write(b"firmware" * 1000)
        open(trailer, "wb").write(b"B2LXNU03" + bytes(4096))
        blob = build(kernel, trailer, cmdline=b"debug=0x8")
        info = parse(blob)
        assert info["kernel_size"] == 8000
        assert info["name"] == "beyond2lte"
        assert info["cmdline"] == "debug=0x8"
        assert info["trailer_offset"] == PAGE + 8192
        assert blob[PAGE:PAGE + 8000] == b"firmware" * 1000
        assert blob[info["trailer_offset"]:info["trailer_offset"] + 8] == b"B2LXNU03"
        assert len(blob) % PAGE == 0
        open(image, "wb").write(blob)
        assert parse(open(image, "rb").read())["kernel_size"] == 8000
        for bad in (b"", b"ANDROID!", blob[:100]):
            try:
                parse(bad)
            except ValueError:
                pass
            else:
                raise AssertionError("malformed image accepted")
    print("BOOT v0 self-test OK")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", nargs="?")
    parser.add_argument("--kernel")
    parser.add_argument("--trailer")
    parser.add_argument("--cmdline", default="")
    parser.add_argument("--name", default="beyond2lte")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)

    if args.self_test:
        self_test()
        return 0
    if args.check:
        if not args.output:
            parser.error("--check needs an image path")
        try:
            info = parse(open(args.output, "rb").read())
        except (OSError, ValueError) as exc:
            print(f"boot image: {exc}", file=sys.stderr)
            return 1
        print(f"boot image OK: {info['name']}, kernel {info['kernel_size']} B, "
              f"page {info['page_size']}, cmdline {info['cmdline']!r}")
        return 0
    if not (args.output and args.kernel):
        parser.error("need --kernel and an output path")
    try:
        blob = build(args.kernel, args.trailer, args.cmdline.encode(), args.name.encode())
    except (OSError, ValueError) as exc:
        print(f"boot image: {exc}", file=sys.stderr)
        return 1
    with open(args.output, "wb") as handle:
        handle.write(blob)
    print(f"{args.output}: {len(blob)} bytes", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
