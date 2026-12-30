//              ---- usesgone.c ----
// this source code (making up part of the shared library test)
// is copyright 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

#include "stdio.h"

int gone(void);

int main(void){
	printf("LIBTEST: WRONG: it started without a library\n");
	return gone();
}
