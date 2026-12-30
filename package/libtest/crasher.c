// SPDX-FileCopyrightText: 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

/* A driver that always crashes, soon after it has said that it has a device: devmgr has to give up on it. (Only the
 * drivers set of programs has it: see helpers/programs.lua) */

#include <stdio.h>

#include "sys/os.h"
#include "devmgr/devmgr.h"

int main(void)
{
	if (!devmgr_driv_init("Crasher", NULL, "TEST") || devmgr_dev_add_nonPnP(1) == 0)
		return 1;
	thread_sleep(300);
	printf("Crasher: crashing\n");
	*(volatile int *)0 = 1;
	return 0;
}
