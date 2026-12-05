# Host-side checks and artifacts. The kernel build runs in GitHub Actions.
PYTHON ?= python3
CC ?= cc

.PHONY: check board adt payload boot

check: board adt payload boot
	$(PYTHON) tools/beyond2lte/check_patch_order.py
	$(CC) -std=c11 -Wall -Wextra -Werror -I. \
		boot/beyond2lte/test_boot_args.c -o /tmp/beyond2lte-boot-args

board:
	$(PYTHON) tools/beyond2lte/board.py --check

adt:
	$(PYTHON) tools/beyond2lte/mkadt.py --check

payload:
	$(PYTHON) tools/beyond2lte/mkpayload.py --self-test

boot:
	$(PYTHON) tools/beyond2lte/package_boot.py --self-test
