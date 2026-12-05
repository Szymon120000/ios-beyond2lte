# Upstream relationship

## Version pin

This port is pinned to **iOS 16.7.16 (20H392)** / XNU 8796. It is not an
iOS 26 or newer-Darwin port. `board/beyond2lte/board.json` records the pin and
`tools/beyond2lte/board.py --check` refuses a different iOS generation.

## Base

| Item | Value |
| --- | --- |
| Repository | https://github.com/dipa-studio/ios-sweet |
| Commit | `45263be` (`update website`) |
| Kernel | xnu-8796 (macOS 13.5 / iOS 16 generation) |
| Userspace | iPhone X `iPhone10,3` / `D22AP`, iOS 16.7.16 |

The full ios-sweet history is preserved. `origin` is this repository;
`upstream` is ios-sweet.

```sh
git remote -v
# origin    https://github.com/Szymon120000/ios-beyond2lte.git
# upstream  https://github.com/dipa-studio/ios-sweet.git
```

## Patch order

The CI build copies patches in this order into blacktop/darwin-xnu-build:

1. `xnu/patches/*.patch` — ios-sweet providers. **Never edit these here.**
2. `board/beyond2lte/patches/*.patch` — the Exynos board layer.

The board layer assumes the upstream series has already applied. If an
upstream patch changes the context, rebase the board patch instead of editing
the upstream one. A patch that no longer applies is a CI failure, not a reason
to fork the provider code into this repository.

## Pulling a new upstream

```sh
git fetch upstream
git log --oneline HEAD..upstream/main
git merge upstream/main        # or rebase the board commits
```

Then run the host contract and let CI rebuild. If `xnu/patches/` grew a new
machine-config or IRQ change, re-check `board/beyond2lte/patches/` against it
before pushing.

## Differences from ios-sweet

- Exynos 9820 GICv2 and timer PPI 27 instead of GICv3/PPI 19.
- Three CPU clusters instead of one.
- Samsung S-Boot/UEFI boot chain instead of `fastboot boot` + shim.
- Exynos UFS, sec_ts and MAX77705 instead of Qualcomm UFS/Goodix/PM6150.
- A data-driven board contract and its generators.
- The iOS userland is still the iPhone X image; the device-tree identity is
  unchanged.
