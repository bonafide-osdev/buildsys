// SPDX-FileCopyrightText: 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

/* Does a process's cap say when it ends ? It starts showargs in a few ways, and waits for each.
 * (Run on another machine, those are still on the first one) */

#include <stdio.h>
#include <string.h>

#include "sys/os.h"
#include "auth/auth.h"
#include "extra/program_io.h"
#include "loader/start.h"

static int wrong = 0;

static void check(const char *what, bool ok)
{
	printf("%s: %s\n", what, ok ? "yes" : "NO");
	if (!ok) wrong++;
}

static bool run(const char *what, const char *more, program *p)
{
	char name[] = "showargs", first[20], second[20];
	char *arguments[] = { name, first, second };
	strcpy(first, what);
	strcpy(second, more);
	const bool ok = program_run("/bfos/progs/showargs.bin", 3, arguments, 0, p);
	if (!ok) check(what, false);
	return ok;
}

/* Receive from anything until its process ends. Returns what it said its status was */
static int listen(program *p, int *told)
{
	union {
		program_io io;
		char space[sizeof(program_io) + PROGRAM_IO_MAX];
	} m;
	int status = PROGRAM_CRASHED;
	*told = 0;
	/* (once it's ended, there's nothing to wait for) */
	for (int after = 0; after < 5; after += *told > 0) {
		cap_id from = { CAP_ALL };
		const size_t size = ipc_recv(&from, &m, sizeof(m), NULL, 0, *told == 0);
		if (from.id == p->process.id && size == 0) {
			(*told)++;
		} else if (from.id == p->connection.id && size >= sizeof(m.io)) {
			if (m.io.type == PROGRAM_ENDED) {
				status = m.io.status;
			} else {
				m.io.length = 0;
				m.io.data_length = sizeof(m.io) - sizeof(auth_packet);
				ipc_reply(from, &m, sizeof(m.io), NULL, 0);
			}
		}
	}
	return status;
}

static void finish(program *p)
{
	cap_destroy(p->connection);
	cap_destroy(p->signals);
	cap_destroy(p->process);
}

int main(void)
{
	program p;
	char c;
	int told;
	set_description("endings");
	if (!auth_init_connect())
		return 1;
	if (run("return", "7", &p)) {
		const int status = listen(&p, &told);
		check("one that returns", told == 1 && status == 7);
		/* (it doesn't wait, as it's ended already) */
		check("asked again", ipc_recv(&p.process, &c, 1, NULL, 0, true) == 0);
		finish(&p);
	}
	if (run("fault", "", &p)) {
		check("one that crashes", listen(&p, &told) == PROGRAM_CRASHED && told == 1);
		finish(&p);
	}
	if (run("busy", "", &p)) {
		process_destroy(p.process);
		check("one that's stopped", ipc_recv(&p.process, &c, 1, NULL, 0, true) == 0);
		finish(&p);
	}
	printf("endings: %s\n", wrong ? "some are WRONG" : "all right");
	return wrong;
}
