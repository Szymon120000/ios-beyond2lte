# Host-side checks and artifacts. The kernel build runs in GitHub Actions.
PYTHON ?= python3
CC ?= cc

.PHONY: check board adt payload boot loader

check: board adt payload boot loader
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
	tools/beyond2lte/test_boot_image.sh

loader:
	$(CC) -std=c11 -Wall -Wextra -Werror -Iboot/beyond2lte \
		boot/beyond2lte/loader/test_boot_core.c \
		boot/beyond2lte/loader/b2l_boot_core.c \
		-o /tmp/beyond2lte-loader-core
	/tmp/beyond2lte-loader-core
