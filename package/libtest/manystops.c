// SPDX-FileCopyrightText: 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

/* Start showargs a lot of times, and stop it at any moment */

#include <stdio.h>
#include <stdlib.h>

#include "sys/os.h"
#include "auth/auth.h"
#include "loader/start.h"

#define TIMES 200

int main(void)
{
	static char name[] = "showargs", what[] = "busy";
	char *arguments[] = { name, what };
	int stopped = 0;
	if (!auth_init_connect())
		return 1;
	for (int i = 0; i < TIMES; i++) {
		program p;
		if (!program_run("/bfos/progs/showargs.bin", 2, arguments, 0, &p)) {
			printf("Couldn't start number %d\n", i);
			break;
		}
		thread_sleep(rand() % 4 * 10);
		if (process_destroy(p.process) && process_destroy(p.process)) /* (again does nothing) */
			stopped++;
		cap_destroy(p.connection);
		cap_destroy(p.signals);
		cap_destroy(p.process);
	}
	printf("%d were stopped\n", stopped);
	return stopped != TIMES;
}
