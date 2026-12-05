/* SPDX-License-Identifier: BSD-2-Clause */
/*
 * Compile-time check of the XNU 8796 boot_args ABI used by the beyond2lte
 * loader. The header's static asserts do the work; this translation unit makes
 * the contract part of the Linux contract job as well as the macOS build.
 */
#include "boot/beyond2lte/boot_args_8796.h"

int
main(void)
{
	return sizeof(struct beyond2lte_boot_args_8796) == 736 ? 0 : 1;
}
