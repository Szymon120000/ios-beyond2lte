#!/usr/bin/env python3
"""Generate the Apple Device Tree (ADT) contract for the beyond2lte port.

This is the tree the XNU 8796 loader hands to the kernel. It is derived from
`board/beyond2lte/board.json`; no address is duplicated here. The optional
`/product` node is copied from a real iPhone X (D22AP) DeviceTree extracted
from the IPSW, because MobileGestalt needs it for the iPhone userland
identity. That file is an Apple artifact and is never committed.

Usage:
    python3 tools/beyond2lte/mkadt.py out/beyond2lte.adt [--dump]
    python3 tools/beyond2lte/mkadt.py --check
"""
from __future__ import annotations

import argparse
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, ".."))

import adt  # noqa: E402  (tools/adt.py from ios-sweet)
import board as boardmod  # noqa: E402

u32 = lambda *v: struct.pack("<%dI" % len(v), *v)
u64 = lambda *v: struct.pack("<%dQ" % len(v), *v)
cstr = lambda s: s.encode() + b"\0"


def node(name, props=(), children=()):
    n = adt.Node()
    n.props = [("name", 0, cstr(name))] + [(k, 0, v) for k, v in props]
    n.children = list(children)
    return n


def _product_node(path):
    if not path:
        return []
    if not os.path.exists(path):
        print(f"warning: {path} missing; no /product node", file=sys.stderr)
        return []
    root, _ = adt.parse(open(path, "rb").read())
    for child in root.children:
        props = dict((k, v) for k, f, v in child.props)
        if props.get("name") == b"product\0":
            keep = [(k, v) for k, f, v in child.props
                    if not f and k not in ("name", "AAPL,phandle")]
            return [node("product", [("AAPL,phandle", u32(1))] + keep)]
    raise SystemExit(f"{path}: no /product node")


