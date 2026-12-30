// SPDX-FileCopyrightText: 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

/* Do readdir, rename and stat work ? (scripts/programs.py looks at what's on the screen) It uses :mem:, and
 * looks at :bfos:. With a directory, it only tries links there: filetest /disk */

#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/time.h>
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

static bool goes_to(const char *link, const char *to)
{
	char text[256];
	const ssize_t got = readlink(link, text, sizeof(text));
	return got == (ssize_t)strlen(to) && memcmp(text, to, got) == 0;
}

static bool really(const char *name, const char *path)
{
	char real[PATH_MAX];
	return realpath(name, real) != NULL && strcmp(real, path) == 0;
}

/* What sort does readdir say that it is ? */
static int type_of(const char *path, const char *name)
{
	int type = -1;
	const struct dirent *e;
	DIR *d = opendir(path);
	while (d != NULL && (e = readdir(d)) != NULL)
		if (strcmp(e->d_name, name) == 0)
			type = e->d_type;
	if (d != NULL)
		closedir(d);
	return type;
}

/* When something was changed can be set. (On FAT it's only every other second) */
static void times(const char *base)
{
	char top[64];
	struct stat s;
	const struct timeval then[2] = { { 0, 0 }, { 1000000000, 0 } };
	const struct timespec now[2] = { { 0, UTIME_OMIT }, { 0, UTIME_NOW } };
	snprintf(top, sizeof(top), "%s/times", base);
	check("a directory for times", mkdir(top, 0755) == 0 && chdir(top) == 0 && put("file", "one"));
	check("an old file", utimes("file", then) == 0 && stat("file", &s) == 0 && s.st_mtime == 1000000000 && s.st_size == 3);
	check("it's new if it's written to", put("file", "two") && stat("file", &s) == 0 && s.st_mtime > 1767225600);
	check("or if it's set to now", utimes("file", then) == 0 && utimensat(AT_FDCWD, "file", now, 0) == 0 && stat("file", &s) == 0
		&& s.st_mtime > 1767225600);
	check("an old directory", utimes(top, then) == 0 && utimes(base, then) == 0); /* (stat doesn't say when they are) */
	check("one that isn't there", fails(utimes("none", then), ENOENT));
	if (symlink("file", "l") == 0) {
		const struct timespec old[2] = { { 0, 0 }, { 1000000000, 0 } };
		check("an old link", utimensat(AT_FDCWD, "l", old, AT_SYMLINK_NOFOLLOW) == 0 && lstat("l", &s) == 0
			&& s.st_mtime == 1000000000 && stat("l", &s) == 0 && s.st_mtime > 1767225600);
		check("through a link", utimes("l", then) == 0 && stat("file", &s) == 0 && s.st_mtime == 1000000000 && unlink("l") == 0);
	}
	check("tidy up times", unlink("file") == 0 && chdir("/") == 0 && rmdir(top) == 0);
}

