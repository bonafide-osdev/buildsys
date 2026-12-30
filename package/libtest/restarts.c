// SPDX-FileCopyrightText: 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

/* Restart a driver again and again, while something else uses it: restarts NAME TIMES MILLISECONDS
 * [PROGRAM ARGUMENTS]. That's how long to wait before each. If it has a program, that's run at the same time, and it's
 * wrong if that ends before all of them */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <pthread.h>

#include "sys/os.h"
#include "auth/auth.h"
#include "devmgr/devmgr.h"
#include "loader/start.h"
#include "vfs/file.h"

/* Wait until it's running, and has a device. Returns how many times it has been restarted (-1: it isn't there) */
static int wait_for(const char *name)
{
	devmgr_driver_about about = { .id = 1 };
	const size_t length = strlen(name);
	while (devmgr_ask_driver(&about)) {
		if (strncmp(about.file, name, length) != 0 || about.file[length] != '.') {
			about.id++;
		} else if (about.state == devmgr_driver_running && about.devices > 0) {
			return about.restarts;
		} else if (about.state == devmgr_driver_failed) {
			break;
		} else {
			thread_sleep(10);
		}
	}
	return -1;
}

static struct {
	const char *name;
	int times, wait;
	volatile int done; /* (-1: it didn't work) */
} job;

static void *restart(void *unused)
{
	(void)unused;
	const int before = wait_for(job.name);
	int now = before;
	for (int i = 1; i <= job.times && now >= 0; i++) {
		thread_sleep(job.wait);
		if (devmgr_restart(job.name) != devmgr_restart_ok) {
			now = -1;
			break;
		}
		/* (it takes a moment to end) */
		do {
			now = wait_for(job.name);
		} while (now >= 0 && now < before + i);
		job.done = (now < 0) ? -1 : now - before;
	}
	if (now < 0)
		job.done = -1;
	return NULL;
}

int main(int argc, char *argv[])
{
	set_description("restarts");
	if (argc < 4 || !auth_init_connect() || !devmgr_init(auth_get_service("devmgr")))
		return 1;
	vfs_files_for_libc();
	job.name = argv[1];
	job.times = atoi(argv[2]);
	job.wait = atoi(argv[3]);
	int during = job.times;
	if (argc == 4) {
		restart(NULL);
	} else {
		pthread_t thread;
		program p;
		if (!program_run(argv[4], argc - 4, &argv[4], 0, &p) || pthread_create(&thread, NULL, restart, NULL) != 0)
			return 1;
		if (program_wait(&p) != 0)
			during = -1;
		else
			during = job.done;
		pthread_join(thread, NULL);
	}
	if (job.done != job.times || during != job.times)
		printf("restarts: %s is WRONG: %d of %d, and %d before the program ended\n", job.name, job.done, job.times, during);
	else
		printf("restarts: %s was restarted %d times\n", job.name, job.done);
	return 0;
}
