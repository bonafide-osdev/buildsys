// SPDX-FileCopyrightText: 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

/* Say what our arguments are, and then do what the first one says:
 *   read       print the lines that are typed, until there aren't any more
 *   return N   return N from main
 *   exit N     give exit N, from a thread that isn't main's
 *   fault      write to where there's nothing
 *   change     write to its own code
 *   run        run some code that's in its data
 *   lots       print more than one message can have in it
 *   busy       never end: one thread's busy, one's asleep, one's waiting for a message, and one for
 *              another thread
 *   nap        end after 3 seconds
 *   catch      say so when it gets SIGINT, and never end
 *   file NAME  print what's in a file
 *   use N      use N pages of memory until a line is typed
 * (scripts/programs.py looks at what's on the screen) */

#include <pthread.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "auth/auth.h"
#include "sys/os.h"
#include "vfs/file.h"

static void *leave(void *status)
{
	exit(atoi(status));
	return NULL;
}

static void *work(void *unused)
{
	(void)unused;
	while (1) ;
	return NULL;
}

static void *doze(void *unused)
{
	(void)unused;
	while (1) thread_sleep(1000000);
	return NULL;
}

static void *hear(void *unused)
{
	(void)unused;
	cap_id caps[2];
	char c;
	if (create_cap((cap_id){ 0 }, caps)) {
		while (1) ipc_recv(&caps[0], &c, 1, NULL, 0, true);
	}
	return NULL;
}

static void caught(int sig)
{
	printf("It got signal %d\n", sig);
}

static pthread_t threads[3];

static void busy(void)
{
	pthread_create(&threads[0], NULL, work, NULL);
	pthread_create(&threads[1], NULL, doze, NULL);
	pthread_create(&threads[2], NULL, hear, NULL);
}

int main(int argc, char **argv)
{
	set_description("showargs");
	if (argc > 1 && strcmp(argv[1], "busy") == 0)
		busy(); /* (before it prints, as manystops never lets that finish) */
	printf("It has %d:", argc);
	for (int i = 0; i < argc; i++)
		printf(" [%s]", argv[i]);
	printf("%s\n", (argv[argc] == NULL) ? "" : " and no NULL");
	const char *what = (argc > 1) ? argv[1] : "";
	if (strcmp(what, "read") == 0) {
		char line[100];
		int lines = 0;
		while (fgets(line, sizeof(line), stdin) != NULL) {
			line[strcspn(line, "\n")] = '\0';
			printf("Line %d is <%s>\n", ++lines, line);
		}
		printf("There were %d lines\n", lines);
	} else if (strcmp(what, "return") == 0 && argc > 2) {
		return atoi(argv[2]);
	} else if (strcmp(what, "exit") == 0 && argc > 2) {
		pthread_t thread;
		if (pthread_create(&thread, NULL, leave, argv[2]) == 0)
			pthread_join(thread, NULL);
		printf("It's still here\n");
	} else if (strcmp(what, "fault") == 0) {
		fflush(stdout);
		int *volatile nowhere = NULL; /* (gcc can't see that it's always NULL) */
		*nowhere = 1;
	} else if (strcmp(what, "change") == 0) {
		fflush(stdout);
		*(volatile char *)(uintptr_t)main = 0;
		printf("It changed its code\n");
	} else if (strcmp(what, "run") == 0) {
		static char code[] = { (char)0xc3 }; /* (ret) */
		fflush(stdout);
		((void (*)(void))(uintptr_t)code)();
		printf("It ran its data\n");
	} else if (strcmp(what, "busy") == 0) {
		printf("It's busy\n");
		pthread_join(threads[0], NULL);
	} else if (strcmp(what, "nap") == 0) {
		thread_sleep(3000);
		printf("It has slept\n");
	} else if (strcmp(what, "catch") == 0) {
		signal(SIGINT, caught);
		printf("It's ready\n");
		while (1) pause();
	} else if (strcmp(what, "lots") == 0) {
		static char text[10001];
		memset(text, '.', sizeof(text) - 1);
		printf("%s\nThat was %u\n", text, (unsigned)strlen(text));
	} else if (strcmp(what, "file") == 0 && argc > 2) {
		auth_init_connect();
		vfs_files_for_libc();
		FILE *file = fopen(argv[2], "r");
		int c;
		while (file != NULL && (c = getc(file)) != EOF)
			putchar(c);
		return file == NULL;
	} else if (strcmp(what, "use") == 0 && argc > 2) {
		const size_t size = (size_t)atoi(argv[2]) * 4096;
		char *memory = balloc(size);
		if (memory != NULL)
			memset(memory, 1, size);
		printf("It %s %s pages\n", (memory != NULL) ? "uses" : "can't use", argv[2]);
		getchar();
	}
	return 0;
}