/* Symbolic links, in a directory of this file system */
static void links(const char *base)
{
	char top[64], path[200], text[256], cwd[256], colons[80];
	struct stat s, other;
	int found;
	snprintf(top, sizeof(top), "%s/links", base);
	check("make a directory", mkdir(top, 0755) == 0 && chdir(top) == 0);
	if (symlink("a", "test") != 0 && errno == EPERM) {
		printf("It can't have links\n");
		check("tidy up", access("test", F_OK) == -1 && chdir("/") == 0 && rmdir(top) == 0);
		return;
	}
	check("remove the first", unlink("test") == 0 && fails(readlink("test", text, sizeof(text)), ENOENT));

	check("a link", mkdir("dir", 0755) == 0 && mkdir("dir/in", 0755) == 0 && put("dir/file", "one") && symlink("dir/file", "l") == 0
		&& goes_to("l", "dir/file") && has("l", "one"));
	check("some of it", readlink("l", text, 3) == 3 && memcmp(text, "dir", 3) == 0);
	check("not a link", fails(readlink("dir/file", text, sizeof(text)), EINVAL) && fails(readlink("dir", text, sizeof(text)), EINVAL));
	check("lstat", lstat("l", &s) == 0 && S_ISLNK(s.st_mode) && s.st_size == 8 && s.st_mtime > 1767225600);
	check("stat", stat("l", &s) == 0 && S_ISREG(s.st_mode) && s.st_size == 3 && stat("dir/file", &other) == 0 && s.st_ino == other.st_ino);
	check("readdir", type_of(".", "l") == DT_LNK && type_of(".", "dir") == DT_DIR && type_of("dir", "file") == DT_REG);
	check("already there", fails(symlink("x", "l"), EEXIST) && fails(symlink("x", "dir"), EEXIST) && fails(mkdir("l", 0755), EEXIST)
		&& fails(symlink("x", "none/l"), ENOENT) && fails(symlink("", "e"), ENOENT));
	check("write through it", put("l", "two") && has("dir/file", "two") && truncate("l", 1) == 0 && has("dir/file", "t")
		&& lstat("l", &s) == 0 && S_ISLNK(s.st_mode));

	check("to a directory", symlink("dir", "d") == 0 && has("d/file", "t") && put("d/new", "new") && has("dir/new", "new")
		&& count("d", "new", &found) == 3 && found == 1);
	check("link/", lstat("d/", &s) == 0 && S_ISDIR(s.st_mode) && lstat("d", &s) == 0 && S_ISLNK(s.st_mode));
	check("a file/", fails(stat("l/", &s), ENOTDIR));
	snprintf(path, sizeof(path), "%s/dir", top);
	check("cd", chdir("d") == 0 && getcwd(cwd, sizeof(cwd)) != NULL && strcmp(cwd, path) == 0 && chdir("..") == 0);
	snprintf(path, sizeof(path), "%s/dir/file", top);
	check("realpath", really("d/../l", path) && really("d/./in/../file", path));

	/* (.. is what's above where the link goes, and not what's above the link) */
	check("..", symlink("dir/in", "deep") == 0 && has("deep/../file", "t") && fails(access("deep/../l", F_OK), ENOENT)
		&& has("deep/../../l", "t") && symlink("../file", "dir/in/up") == 0 && has("deep/up", "t"));
	check(".. from nowhere", fails(access("none/../l", F_OK), ENOENT) && fails(access("dir/file/../file", F_OK), ENOTDIR));
	snprintf(path, sizeof(path), "%s/../../../..%s/l", top, top);
	check("above everything", has(path, "t"));

	snprintf(path, sizeof(path), "%s/l", top);
	check("a whole path", symlink(path, "whole") == 0 && has("whole", "t"));
	const char *rest = strchr(top + 1, '/');
	snprintf(colons, sizeof(colons), ":%.*s:%s/dir", (int)(rest - top - 1), top + 1, rest);
	check(":mount:/", symlink(colons, "colons") == 0 && goes_to("colons", colons) && has("colons/file", "t"));
	check(":bfos:/", symlink(":bfos:/", "bfos") == 0 && access("bfos/progs/filetest.bin", F_OK) == 0
		&& really("bfos/progs/..", "/bfos") && really("bfos/..", "/"));
	check("a missing mount", symlink(":nosuch:/x", "gone") == 0 && fails(access("gone", F_OK), ENOENT) && goes_to("gone", ":nosuch:/x")
		&& lstat("gone", &s) == 0);

	check("its owner", lchown("gone", getuid(), getgid()) == 0 && fails(chown("gone", getuid(), getgid()), ENOENT)
		&& lstat("gone", &s) == 0 && s.st_uid == getuid() && stat("l", &s) == 0 && s.st_uid == getuid());

	check("to nothing", symlink("later", "broken") == 0 && fails(open("broken", O_RDONLY), ENOENT) && put("broken", "made") && has("later", "made"));
	const int excl = open("broken", O_WRONLY | O_CREAT | O_EXCL, 0644);
	check("O_EXCL", fails(excl, EEXIST));
	check("round and round", symlink("b1", "b2") == 0 && symlink("b2", "b1") == 0 && fails(open("b1", O_RDONLY), ELOOP)
		&& fails(stat("b1", &s), ELOOP) && lstat("b1", &s) == 0 && symlink("self/x", "self") == 0 && fails(chdir("self"), ELOOP));
	bool ok = symlink("l", "n1") == 0;
	for (int i = 2; i <= 8; i++) {
		char from[8], to[8];
		snprintf(from, sizeof(from), "n%d", i);
		snprintf(to, sizeof(to), "n%d", i - 1);
		ok = ok && symlink(to, from) == 0;
	}
	check("many", ok && has("n7", "t") && fails(access("n8", F_OK), ELOOP)); /* (l is one too) */

	/* (short ones are kept in another place than long ones, on some disks) */
	for (int length = 58; length <= 62; length++) {
		memset(text, '/', length);
		memcpy(text, "dir", 3);
		memcpy(text + length - 4, "file", 5);
		check("how long it is", symlink(text, "long") == 0 && goes_to("long", text) && has("long", "t") && lstat("long", &s) == 0
			&& s.st_size == length && unlink("long") == 0);
	}
	memset(text, 'x', 255);
	text[255] = '\0';
	check("a long one", symlink(text, "long") == 0 && goes_to("long", text) && fails(access("long", F_OK), ENAMETOOLONG)
		&& unlink("long") == 0);

	check("rename a link", rename("l", "l2") == 0 && goes_to("l2", "dir/file") && has("l2", "t") && fails(lstat("l", &s), ENOENT)
		&& type_of(".", "l2") == DT_LNK && has("dir/file", "t"));
	check("over a link", put("plain", "plain") && rename("plain", "l2") == 0 && has("l2", "plain") && has("dir/file", "t")
		&& lstat("l2", &s) == 0 && S_ISREG(s.st_mode));
	check("through links", rename("d/new", "deep/new") == 0 && has("dir/in/new", "new") && fails(access("dir/new", F_OK), ENOENT));
	check("a link to a directory", rename("d", "d2") == 0 && has("d2/file", "t") && fails(rmdir("d2"), ENOTDIR));
	const int fd = open("deep/new", O_RDONLY);
	char left[10] = "";
	check("delete an open one", fd >= 0 && unlink("dir/in/new") == 0 && read(fd, left, 9) == 3 && strcmp(left, "new") == 0 && close(fd) == 0
		&& count("deep", "new", &found) == 1 && found == 0);
	check("delete a link", unlink("d2") == 0 && has("dir/file", "t"));

	static const char *const all[] = { "deep", "whole", "colons", "bfos", "gone", "broken", "later", "b1", "b2", "self", "l2", "n1", "n2", "n3",
		"n4", "n5", "n6", "n7", "n8", "dir/file", "dir/in/up" };
	ok = true;
	for (size_t i = 0; i < sizeof(all) / sizeof(all[0]); i++)
		ok = ok && unlink(all[i]) == 0;
	check("tidy up", ok && rmdir("dir/in") == 0 && rmdir("dir") == 0 && count(".", "", &found) == 0 && chdir("/") == 0 && rmdir(top) == 0);
}

static int result(void)
{
	printf("%d things tried, %d wrong\n", tests, wrong);
	printf("filetest: %s\n", wrong ? "some are WRONG" : "all right");
	return wrong;
}

int main(int argc, char **argv)
{
	int found;
	struct stat s, other;
	set_description("filetest");
	if (!auth_init_connect())
		return 1;
	vfs_files_for_libc();
	if (argc > 1) {
		links(argv[1]);
		times(argv[1]);
		return result();
	}
	links("/mem");
	times("/mem");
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
	return result();
}
