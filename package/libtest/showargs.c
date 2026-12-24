/* Say what our arguments are, and then do what the first one says:
 *   read       print the lines that are typed, until there aren't any more
 *   return N   return N from main
 *   exit N     give exit N, from a thread that isn't main's
 *   fault      write to where there's nothing
 *   lots       print more than one message can have in it
 * (scripts/programs.py looks at what's on the screen) */

#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static void *leave(void *status)
{
	exit(atoi(status));
	return NULL;
}

int main(int argc, char **argv)
{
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
	} else if (strcmp(what, "lots") == 0) {
		static char text[10001];
		memset(text, '.', sizeof(text) - 1);
		printf("%s\nThat was %u\n", text, (unsigned)strlen(text));
	}
	return 0;
}
