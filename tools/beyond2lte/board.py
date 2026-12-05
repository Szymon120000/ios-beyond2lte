#!/usr/bin/env python3
"""Load and validate the beyond2lte hardware contract.

`board.json` is the single source of truth for the board layer. The ADT
generator, the boot-payload packager and the contract CI job read it instead
of keeping private copies of the Exynos addresses.

Usage:
    python3 tools/beyond2lte/board.py --check
    python3 tools/beyond2lte/board.py --dump
"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_PATH = os.path.join(HERE, "..", "..", "board", "beyond2lte", "board.json")

# The values below are ABI, not preferences. They are checked so a board-file
# edit cannot silently produce an image the XNU 8796 loader will misread.
BOOT_ARGS_SIZE = 736
BOOT_LINE_LENGTH = 608
PAYLOAD_MAGIC = b"B2LXNU03"


class BoardError(ValueError):
    pass


def _number(value, what):
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value, 0)
        except ValueError as exc:
            raise BoardError(f"{what}: not a number: {value!r}") from exc
    raise BoardError(f"{what}: expected int or numeric string, got {type(value).__name__}")


def _region(obj, what):
    return _number(obj["base"], f"{what}.base"), _number(obj["size"], f"{what}.size")


def load(path: str = DEFAULT_PATH) -> dict:
    with open(path, encoding="utf-8") as handle:
        board = json.load(handle)

    for key in ("name", "soc", "kernel", "userspace", "identity", "memory",
                "interrupts", "timebase_hz", "soc_base", "cpu_clusters",
                "display", "boot"):
        if key not in board:
            raise BoardError(f"missing required key: {key}")

    kernel = board["kernel"]
    if kernel.get("xnu") != "8796":
        raise BoardError("this port is pinned to XNU 8796 (iOS 16); not another generation")
    if kernel.get("machine_config") != "SWEET":
        raise BoardError("the ios-sweet provider patches require MACHINE_CONFIG=SWEET")
    if kernel.get("board_define") != "BEYOND2LTE_BOARD":
        raise BoardError("board define must be BEYOND2LTE_BOARD")
    if kernel.get("page_size") not in (4096, 16384):
        raise BoardError("page_size must be 4096 or 16384")

    userspace = board["userspace"]
    ios = str(userspace.get("ios", ""))
    if not ios.startswith("16."):
        raise BoardError(f"the userland must be iOS 16.x, not {ios or 'unspecified'}")
    if userspace.get("build") != "20H392":
        raise BoardError("the pinned iOS 16.7.16 build is 20H392")
    if userspace.get("product") != board["identity"].get("product"):
        raise BoardError("userspace product and identity product disagree")

    boot = board["boot"]
    if boot.get("boot_args_size") != BOOT_ARGS_SIZE:
        raise BoardError(f"XNU 8796 boot_args is {BOOT_ARGS_SIZE} bytes")
    if boot.get("boot_line_length") != BOOT_LINE_LENGTH:
        raise BoardError(f"XNU 8796 command line is {BOOT_LINE_LENGTH} bytes")
    if boot.get("payload_magic", "").encode() != PAYLOAD_MAGIC:
        raise BoardError(f"payload magic must be {PAYLOAD_MAGIC.decode()}")

    memory_base, memory_size = _region(board["memory"], "memory")
    panic_size = _number(board["memory"]["panic_log_size"], "memory.panic_log_size")
    if memory_base % 0x100000 or memory_size % 0x100000:
        raise BoardError("memory base and size must be 1 MiB aligned")
    if panic_size <= 0 or panic_size >= memory_size:
        raise BoardError("panic log must fit inside the owned arena")

    interrupts = board["interrupts"]
    gicd_base, _ = _region(interrupts["distributor"], "distributor")
    gicc_base, _ = _region(interrupts["cpu_interface"], "cpu_interface")
    soc_base = _number(board["soc_base"], "soc_base")
    if soc_base <= 0 or soc_base % 0x1000:
        raise BoardError("soc_base must be a positive 4 KiB-aligned address")
    if gicd_base < soc_base or gicc_base < soc_base:
        raise BoardError("GIC regions must be at or above soc_base")
    if not 16 <= interrupts["virtual_timer_intid"] <= 31:
        raise BoardError("virtual timer must be a PPI (16..31)")
    if not 0 <= interrupts["ipi_sgi"] <= 15:
        raise BoardError("IPI must be an SGI (0..15)")
    if _number(board["timebase_hz"], "timebase_hz") <= 0:
        raise BoardError("timebase_hz must be positive")

    cores = 0
    arm_mpidrs = set()
    for cluster in board["cpu_clusters"]:
        for key in ("name", "aff1", "cores", "mpidr", "clock_hz"):
            if key not in cluster:
                raise BoardError(f"cpu cluster missing {key}")
        count = int(cluster["cores"])
        if not 1 <= count <= 8:
            raise BoardError("cluster core count out of range")
        mpidrs = cluster["mpidr"]
        if not isinstance(mpidrs, list) or len(mpidrs) != count:
            raise BoardError(f"{cluster['name']}: mpidr list must match cores")
        for value in mpidrs:
            phys = _number(value, f"{cluster['name']}.mpidr")
            if not 0 <= phys <= 0xffff:
                raise BoardError(f"{cluster['name']}: MPIDR out of range: {phys:#x}")
            # The M4 pair aliases A55 CPU1's 0x100; MIDR disambiguates it.
            if cluster["name"] != "M4":
                if phys in arm_mpidrs:
                    raise BoardError(f"duplicate ARM MPIDR: {phys:#x}")
                arm_mpidrs.add(phys)
        cores += count
    if cores != 8:
        raise BoardError(f"Exynos 9820 exposes 8 cores, board has {cores}")

    display = board["display"]
    fb = display["framebuffer"]
    fb_base, fb_size = _region(fb, "display.framebuffer")
    stride = int(fb["stride"])
    if stride < int(fb["width"]) * 4 or stride % 4:
        raise BoardError("framebuffer stride must hold at least one 32-bit pixel per column")
    if stride * int(fb["height"]) > fb_size:
        raise BoardError("framebuffer reservation is smaller than width*height*4")
    _region({"base": fb_base, "size": fb_size}, "display.framebuffer")  # type check
    if int(display["presented"]["width"]) > int(fb["width"]):
        raise BoardError("presented width cannot exceed the native panel")
    if int(display["presented"]["height"]) > int(fb["height"]):
        raise BoardError("presented height cannot exceed the native panel")

    return board


def summary(board: dict) -> str:
    mem_base, mem_size = _region(board["memory"], "memory")
    gicd_base, gicd_size = _region(board["interrupts"]["distributor"], "gicd")
    gicc_base, gicc_size = _region(board["interrupts"]["cpu_interface"], "gicc")
    fb = board["display"]["framebuffer"]
    clusters = ", ".join(f"{c['cores']}x {c['name']}" for c in board["cpu_clusters"])
    return (
        f"{board['name']} ({board['display_name']}, {board['soc']})\n"
        f"  XNU {board['kernel']['xnu']} MACHINE_CONFIG={board['kernel']['machine_config']} "
        f"{board['kernel']['board_define']}=1, {board['kernel']['page_size'] // 1024}K pages\n"
        f"  iOS {board['userspace']['ios']} ({board['userspace']['build']}), "
        f"{board['userspace']['product']}\n"
        f"  RAM {mem_base:#x}+{mem_size:#x}, panic log {_number(board['memory']['panic_log_size'], 'panic'):#x}\n"
        f"  SoC base {_number(board['soc_base'], 'soc_base'):#x}\n"
        f"  GICv2 dist {gicd_base:#x}/{gicd_size:#x}, cpu {gicc_base:#x}/{gicc_size:#x}, "
        f"timer PPI {board['interrupts']['virtual_timer_intid']}, "
        f"counter {_number(board['timebase_hz'], 'timebase'):#x} Hz\n"
        f"  CPUs {clusters}\n"
        f"  panel {fb['width']}x{fb['height']} stride {fb['stride']} at {_number(fb['base'], 'fb'):#x}, "
        f"presents {board['display']['presented']['width']}x{board['display']['presented']['height']}\n"
    )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board", default=DEFAULT_PATH, help="path to board.json")
    parser.add_argument("--check", action="store_true", help="validate and print a summary")
    parser.add_argument("--dump", action="store_true", help="print the normalized board JSON")
    args = parser.parse_args(argv)

    try:
        board = load(args.board)
    except (OSError, BoardError) as exc:
        print(f"board: {exc}", file=sys.stderr)
        return 1

    if args.dump:
        print(json.dumps(board, indent=2))
    else:
        print(summary(board), end="")
    if args.check:
        print("board contract OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
