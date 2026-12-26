/* Do readdir, rename and stat work ? (scripts/programs.py looks at what's on the screen) It uses :mem:, and
 * looks at :bfos: */

#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#include "sys/os.h"
#include "auth/auth.h"
#include "vfs/file.h"

static int wrong = 0, tests = 0;

static void check(const char *what, bool ok)
{
	tests++;
	if (!ok) {
		wrong++;
		printf("WRONG: %s (errno %d)\n", what, errno);
	}
}

static bool put(const char *path, const char *text)
{
	FILE *f = fopen(path, "w");
	return f != NULL && fputs(text, f) >= 0 && fclose(f) == 0;
}

static bool has(const char *path, const char *text)
{
	char data[100] = "";
	FILE *f = fopen(path, "r");
	if (f == NULL)
		return false;
	const size_t got = fread(data, 1, sizeof(data) - 1, f);
	fclose(f);
	return got == strlen(text) && strcmp(data, text) == 0;
}

/* How many are in it, and is this one of them ? */
static int count(const char *path, const char *name, int *found)
{
	int total = 0;
	const struct dirent *e;
	DIR *d = opendir(path);
	*found = 0;
	if (d == NULL)
		return -1;
	while ((e = readdir(d)) != NULL) {
		total++;
		*found += strcmp(e->d_name, name) == 0;
	}
	closedir(d);
	return total;
}

static bool fails(int result, int why)
{
	return result == -1 && errno == why;
}

