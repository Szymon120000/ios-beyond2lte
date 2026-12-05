#!/usr/bin/env python3
"""Check that board patches apply after the whole ios-sweet series.

The macOS build copies both directories into one patch folder, and the build
script applies them in lexical order. A board patch named 0001 would run
before the ios-sweet provider patches it depends on.
"""
from __future__ import annotations

import glob
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))


def names(pattern):
    return sorted(os.path.basename(path) for path in glob.glob(pattern))


def main() -> int:
    upstream = names(os.path.join(ROOT, "xnu", "patches", "*.patch"))
    board = names(os.path.join(ROOT, "board", "beyond2lte", "patches", "*.patch"))
    if not upstream:
        print("no upstream patches found", file=sys.stderr)
        return 1
    if not board:
        print("no board patches found", file=sys.stderr)
        return 1
    if board[0] <= upstream[-1]:
        print(f"board patch {board[0]} sorts before upstream {upstream[-1]}",
              file=sys.stderr)
        return 1
    if len(set(upstream) & set(board)):
        print("board and upstream patch names collide", file=sys.stderr)
        return 1
    print(f"patch order OK: {len(upstream)} upstream, {len(board)} board "
          f"({upstream[-1]} < {board[0]})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