def build(board, seed=None, product_path=None):
    num = boardmod._number
    memory_base = num(board["memory"]["base"], "memory.base")
    memory_size = num(board["memory"]["size"], "memory.size")
    panic_size = num(board["memory"]["panic_log_size"], "panic_log_size")
    panic_base = memory_base + memory_size - panic_size
    dram_size = memory_size - panic_size

    irq = board["interrupts"]
    gicd_base = num(irq["distributor"]["base"], "gicd.base")
    gicd_size = num(irq["distributor"]["size"], "gicd.size")
    gicc_base = num(irq["cpu_interface"]["base"], "gicc.base")
    gicc_size = num(irq["cpu_interface"]["size"], "gicc.size")
    timebase = num(board["timebase_hz"], "timebase_hz")
    soc_base = num(board["soc_base"], "soc_base")
    vtimer = int(irq["virtual_timer_intid"])

    display = board["display"]
    fb = display["framebuffer"]
    fb_base = num(fb["base"], "fb.base")
    fb_size = num(fb["size"], "fb.size")
    fb_width, fb_height, fb_stride = int(fb["width"]), int(fb["height"]), int(fb["stride"])
    presented = display["presented"]

    ident = board["identity"]
    ecid = num(ident["ecid"], "identity.ecid")
    chip_id = num(ident["chip_id"], "identity.chip_id")
    seed = seed if seed is not None else os.urandom(64)
    if len(seed) != 64:
        raise SystemExit("random seed must be 64 bytes")

    manifest = hashlib.sha384(f"{board['name']} boot manifest".encode()).digest()
    phandle = iter(range(2, 4096))
    ph = lambda: ("AAPL,phandle", u32(next(phandle)))

    chosen = node("chosen", [
        ph(),
        ("dram-base", u64(memory_base)),
        ("dram-size", u64(dram_size)),
        ("random-seed", seed),
        ("debug-enabled", u32(1)),
        ("embedded-panic-log-size", u32(panic_size)),
        ("firmware-version", cstr("beyond2lte-boot")),
        ("system-firmware-version", cstr("beyond2lte-boot")),
        ("boot-manifest-hash", manifest),
        ("crypto-hash-method", cstr("sha2-384")),
        ("display-scale", u32(int(ident["display_scale"]))),
        ("unique-chip-id", struct.pack("<Q", ecid)),
        ("chip-id", u32(chip_id)),
        # A development-fused, undemoted board: mobileactivationd takes the
        # native "Hactivation" path without contacting Apple.
        ("certificate-production-status", u32(0)),
        ("effective-production-status-ap", u32(0)),
        ("certificate-security-mode", u32(1)),
        ("effective-security-mode-sep", u32(1)),
    ], [
        node("memory-map", [ph()]),
        node("asmb", [ph(), ("lp-sip0", u64(0x6F)), ("lp-sip1", u32(1))]),
    ])

    cpus = []
    core = 0
    for cluster in board["cpu_clusters"]:
        aff1 = int(cluster["aff1"])
        for index in range(int(cluster["cores"])):
            mpidr = num(cluster["mpidr"][index], f"{cluster['name']}.mpidr[{index}]")
            cpus.append(node(f"cpu{core}", [
                ph(),
                ("device_type", cstr("cpu")),
                ("compatible", cstr(board["soc"]) + cstr("ARM,v8")),
                ("reg", u32(mpidr)),
                ("cpu-id", u32(core)),
                ("cluster-id", u32(aff1)),
                ("cluster-type", u32(0)),
                ("die-cluster-id", u32(aff1)),
                ("cluster-core-id", u32(index)),
                ("l2-cache-id", u32(core)),
                ("l3-cache-id", u32(0)),
                ("state", cstr("running" if core == 0 else "stopped")),
                ("timebase-frequency", u32(timebase)),
                ("clock-frequency", u32(num(cluster["clock_hz"], "clock_hz"))),
                ("bus-frequency", u32(100000000)),
                ("memory-frequency", u32(2093000000)),
                ("peripheral-frequency", u32(timebase)),
                ("fixed-frequency", u32(timebase)),
            ]))
            core += 1

    cpu_root = node("cpus", [ph(), ("#address-cells", u32(1)), ("#size-cells", u32(0))], cpus)

    gic = node("gic", [
        ph(),
        ("compatible", cstr(irq["controller"])),
        ("interrupt-controller", b""),
        ("virtual-timer-intid", u32(vtimer)),
        ("reg", u64(gicd_base - soc_base, gicd_size,
                    gicc_base - soc_base, gicc_size)),
    ])

    arm_io = node("arm-io", [
        ph(),
        ("device_type", cstr("beyond2lte-io")),
        ("compatible", cstr("beyond2lte-io") + cstr("arm-io")),
        ("#address-cells", u32(2)),
        ("#size-cells", u32(2)),
        # arm-io children are relative to the SoC register block.  The
        # parent address must be nonzero: pe_identify_machine() returns
        # before it reads /cpus/timebase-frequency when it is zero, which
        # leaves gPEClockFrequencyInfo.timebase_frequency_hz at 0 and makes
        # wfe_timeout_configure() compute an invalid EVENTI index.
        ("ranges", u64(0, soc_base, 0x100000000 - soc_base)),
    ], [
        gic,
        node("wdt", [ph(), ("no-pmu", u32(1))]),
        node("disp0", [
            ph(),
            ("device_type", cstr("display-subsystem")),
            ("compatible", cstr("beyond2lte,display")),
            ("canvas-width", u32(int(presented["width"]))),
            ("canvas-height", u32(int(presented["height"]))),
        ]),
    ])

    fbcon = node("sweet-fbcon", [
        ph(),
        ("reg", u64(fb_base, fb_size)),
        ("width", u32(fb_width)),
        ("height", u32(fb_height)),
        ("stride", u32(fb_stride)),
    ])

    defaults = node("defaults", [ph(), ("no-effaceable-storage", u32(1))])
    buttons = node("buttons", [
        ph(),
        ("button-names", cstr("volup") + cstr("voldown") + cstr("hold")),
        ("home-button-type", u32(2)),
        ("opposed-power-vol-buttons", u32(1)),
    ])
    pram = node("pram", [ph(), ("reg", u64(panic_base, panic_size))])

    root_props = [
        ph(),
        ("compatible", cstr(ident["target"]) + cstr(ident["product"]) +
            cstr(board["soc"]) + cstr(board["name"]) + cstr("AppleARM")),
        ("model", cstr(ident["product"])),
        ("target-type", cstr(ident["target"][:3])),
        ("target-sub-type", cstr(ident["target"])),
        ("manufacturer", cstr("Apple Inc.")),
        ("#address-cells", u32(2)),
        ("#size-cells", u32(2)),
    ]
    return node("device-tree", root_props,
                [chosen, defaults, cpu_root, arm_io, fbcon, buttons, pram] +
                _product_node(product_path))