int main(void)
{
	int found;
	struct stat s, other;
	set_description("filetest");
	if (!auth_init_connect())
		return 1;
	vfs_files_for_libc();
	check("mkdir", mkdir("/mem/ft", 0755) == 0 && chdir("/mem/ft") == 0 && mkdir("sub", 0755) == 0);

	/* (more than readdir gets at once) */
	bool ok = true;
	for (int i = 0; i < 50; i++) {
		char name[20];
		snprintf(name, sizeof(name), "sub/file%d", i);
		ok = ok && put(name, name);
	}
	check("many files", ok);
	check("list them", count("sub", "file49", &found) == 50 && found == 1);
	check("no directory", count("none", "", &found) == -1 && errno == ENOENT);
	check("not one", count("sub/file1", "", &found) == -1 && errno == ENOTDIR);
	DIR *d = opendir("sub");
	check("seekdir", d != NULL && readdir(d) != NULL);
	if (d != NULL) {
		char second[256];
		const long place = telldir(d);
		strcpy(second, readdir(d)->d_name);
		seekdir(d, place);
		check("back there", strcmp(second, readdir(d)->d_name) == 0);
		closedir(d);
	}

	check("rename", put("a", "one") && rename("a", "b") == 0 && has("b", "one") && access("a", F_OK) == -1);
	check("over another", put("c", "two") && rename("b", "c") == 0 && has("c", "one") && access("b", F_OK) == -1);
	check("into a directory", rename("c", "sub/c") == 0 && has("sub/c", "one"));
	check("to itself", rename("sub/c", "sub/../sub/c") == 0 && has("sub/c", "one"));
	check("a directory", rename("sub", "moved") == 0 && has("moved/c", "one") && has("moved/file7", "sub/file7"));
	check("into itself", fails(rename("moved", "moved/in"), EINVAL));
	check("over a directory", mkdir("empty", 0755) == 0 && fails(rename("moved", "empty"), EEXIST));
	check("nothing", fails(rename("none", "some"), ENOENT));
	check("to nowhere", fails(rename("moved", "none/moved"), ENOENT));
	check("to another disk", fails(rename("moved/c", "/bfos/c"), EXDEV));
	/* (what this came from is a CD, or a disk that can be written to) */
	if (rename("/bfos/progs/filetest.bin", "/bfos/progs/x") == 0)
		check("on that disk", access("/bfos/progs/filetest.bin", F_OK) == -1
			&& rename("/bfos/progs/x", "/bfos/progs/filetest.bin") == 0);
	else
		check("on a CD", errno == EROFS);

	/* (more than one message has room for) */
	static char many[50001], back[sizeof(many) + 10];
	for (size_t i = 0; i < sizeof(many); i++)
		many[i] = i * 7 + i / 256;
	const int whole = open("whole", O_RDWR | O_CREAT | O_TRUNC, 0644);
	check("write a lot at once", whole >= 0 && write(whole, many, sizeof(many)) == (ssize_t)sizeof(many));
	check("read it at once", lseek(whole, 0, SEEK_SET) == 0 && read(whole, back, sizeof(back)) == (ssize_t)sizeof(many)
		&& memcmp(many, back, sizeof(many)) == 0 && read(whole, back, 5) == 0 && close(whole) == 0 && unlink("whole") == 0);

	/* (there's no such file) */
	char nothing[4];
	const int null = open("/dev/null", O_RDWR | O_CREAT | O_TRUNC, 0644);
	check("/dev/null", null >= 0 && write(null, "any", 3) == 3 && read(null, nothing, 3) == 0 && close(null) == 0
		&& stat("/dev/null", &s) == 0 && S_ISCHR(s.st_mode));

	/* (it's still there for whoever has it open) */
	char left[10] = "";
	const int fd = open("gone", O_RDWR | O_CREAT | O_TRUNC, 0644);
	check("delete an open one", fd >= 0 && write(fd, "still", 5) == 5 && unlink("gone") == 0 && access("gone", F_OK) == -1);
	check("make it again", put("gone", "new") && lseek(fd, 0, SEEK_SET) == 0 && read(fd, left, 9) == 5 && strcmp(left, "still") == 0);
	check("close it", close(fd) == 0 && has("gone", "new") && unlink("gone") == 0 && count(".", "gone", &found) == 2 && found == 0);
	FILE *moving = fopen("a", "w+");
	check("rename an open one", moving != NULL && rename("a", "b") == 0 && fputs("one", moving) >= 0 && fclose(moving) == 0
		&& has("b", "one") && unlink("b") == 0);

	check("shorter", put("a", "123456789") && truncate("a", 4) == 0 && has("a", "1234"));
	const int longer = open("a", O_RDWR);
	check("longer", longer >= 0 && ftruncate(longer, 30000) == 0 && lseek(longer, 0, SEEK_END) == 30000 && ftruncate(longer, 12000) == 0
		&& lseek(longer, 0, SEEK_END) == 12000 && close(longer) == 0);
	check("empty", truncate("a", 0) == 0 && has("a", "") && unlink("a") == 0 && fails(truncate("a", 0), ENOENT));

	const time_t now = time(NULL);
	check("stat", stat("moved/c", &s) == 0 && S_ISREG(s.st_mode) && s.st_size == 3);
	check("its time", s.st_mtime >= now - 60 && s.st_mtime <= now + 1);
	check("the same one", stat("/mem/ft/./moved/c", &other) == 0 && other.st_ino == s.st_ino);
	check("another one", stat("moved/file1", &other) == 0 && other.st_ino != s.st_ino);
	/* (this CD was made between 2026 and now) */
	check("the time that this was made", stat("/bfos/progs/filetest.bin", &s) == 0 && s.st_mtime > 1767225600 && s.st_mtime <= now + 24 * 60 * 60);

	ok = unlink("moved/c") == 0 && rmdir("empty") == 0;
	for (int i = 0; i < 50; i++) {
		char name[20];
		snprintf(name, sizeof(name), "moved/file%d", i);
		ok = ok && unlink(name) == 0;
	}
	check("tidy up", ok && rmdir("moved") == 0 && chdir("/") == 0 && rmdir("/mem/ft") == 0);
	printf("%d things tried, %d wrong\n", tests, wrong);
	printf("filetest: %s\n", wrong ? "some are WRONG" : "all right");
	return wrong;
}
