// SPDX-FileCopyrightText: 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

/* Do files keep to who can use them ? (scripts/owners.py runs this, and then looks at the disk)
 *
 *  owntest make DIRECTORY     make some, which are ours
 *  owntest other DIRECTORY    be someone else, and try to use them */

#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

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

/* It has to fail, and for this reason */
static void refused(const char *what, int got, int why)
{
	check(what, got < 0 && errno == why);
	if (got > 2)
		close(got);
}

static bool put(const char *path, const char *text, mode_t mode)
{
	const int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC, mode);
	if (fd < 0)
		return false;
	const bool ok = write(fd, text, strlen(text)) == (ssize_t)strlen(text);
	return close(fd) == 0 && ok;
}

static bool has(const char *path, const char *text)
{
	char data[100] = "";
	const int fd = open(path, O_RDONLY);
	if (fd < 0)
		return false;
	const ssize_t got = read(fd, data, sizeof(data) - 1);
	close(fd);
	return got == (ssize_t)strlen(text) && strcmp(data, text) == 0;
}

static bool is(const char *path, uid_t user, mode_t mode)
{
	struct stat s;
	if (stat(path, &s) < 0)
		return false;
	if (s.st_uid != user || (s.st_mode & 07777) != mode)
		printf("%s is %u's, and %o\n", path, (unsigned)s.st_uid, (unsigned)s.st_mode);
	return s.st_uid == user && (s.st_mode & 07777) == mode;
}

/* Share a file with one other user, and see that it says so */
static bool share(const char *path, u32 user, u32 may)
{
	const vfs_share one = { .user = user, .may = may };
	vfs_share got[2];
	return vfs_set_shares(path, &one, 1) && vfs_get_shares(path, got, 2) == 1 && got[0].user == user && got[0].may == may;
}

static void make_shares(void)
{
	const uid_t me = getuid();
	const u32 scott = auth_find_user("scott");
	char name[32];
	vfs_share many[VFS_SHARES_MAX], got[VFS_SHARES_MAX];
	check("names", scott != 0 && scott != me && auth_get_user_name(scott, name) && strcmp(name, "scott") == 0
		&& auth_find_user("nobody") == 0 && !auth_get_user_name(12345, name));
	check("share given", put("given", "for scott", 0600) && share("given", scott, VFS_SHARE_READ) && is("given", me, 0640));
	check("share edited", put("edited", "", 0600) && share("edited", scott, VFS_SHARE_READ | VFS_SHARE_WRITE) && is("edited", me, 0660));
	check("take back", put("taken", "x", 0600) && share("taken", scott, VFS_SHARE_READ) && vfs_set_shares("taken", NULL, 0)
		&& vfs_get_shares("taken", got, 1) == 0 && is("taken", me, 0600));
	check("chmod takes back", put("limited", "x", 0600) && share("limited", scott, VFS_SHARE_READ) && chmod("limited", 0600) == 0
		&& vfs_get_shares("limited", got, 1) == 1 && got[0].may == 0);
	check("less than everyone", put("notscott", "x", 0644) && share("notscott", scott, 0));
	check("share team", mkdir("team", 0700) == 0 && put("team/before", "x", 0600)
		&& share("team", scott, VFS_SHARE_READ | VFS_SHARE_WRITE | VFS_SHARE_USE | VFS_SHARE_NEW));
	check("make in team", put("team/after", "x", 0666) && is("team/after", me, 0660) && mkdir("team/more", 0777) == 0
		&& put("team/more/file", "x", 0666) && put("team/secret", "x", 0600));
	for (u32 i = 0; i < VFS_SHARES_MAX; i++)
		many[i] = (vfs_share){ .user = 1000 - i, .may = 1 + i % 7 };
	check("many", put("many", "x", 0600) && vfs_set_shares("many", many, VFS_SHARES_MAX)
		&& vfs_get_shares("many", got, VFS_SHARES_MAX) == VFS_SHARES_MAX && got[0].user == 1000 - VFS_SHARES_MAX + 1 && got[31].user == 1000);
	check("delete many", unlink("many") == 0);
	check("new only for directories", !share("given", scott, VFS_SHARE_READ | VFS_SHARE_NEW) && !share("given", 0, VFS_SHARE_READ) && errno == EINVAL);
	many[0] = many[1];
	check("nobody twice", !vfs_set_shares("given", many, 2) && errno == EINVAL);
	check("not on mem", put("/mem/own", "x", 0600) && !vfs_set_shares("/mem/own", many, 1) && errno == ENOTSUP);

	/* Linux's own, which it keeps with the inode */
	check("linux's", vfs_get_shares("linux", got, 2) == 1 && got[0].user == scott && got[0].may == VFS_SHARE_READ);
	many[0] = got[0];
	many[1] = (vfs_share){ .user = 77, .may = VFS_SHARE_READ | VFS_SHARE_WRITE };
	check("change linux's", vfs_set_shares("linux", many, 2) && vfs_get_shares("linux", got, 3) == 2 && got[1].user == 77);
}

static void use_shares(uid_t owner)
{
	const vfs_share us = { .user = getuid(), .may = 7 };
	check("read given", has("given", "for scott"));
	refused("write given", open("given", O_WRONLY), EACCES);
	check("share given with ourselves", !vfs_set_shares("given", &us, 1) && errno == EACCES);
	check("write edited", put("edited", "by scott", 0600) && has("edited", "by scott") && is("edited", owner, 0660));
	refused("read taken", open("taken", O_RDONLY), EACCES);
	refused("read limited", open("limited", O_RDONLY), EACCES);
	refused("read notscott", open("notscott", O_RDONLY), EACCES);
	refused("read before", open("team/before", O_RDONLY), EACCES);
	check("write after", put("team/after", "by scott", 0600) && put("team/more/file", "by scott", 0600));
	refused("read secret", open("team/secret", O_RDONLY), EACCES);
	check("make in more", put("team/more/ours", "x", 0600) && unlink("team/more/ours") == 0 && unlink("team/secret") == 0);
	check("read linux's", has("linux", "from linux\n"));
	refused("write linux's", open("linux", O_WRONLY), EACCES);
}

