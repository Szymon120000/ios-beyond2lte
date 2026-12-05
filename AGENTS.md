# Working on ios-beyond2lte

- Read `NOTES.md` first. It holds the current milestone, the last green CI
  result, the next concrete action and the open hardware questions.
- This tree is seeded from `dipa-studio/ios-sweet`. Keep upstream patches in
  `xnu/patches/` untouched; every board change goes into
  `board/beyond2lte/patches/` and is selected with `BEYOND2LTE_BOARD=1`.
- Keep the port on iOS 16.7.16 / XNU 8796. `board.json` and
  `tools/beyond2lte/board.py` reject a different iOS generation; do not pull
  in iOS 26 / newer-Darwin work.
- `board/beyond2lte/board.json` is the only place device addresses live. If a
  script needs a new address, add it there and validate it in
  `tools/beyond2lte/board.py`.
- Run the host contract before every commit:

  ```sh
  python3 tools/beyond2lte/board.py --check
  python3 tools/beyond2lte/mkadt.py --check
  python3 tools/beyond2lte/mkpayload.py --self-test
  python3 tools/beyond2lte/package_boot.py --self-test
  cc -std=c11 -Wall -Wextra -Werror -I. boot/beyond2lte/test_boot_args.c \
      -o /tmp/b2l-abi && /tmp/b2l-abi
  ```

- Do not claim a device boot, working touch, display or storage without a
  recovered log or photograph from this exact tree. Distinguish observations
  from guesses in `NOTES.md`.
- Never commit device dumps, serial numbers, IMEI/calibration data, Apple
  IPSW contents, `research/`, `out/` or generated boot images.
- The old `beyond2lte-ios` and `ios-on-beyond2lte` repositories are hardware
  references only. Port a fact deliberately and cite where it came from; do
  not merge their trees wholesale.
- Commit completed, self-contained changes. Before stopping, update the
  handoff in `NOTES.md` and push the branch.