def check(board):
    blob = adt.serialize(build(board, seed=b"\x5a" * 64))
    root, _ = adt.parse(blob)
    children = {}
    for child in root.children:
        name = dict((k, v) for k, f, v in child.props)["name"].rstrip(b"\0").decode()
        children[name] = dict((k, v) for k, f, v in child.props)

    num = boardmod._number
    memory_base = num(board["memory"]["base"], "memory.base")
    memory_size = num(board["memory"]["size"], "memory.size")
    panic_size = num(board["memory"]["panic_log_size"], "panic_log_size")
    irq = board["interrupts"]

    assert dict((k, v) for k, f, v in root.props)["model"] == cstr(board["identity"]["product"])
    assert children["chosen"]["dram-base"] == u64(memory_base)
    assert children["chosen"]["dram-size"] == u64(memory_size - panic_size)
    assert children["chosen"]["unique-chip-id"] == struct.pack(
        "<Q", num(board["identity"]["ecid"], "ecid"))
    cpu_root = next(c for c in root.children
                    if dict((k, v) for k, f, v in c.props)["name"] == b"cpus\0")
    cores = [c for c in cpu_root.children
             if dict((k, v) for k, f, v in c.props)["name"].startswith(b"cpu")]
    assert len(cores) == 8, len(cores)
    expected_mpidrs = [
        num(value, f"{cluster['name']}.mpidr[{index}]")
        for cluster in board["cpu_clusters"]
        for index, value in enumerate(cluster["mpidr"])
    ]
    for cpu, want in zip(cores, expected_mpidrs):
        props = dict((k, v) for k, f, v in cpu.props)
        assert props["reg"] == u32(want), (props["reg"], want)
    arm_io = next(c for c in root.children
                  if dict((k, v) for k, f, v in c.props)["name"] == b"arm-io\0")
    soc_base = num(board["soc_base"], "soc_base")
    assert dict((k, v) for k, f, v in arm_io.props)["ranges"] == u64(
        0, soc_base, 0x100000000 - soc_base)
    gic = dict((k, v) for k, f, v in arm_io.children[0].props)
    assert gic["compatible"] == cstr(irq["controller"])
    gicd_base = num(irq["distributor"]["base"], "gicd")
    gicd_size = num(irq["distributor"]["size"], "gicd")
    gicc_base = num(irq["cpu_interface"]["base"], "gicc")
    gicc_size = num(irq["cpu_interface"]["size"], "gicc")
    assert gic["reg"] == u64(gicd_base - soc_base, gicd_size,
                             gicc_base - soc_base, gicc_size)
    assert gic["virtual-timer-intid"] == u32(int(irq["virtual_timer_intid"]))
    fb = children["sweet-fbcon"]
    fbroot = board["display"]["framebuffer"]
    assert fb["reg"] == u64(num(fbroot["base"], "fb"), num(fbroot["size"], "fb"))
    assert fb["stride"] == u32(int(fbroot["stride"]))
    assert children["pram"]["reg"] == u64(memory_base + memory_size - panic_size, panic_size)

    print(f"ADT contract OK: {len(blob)} bytes, 8 CPUs, "
          f"GICv2 @ {gicd_base:#x}/{gicc_base:#x} (SoC base {soc_base:#x}), "
          f"timer PPI {irq['virtual_timer_intid']}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", nargs="?", help="write the ADT here")
    parser.add_argument("--board", default=boardmod.DEFAULT_PATH)
    parser.add_argument("--product", default=os.environ.get("BEYOND2LTE_D22AP_ADT"),
                        help="DeviceTree.d22ap.adt extracted from the iPhone X IPSW")
    parser.add_argument("--seed", help="64-byte deterministic seed, hex")
    parser.add_argument("--dump", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)

    board = boardmod.load(args.board)
    if args.check:
        check(board)
        return 0
    if not args.output:
        parser.error("an output path is required unless --check is used")
    seed = bytes.fromhex(args.seed) if args.seed else None
    blob = adt.serialize(build(board, seed=seed, product_path=args.product))
    with open(args.output, "wb") as handle:
        handle.write(blob)
    if args.dump:
        adt.dump(adt.parse(blob)[0])
    print(f"{args.output}: {len(blob)} bytes", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