static void make(void)
{
	const uid_t me = getuid();
	check("put private", put("private", "secret", 0600) && has("private", "secret"));
	check("private's mode", is("private", me, 0600));
	check("put public", put("public", "hello", 0666) && is("public", me, 0644));
	check("put shared", put("shared", "all", 0600) && chmod("shared", 0666) == 0 && is("shared", me, 0666));
	umask(077);
	check("umask", put("masked", "", 0666) && is("masked", me, 0600) && mkdir("closed", 0777) == 0 && is("closed", me, 0700));
	umask(022);
	check("put in closed", put("closed/file", "in", 0644));
	check("mkdir open", mkdir("open", 0755) == 0 && put("open/file", "in", 0644));
	check("mkdir all", mkdir("all", 0755) == 0 && chmod("all", 0777) == 0 && put("all/file", "in", 0600));
	check("mkdir sticky", mkdir("sticky", 0755) == 0 && chmod("sticky", 01777) == 0 && put("sticky/file", "in", 0666));

	/* One that's only for reading can still be written by whoever made it, until it's closed */
	int fd = open("object", O_RDWR | O_CREAT | O_EXCL, 0444);
	check("write to object", fd >= 0 && write(fd, "ab", 2) == 2 && ftruncate(fd, 1) == 0 && close(fd) == 0 && has("object", "a"));
	refused("open object again", open("object", O_WRONLY), EACCES);
	refused("empty object", truncate("object", 0), EACCES);
	fd = open("late", O_RDWR | O_CREAT, 0644);
	check("fchmod", fd >= 0 && fchmod(fd, 0) == 0 && write(fd, "x", 1) == 1 && close(fd) == 0 && is("late", me, 0));
	refused("read late", open("late", O_RDONLY), EACCES);
	check("access", access("late", F_OK) == 0 && access("late", R_OK) < 0 && access("public", R_OK | W_OK) == 0 && access("public", X_OK) < 0);
	refused("give it away", chown("public", me + 1, (gid_t)-1), EPERM);
	check("chown to me", chown("public", me, getgid()) == 0);

	/* What was here before users had files is still everyone's */
	check("system's file", has("system", "old\n") && put("system", "new", 0600) && has("system", "new"));
	make_shares();
}

static void other(uid_t owner)
{
	char all[8192];
	refused("read private", open("private", O_RDONLY), EACCES);
	refused("write private", open("private", O_WRONLY), EACCES);
	refused("empty private", open("private", O_WRONLY | O_TRUNC), EACCES);
	refused("empty private by name", truncate("private", 0), EACCES);
	refused("chmod private", chmod("private", 0666), EACCES);
	refused("delete private", unlink("private"), EACCES);
	refused("rename private", rename("private", "mine"), EACCES);
	check("put mine", put("mine", "x", 0600));
	refused("replace private", rename("mine", "private"), EACCES);
	check("private is there", is("private", owner, 0600));
	/* (what the C library doesn't let programs say) */
	check("say it's open", vfs_write("private", 0, "x", 1, VFS_FILE_OPEN, NULL) < 0);
	vfs_for_user(owner);
	check("say we're someone else", vfs_read("private", 0, all, sizeof(all), NULL) < 0 && vfs_write("private", 0, "x", 1, 0, NULL) < 0);
	vfs_for_user(0);
	check("and the system", vfs_read("private", 0, all, sizeof(all), NULL) < 0);

	check("read public", has("public", "hello"));
	refused("write public", open("public", O_WRONLY), EACCES);
	refused("change its time", utimensat(AT_FDCWD, "public", NULL, 0), EACCES);
	check("write shared", put("shared", "theirs", 0666) && has("shared", "theirs") && is("shared", owner, 0666));

	refused("look in closed", open("closed/file", O_RDONLY), EACCES);
	refused("make in closed", mkdir("closed/new", 0777), EACCES);
	check("list closed", vfs_list("closed", 0, (vfs_file_entry *)all, 1) < 0);
	check("read in open", has("open/file", "in"));
	refused("make in open", open("open/new", O_WRONLY | O_CREAT, 0666), EACCES);
	refused("delete in open", unlink("open/file"), EACCES);
	refused("move into open", rename("mine", "open/mine"), EACCES);
	refused("rename open", rename("open", "opened"), EACCES);
	check("delete in all", unlink("all/file") == 0);
	refused("delete in sticky", unlink("sticky/file"), EACCES);
	check("our own in sticky", put("sticky/ours", "x", 0600) && unlink("sticky/ours") == 0);
	refused("delete closed", rmdir("closed"), EACCES);
	check("delete mine", unlink("mine") == 0);
	use_shares(owner);
}

int main(int argc, char **argv)
{
	struct stat s;
	const bool there = auth_init_connect();
	vfs_files_for_libc();
	if (argc != 3 || !there || chdir(argv[2]) != 0) {
		printf("Usage: owntest make|other DIRECTORY\n");
		return 1;
	}
	if (strcmp(argv[1], "make") == 0)
		make();
	else if (stat("private", &s) == 0 && s.st_uid != getuid())
		other(s.st_uid);
	else
		check("private is someone else's", false);
	printf("owntest %s: user %u, %d tests, %d wrong\n", argv[1], (unsigned)getuid(), tests, wrong);
	return wrong != 0;
}
