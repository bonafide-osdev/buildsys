/* Made by the compiler for BFOS, with nothing in it about BFOS */
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

int main(int argc, char **argv)
{
	char directory[200], line[100];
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
