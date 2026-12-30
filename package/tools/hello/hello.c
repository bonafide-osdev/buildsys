// SPDX-FileCopyrightText: 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

/* Made by the compiler for BFOS, with nothing in it about BFOS */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

/* These use sh */
static int try_shell(void)
{
	char line[100] = "";
	const int status = system("exit $((6 * 2))");
	FILE *f = popen("echo popen reads | cat", "r");
	if (f == NULL || fgets(line, sizeof(line), f) == NULL || pclose(f) != 0) {
		perror("popen");
		return 1;
	}
	printf("system returned %d, and %s", status >> 8, line);
	return 0;
}

int main(int argc, char **argv)
{
	char directory[200], line[100];
	if (argc == 2 && strcmp(argv[1], "shell") == 0)
		return try_shell();
	printf("Hello from %s, with %d arguments, in %s\n", argv[0], argc - 1, getcwd(directory, sizeof(directory)));
	FILE *f = tmpfile();
	if (f == NULL || fputs("a temporary file\n", f) < 0 || fseek(f, 0, SEEK_SET) != 0 || fgets(line, sizeof(line), f) == NULL) {
		perror("tmpfile");
		return 1;
	}
	fputs(line, stdout);
	fclose(f);
	printf("%.3f %s", 22 / 7.0, time(NULL) > 1767225600 ? "and the time's right\n" : "and the time's WRONG\n");
	return EXIT_SUCCESS;
}
