// SPDX-FileCopyrightText: 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

/* Do posix_spawn, waitpid, pipes and signals work ? With no arguments it tries them all, and what it
 * starts is itself, with one that says what to be. (scripts/programs.py looks at what's on the screen) */

#define _GNU_SOURCE /* (pipe2) */
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <signal.h>
#include <spawn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

#include "sys/os.h"
#include "auth/auth.h"
#include "vfs/file.h"

#define ME "/bfos/progs/spawning.bin"
#define LINES 5000
#define LONG_ONE 100 /* (how long each argument is) */
#define LONG_VARIABLE 40000

static int wrong = 0, tests = 0;

static void check(const char *what, bool ok)
{
	tests++;
	if (!ok) {
		wrong++;
		printf("WRONG: %s (errno %d)\n", what, errno);
	}
}

/* ---- What it can be ---- */

static volatile sig_atomic_t got_usr1;

static void on_usr1(int sig)
{
	if (write(1, "caught\n", 7) != 7)
		_exit(99);
	got_usr1 = sig; /* (last: this is another thread, and then the main one ends the program) */
}

static void *echo(void *unused)
{
	char text[20];
	const ssize_t got = read(0, text, sizeof(text));
	return (got > 0 && write(1, text, got) == got) ? unused : NULL;
}

/* ---- What exec's program has ---- */

static void again(const char *what, const char *first, const char *second)
{
	execl(ME, "spawning", what, first, second, (char *)NULL);
}

static bool is_signal_in(int (*get)(sigset_t *set), int sig)
{
	sigset_t set;
	return get(&set) == 0 && sigismember(&set, sig);
}

static int get_blocked(sigset_t *set)
{
	return sigprocmask(SIG_BLOCK, NULL, set);
}

#define HANDED "/mem/handed.txt"

/* Give the next program some of everything */
static int hand_over(char *pid)
{
	sigset_t set;
	const int file = open(HANDED, O_RDWR | O_CREAT | O_TRUNC, 0644), other = open("/bfos/progs/nothing.bin", O_RDONLY | O_CLOEXEC);
	const int gone = open("/mem/gone.txt", O_RDWR | O_CREAT | O_TRUNC, 0644);
	int ends[2];
	sigemptyset(&set);
	sigaddset(&set, SIGUSR2);
	if (file != 3 || other != 4 || gone != 5 || dup2(file, 9) != 9 || pipe2(ends, O_CLOEXEC) != 0 || dup2(1, 20) != 20)
		return 90;
	if (write(file, "abc", 3) != 3 || write(gone, "still", 5) != 5 || unlink("/mem/gone.txt") != 0 || chdir("/mem") != 0)
		return 91;
	signal(SIGUSR1, SIG_IGN);
	signal(SIGTERM, on_usr1);
	sigprocmask(SIG_BLOCK, &set, NULL);
	raise(SIGUSR2);
	alarm(100);
	setenv("COLOUR", "green", 1);
	again("handed", pid, "");
	return 92;
}

/* and does it have all of that ? Returns which of them it hasn't */
static int handed(const char *pid)
{
	char text[10], where[200];
	int bad = 0;
	if (getpid() != atoi(pid))
		bad = 1;
	else if (write(9, "def", 3) != 3 || lseek(3, 0, SEEK_CUR) != 6 || fcntl(4, F_GETFD) != -1) /* (3 and 9 are the same one) */
		bad = 2;
	else if (lseek(5, 0, SEEK_SET) != 0 || read(5, text, sizeof(text)) != 5 || memcmp(text, "still", 5) != 0)
		bad = 3;
	else if (fcntl(6, F_GETFD) != -1 || fcntl(7, F_GETFD) != -1 || fcntl(0, F_GETFD) == -1)
		bad = 4;
	else if (signal(SIGUSR1, SIG_DFL) != SIG_IGN || signal(SIGTERM, SIG_DFL) != SIG_DFL)
		bad = 5;
	else if (!is_signal_in(get_blocked, SIGUSR2) || is_signal_in(get_blocked, SIGUSR1) || !is_signal_in(sigpending, SIGUSR2))
		bad = 6;
	else if (strcmp(getenv("COLOUR"), "green") != 0 || strcmp(getcwd(where, sizeof(where)), "/mem") != 0)
		bad = 7;
	else if (alarm(0) < 50)
		bad = 8;
	else if (write(20, "handed\n", 7) != 7)
		bad = 9;
	return bad;
}

/* ---- What it had started, and its own pipes ---- */

#define KEPT 50000 /* (how much is in a pipe that only it has) */

/* Where the next program finds each of them */
enum { KEPT_IN = 20, KEPT_OUT, OVER_IN, COUNT_IN, ADD_OUT, ADD_IN, CATCH_IN, STAY_IN };
/* and what it's told of what was started */
enum { SELF, ENDED, COUNT, ADD, CATCH, CHANGES, PRETEND, STAY, FAMILY };

static char kept[KEPT];

static char kept_at(int i)
{
	return i * 7 + i / 256;
}

static pid_t start_two(const char *what, const char *first, const char *second, int in, int out);

/* One whose stdout is a pipe, that's here as this */
static pid_t start_from(const char *what, const char *first, int in, int here)
{
	int ends[2];
	if (pipe2(ends, O_CLOEXEC) != 0)
		return -1;
	const pid_t pid = start_two(what, first, "", in, ends[1]);
	return (dup3(ends[0], here, O_CLOEXEC) == here && close(ends[0]) == 0 && close(ends[1]) == 0) ? pid : -1;
}

/* Start some, and have the next program get to know them */
static int leave_family(int delay)
{
	pid_t pids[FAMILY];
	char text[200];
	int ends[2], status;
	pids[SELF] = getpid();
	/* (it goes around the end of the pipe) */
	if (pipe2(ends, O_CLOEXEC) != 0 || write(ends[1], kept, KEPT) != KEPT || read(ends[0], kept, KEPT) != KEPT)
		return 90;
	for (int i = 0; i < KEPT; i++)
		kept[i] = kept_at(i);
	if (write(ends[1], kept, KEPT) != KEPT || dup3(ends[0], KEPT_IN, O_CLOEXEC) != KEPT_IN || dup3(ends[1], KEPT_OUT, O_CLOEXEC) != KEPT_OUT)
		return 91;
	close(ends[0]);
	close(ends[1]);
	if (pipe2(ends, O_CLOEXEC) != 0 || write(ends[1], "over", 4) != 4 || close(ends[1]) != 0 || dup3(ends[0], OVER_IN, O_CLOEXEC) != OVER_IN)
		return 92;
	close(ends[0]);

	pids[CATCH] = start_from("catch", "", 0, CATCH_IN);
	pids[STAY] = start_from("wait", "", 0, STAY_IN);
	pids[ENDED] = start_two("status", "21", "", 0, 1);
	if (read(CATCH_IN, text, 6) != 6 || read(STAY_IN, text, 6) != 6)
		return 93;
	waitpid(pids[ENDED], &status, 0);
	pids[ENDED] = start_two("status", "21", "", 0, 1); /* (that one was only for how long it takes) */
	if ((pids[PRETEND] = vfork()) == 0)
		_exit(22);
	pids[COUNT] = start_from("count", "", 0, COUNT_IN);
	if (pipe2(ends, O_CLOEXEC) != 0)
		return 94;
	pids[ADD] = start_from("add", "", ends[0], ADD_IN);
	if (dup3(ends[1], ADD_OUT, O_CLOEXEC) != ADD_OUT || close(ends[0]) != 0 || close(ends[1]) != 0)
		return 95;
	pids[CHANGES] = start_two("changes", "23", "", 0, 1); /* (it's likely to be in the middle of that) */
	usleep(delay * 1000);

	for (int i = KEPT_IN; i <= STAY_IN; i++)
		fcntl(i, F_SETFD, 0);
	text[0] = '\0';
	for (int i = 0; i < FAMILY; i++)
		sprintf(text + strlen(text), "%d ", (int)pids[i]);
	again("family", text, "");
	return 96;
}

static int code_of(pid_t pid)
{
	int status = -1;
	if (waitpid(pid, &status, 0) != pid)
		return -1;
	return WIFEXITED(status) ? WEXITSTATUS(status) : 1000 + WTERMSIG(status);
}

static bool has_line(int fd, const char *line)
{
	char text[50] = "";
	size_t length = 0;
	ssize_t got;
	while (length < sizeof(text) - 1 && (got = read(fd, text + length, sizeof(text) - 1 - length)) > 0)
		length += got;
	return strcmp(text, line) == 0;
}

static int look_at_pipes(void)
{
	size_t done = 0;
	ssize_t got;
	while (done < KEPT && (got = read(KEPT_IN, kept + done, KEPT - done)) > 0)
		done += got;
	for (int i = 0; i < KEPT; i++)
		if (done != KEPT || kept[i] != kept_at(i))
			return 2;
	/* (both ends are here, and only here) */
	if (write(KEPT_OUT, "more", 4) != 4 || close(KEPT_OUT) != 0 || !has_line(KEPT_IN, "more"))
		return 3;
	return has_line(OVER_IN, "over") ? 0 : 4;
}

static int get_family(char *text)
{
	int pids[FAMILY], lines = 0, number;
	for (int i = 0; i < FAMILY; i++)
		pids[i] = strtol(text, &text, 10);
	if (getpid() != pids[SELF])
		return 1;
	const int bad = look_at_pipes();
	if (bad != 0)
		return bad;
	if (code_of(pids[ENDED]) != 21 || code_of(pids[PRETEND]) != 22 || code_of(pids[CHANGES]) != 23)
		return 5;
	FILE *from = fdopen(COUNT_IN, "r"), *to = fdopen(ADD_OUT, "w");
	while (from != NULL && fscanf(from, "line %d\n", &number) == 1 && number == lines)
		lines++;
	if (lines != LINES || code_of(pids[COUNT]) != 0)
		return 6;
	for (int i = 0; to != NULL && i < LINES; i++)
		fprintf(to, "line %d\n", i);
	if (to == NULL || fclose(to) != 0 || !has_line(ADD_IN, "5000 12497500\n") || code_of(pids[ADD]) != 0)
		return 7;
	if (kill(pids[CATCH], SIGUSR1) != 0 || !has_line(CATCH_IN, "caught\n") || code_of(pids[CATCH]) != 12)
		return 8;
	if (kill(pids[STAY], SIGKILL) != 0 || !has_line(STAY_IN, "") || code_of(pids[STAY]) != 1000 + SIGKILL)
		return 9;
	if (waitpid(-1, NULL, 0) != -1 || errno != ECHILD)
		return 10;
	/* and it can have more */
	const pid_t pid = vfork();
	if (pid == 0)
		_exit(24);
	return (pid != pids[PRETEND] && code_of(pid) == 24 && code_of(start_two("status", "25", "", 0, 1)) == 25) ? 0 : 11;
}

static int be_replaced(int argc, char **argv)
{
	const char *what = argv[1];
	char number[20];
	sigset_t set;
	if (argc < 4)
		return 98;
	const int count = atoi(argv[2]);
	sprintf(number, "%d", count - 1);
	if (strcmp(what, "hand") == 0) {
		sprintf(number, "%d", (int)getpid());
		return hand_over(number);
	}
	if (strcmp(what, "handed") == 0)
		return handed(argv[2]);
	if (strcmp(what, "relay") == 0) { /* a signal comes while one of them is starting the next. The last has to have it */
		if (count == atoi(argv[3])) {
			sigemptyset(&set);
			sigaddset(&set, SIGUSR1);
			sigprocmask(SIG_BLOCK, &set, NULL);
			if (write(1, "ready\n", 6) != 6)
				return 1;
		}
		if (count > 0) {
			again("relay", number, argv[3]);
			return 2;
		}
		for (int i = 0; i < 300 && !is_signal_in(sigpending, SIGUSR1); i++)
			usleep(10000);
		return is_signal_in(sigpending, SIGUSR1) ? 0 : 3;
	}
	if (strcmp(what, "waiting") == 0) { /* one that waits, in this one's place */
		again("wait", "", "");
		return 1;
	}
	if (strcmp(what, "read") == 0) { /* 2 characters each, from what they were given */
		char two[2];
		if (count == 0)
			return 0;
		if (read(0, two, 2) != 2 || write(1, two, 2) != 2)
			return 1;
		again("read", number, argv[3]);
		return 2;
	}
	if (strcmp(what, "leave") == 0)
		return leave_family(count);
	if (strcmp(what, "family") == 0)
		return get_family(argv[2]);
	if (strcmp(what, "changes") == 0) { /* a few times */
		again((atoi(argv[3]) < 3) ? "changes" : "status", argv[2], (atoi(argv[3]) == 0) ? "1" : (atoi(argv[3]) == 1) ? "2" : "3");
		return 2;
	}
	if (strcmp(what, "stay") == 0) { /* this one's socket can't go with it, so it has to wait for the other */
		if (socket(AF_INET, SOCK_STREAM, 0) == -1)
			return 1;
		again("status", argv[2], "");
		return 2;
	}
	if (strcmp(what, "fail") == 0) { /* it can't, so it's still here, and as it was */
		signal(SIGUSR1, on_usr1);
		if (execl("/none/none", "none", (char *)NULL) != -1 || errno != ENOENT)
			return 1;
		if (execl("/mem/7", "7", (char *)NULL) != -1) /* (it's there, but it isn't a program) */
			return 2;
		if (write(1, "ready\n", 6) != 6)
			return 3;
		while (!got_usr1)
			pause();
		return 14;
	}
	return 98;
}

static int be(int argc, char **argv)
{
	const char *what = argv[1];
	if (strcmp(what, "status") == 0)
		return atoi(argv[2]);
	if (strcmp(what, "say") == 0) {
		char where[200];
		printf("%d %s %s %s\n", argc, argv[argc - 1], getenv("COLOUR"), getcwd(where, sizeof(where)));
		return 0;
	}
	if (strcmp(what, "long") == 0) { /* is all of it here, and in order ? */
		const char *more = getenv("LONG");
		for (int i = 2; i < argc; i++)
			if (atoi(argv[i]) != i || strlen(argv[i]) != LONG_ONE)
				return 1;
		return (argc == atoi(getenv("COUNT")) && (more == NULL || strlen(more) == LONG_VARIABLE)) ? 5 : 2;
	}
	if (strcmp(what, "errors") == 0) {
		printf("out\n");
		fflush(stdout);
		fprintf(stderr, "err\n");
		return 0;
	}
	if (strcmp(what, "both") == 0) { /* one thread waits for something to read, and the other writes */
		pthread_t thread;
		void *got;
		if (pthread_create(&thread, NULL, echo, argv) != 0)
			return 1;
		usleep(100000);
		if (write(1, "ready\n", 6) != 6 || pthread_join(thread, &got) != 0)
			return 2;
		return got == argv ? 13 : 3;
	}
	if (strcmp(what, "count") == 0) {
		for (int i = 0; i < LINES; i++)
			printf("line %d\n", i);
		return 0;
	}
	if (strcmp(what, "add") == 0) { /* how many lines, and what do their numbers come to ? */
		int number, lines = 0;
		long sum = 0;
		while (scanf("line %d\n", &number) == 1) {
			lines++;
			sum += number;
		}
		printf("%d %ld\n", lines, sum);
		return 0;
	}
	if (strcmp(what, "catch") == 0) {
		signal(SIGUSR1, on_usr1);
		if (write(1, "ready\n", 6) != 6)
			return 1;
		while (!got_usr1)
			pause();
		return 12;
	}
	if (strcmp(what, "wait") == 0) {
		if (write(1, "ready\n", 6) != 6)
			return 1;
		while (1)
			pause();
	}
	if (strcmp(what, "parent") == 0) { /* it has one of its own, with the same stdout */
		char me[] = ME, wait[] = "wait";
		char *arguments[] = { me, wait, NULL };
		if (posix_spawn(NULL, ME, NULL, NULL, arguments, NULL) != 0)
			return 1;
		while (1)
			pause();
	}
	if (strcmp(what, "files") == 0) /* are only these open ? */
		return (fcntl(0, F_GETFD) != -1) | (fcntl(1, F_GETFD) != -1) << 1 | (fcntl(2, F_GETFD) != -1) << 2
			| (fcntl(3, F_GETFD) != -1) << 3 | (fcntl(4, F_GETFD) != -1) << 4;
	if (strcmp(what, "exec") == 0) { /* have another in this one's place */
		execl(ME, "spawning", "status", argv[2], (char *)NULL);
		return 97;
	}
	return be_replaced(argc, argv);
}

/* ---- Trying them ---- */

static pid_t start(const char *what, const char *more, posix_spawn_file_actions_t *actions)
{
	char me[] = ME, first[20], second[20];
	char *arguments[] = { me, first, second, NULL };
	strcpy(first, what);
	strcpy(second, more);
	pid_t pid = -1;
	const int why = posix_spawn(&pid, ME, actions, NULL, arguments, NULL);
	if (why != 0) {
		errno = why;
		check(what, false);
		return -1;
	}
	return pid;
}

static int status_of(pid_t pid);

/* The same with two */
static pid_t start_two(const char *what, const char *first, const char *second, int in, int out)
{
	char me[] = ME, texts[3][20];
	char *arguments[] = { me, texts[0], texts[1], texts[2], NULL };
	posix_spawn_file_actions_t actions;
	pid_t pid = -1;
	strcpy(texts[0], what);
	strcpy(texts[1], first);
	strcpy(texts[2], second);
	posix_spawn_file_actions_init(&actions);
	posix_spawn_file_actions_adddup2(&actions, in, 0);
	posix_spawn_file_actions_adddup2(&actions, out, 1);
	check(what, posix_spawn(&pid, ME, &actions, NULL, arguments, NULL) == 0);
	posix_spawn_file_actions_destroy(&actions);
	return pid;
}

static int status_of(pid_t pid)
{
	int status = -1;
	return waitpid(pid, &status, 0) == pid ? status : -1;
}

/* Start one with its stdout to a pipe. Returns the end to read */
static int start_to_pipe(const char *what, const char *more, pid_t *pid)
{
	int ends[2];
	posix_spawn_file_actions_t actions;
	if (pipe2(ends, O_CLOEXEC) != 0) {
		check("pipe2", false);
		return -1;
	}
	posix_spawn_file_actions_init(&actions);
	posix_spawn_file_actions_adddup2(&actions, ends[1], 1);
	*pid = start(what, more, &actions);
	posix_spawn_file_actions_destroy(&actions);
	close(ends[1]);
	return ends[0];
}

/* Read all that there is until the end */
static size_t read_all(int fd, char *to, size_t max)
{
	size_t length = 0;
	ssize_t got;
	while (length < max - 1 && (got = read(fd, to + length, max - 1 - length)) > 0)
		length += got;
	to[length] = '\0';
	return length;
}

static bool next_line(int fd, const char *line)
{
	char text[20] = "";
	return read(fd, text, strlen(line)) == (ssize_t)strlen(line) && strcmp(text, line) == 0;
}

static volatile sig_atomic_t children;

static void on_child(int sig)
{
	(void)sig;
	children++;
}

static void try_starting(void)
{
	char text[200];
	pid_t pid, other;
	int status, fd;
	signal(SIGCHLD, on_child);
	status = status_of(start("status", "7", NULL));
	check("a status", WIFEXITED(status) && WEXITSTATUS(status) == 7);
	pid = start("status", "3", NULL);
	other = start("status", "4", NULL);
	check("they have their own ids", pid > 1 && other > 1 && pid != other && pid != getpid());
	check("the second of two", WEXITSTATUS(status_of(other)) == 4);
	check("and the first", WEXITSTATUS(status_of(pid)) == 3);
	check("there are no more", waitpid(-1, &status, 0) == -1 && errno == ECHILD);
	thread_sleep(100);
	check("SIGCHLD", children > 0);
	signal(SIGCHLD, SIG_DFL);

	char gone[] = "/bfos/progs/none";
	char *arguments[] = { gone, NULL };
	check("one that isn't there", posix_spawn(&pid, gone, NULL, NULL, arguments, NULL) == ENOENT);
	check("nor in PATH", posix_spawnp(&pid, "none", NULL, NULL, arguments, NULL) == ENOENT);

	setenv("COLOUR", "blue", 1);
	check("chdir", chdir("/bfos/progs/../progs") == 0);
	fd = start_to_pipe("say", "two words", &pid);
	read_all(fd, text, sizeof(text));
	check("what it's given", strcmp(text, "3 two words blue /bfos/progs\n") == 0);
	close(fd);
	status_of(pid);
	check("a path from there", access("spawning.bin", R_OK) == 0 && access("none", R_OK) == -1 && errno == ENOENT);
	check("PATH", setenv("PATH", "/none:/bfos/progs", 1) == 0);
	char name[] = "spawning", what[] = "status", nine[] = "9";
	char *found[] = { name, what, nine, NULL };
	check("found in PATH", posix_spawnp(&pid, name, NULL, NULL, found, NULL) == 0 && WEXITSTATUS(status_of(pid)) == 9);
	/* (it isn't in /bin, but that's where another system's would be) */
	check("found from /bin", posix_spawn(&pid, "/bin/spawning", NULL, NULL, found, NULL) == 0 && WEXITSTATUS(status_of(pid)) == 9);
	check("PATH", setenv("PATH", "/none:/mem/not/there:/bfos/progs", 1) == 0);
	check("last of three", posix_spawn(&pid, "/usr/bin/spawning", NULL, NULL, found, NULL) == 0 && WEXITSTATUS(status_of(pid)) == 9);
	check("not from /none", posix_spawn(&pid, "/none/spawning", NULL, NULL, found, NULL) == ENOENT);
	check("out of there", chdir("/") == 0);
}

/* Start one with this many arguments. Returns what it does, or -1 (with errno) if it can't start */
static int start_long(int count)
{
	char me[] = ME, what[] = "long", number[20];
	char **arguments = calloc(count + 1, sizeof(*arguments)), *text = malloc(count * (LONG_ONE + 1));
	pid_t pid;
	int why = ENOMEM;
	if (arguments != NULL && text != NULL) {
		arguments[0] = me;
		arguments[1] = what;
		for (int i = 2; i < count; i++) {
			arguments[i] = text + i * (LONG_ONE + 1);
			sprintf(arguments[i], "%0*d", LONG_ONE, i);
		}
		sprintf(number, "%d", count);
		setenv("COUNT", number, 1);
		why = posix_spawn(&pid, ME, NULL, NULL, arguments, environ);
	}
	free(arguments);
	free(text);
	errno = why;
	return (why == 0) ? WEXITSTATUS(status_of(pid)) : -1;
}

/* More than goes in one message */
static void try_long(void)
{
	static const int counts[] = { 3, 130, 140, 280, 2000 };
	for (size_t i = 0; i < sizeof(counts) / sizeof(counts[0]); i++)
		check("long arguments", start_long(counts[i]) == 5);
	check("too long", start_long(4000) == -1 && errno == E2BIG);
	check("one after that", WEXITSTATUS(status_of(start("status", "8", NULL))) == 8);
	char *variable = calloc(1, LONG_VARIABLE + 1);
	check("memory", variable != NULL);
	if (variable != NULL) {
		memset(variable, 'x', LONG_VARIABLE);
		setenv("LONG", variable, 1);
		check("a long environment", start_long(3) == 5 && start_long(300) == 5);
		unsetenv("LONG");
		free(variable);
	}
}

static void try_files(void)
{
	char text[200];
	pid_t pid, other;
	int ends[2];
	posix_spawn_file_actions_t actions;
	/* (both to one file: they have the same place in it) */
	posix_spawn_file_actions_init(&actions);
	posix_spawn_file_actions_addopen(&actions, 1, "/mem/out.txt", O_WRONLY | O_CREAT | O_TRUNC, 0644);
	posix_spawn_file_actions_adddup2(&actions, 1, 2);
	check("to a file", status_of(start("errors", "", &actions)) == 0);
	posix_spawn_file_actions_destroy(&actions);
	int fd = open("/mem/out.txt", O_RDONLY);
	read_all(fd, text, sizeof(text));
	check("what's in it", strcmp(text, "out\nerr\n") == 0);
	close(fd);
	unlink("/mem/out.txt");

	/* count | add, with what add says to another pipe */
	pid = -1;
	fd = start_to_pipe("count", "", &pid);
	posix_spawn_file_actions_init(&actions);
	check("pipe", pipe2(ends, O_CLOEXEC) == 0);
	posix_spawn_file_actions_adddup2(&actions, fd, 0);
	posix_spawn_file_actions_adddup2(&actions, ends[1], 1);
	other = start("add", "", &actions);
	posix_spawn_file_actions_destroy(&actions);
	close(fd);
	close(ends[1]);
	read_all(ends[0], text, sizeof(text));
	close(ends[0]);
	char expected[40];
	snprintf(expected, sizeof(expected), "%d %ld\n", LINES, (long)LINES * (LINES - 1) / 2);
	check("one to another", strcmp(text, expected) == 0);
	check("they ended", status_of(pid) == 0 && status_of(other) == 0);

	/* (nothing reads what it says) */
	fd = start_to_pipe("count", "", &pid);
	close(fd);
	const int status = status_of(pid);
	check("SIGPIPE", WIFSIGNALED(status) && WTERMSIG(status) == SIGPIPE);

	/* 3 is for it, and 4 isn't */
	check("dups", dup2(1, 3) == 3 && dup2(1, 4) == 4 && fcntl(4, F_SETFD, FD_CLOEXEC) == 0);
	check("which it has", WEXITSTATUS(status_of(start("files", "", NULL))) == 0xf);
	close(3);
	close(4);
	posix_spawn_file_actions_init(&actions);
	posix_spawn_file_actions_addclose(&actions, 0);
	check("without one", WEXITSTATUS(status_of(start("files", "", &actions))) == 6);
	posix_spawn_file_actions_destroy(&actions);
}

/* vfork's child changes things for itself, and all of them are as they were here afterwards */
static __attribute__((noinline)) pid_t try_child(int in, int out, const char *program)
{
	const pid_t pid = vfork();
	if (pid == 0) {
		signal(SIGUSR2, SIG_IGN);
		if (chdir("/mem") != 0)
			_exit(96);
		dup2(out, 1);
		close(in);
		close(0);
		execlp(program, program, "say", "from vfork", (char *)NULL);
		_exit(95);
	}
	return pid;
}

static void try_vfork(void)
{
	char text[200], where[200];
	int ends[2];
	check("pipe", pipe(ends) == 0);
	pid_t pid = try_child(ends[0], ends[1], "spawning");
	check("vfork", pid > 0 && pid != getpid());
	close(ends[1]);
	read_all(ends[0], text, sizeof(text));
	check("what it was given", strcmp(text, "3 from vfork blue /mem\n") == 0);
	check("its status", status_of(pid) == 0);
	close(ends[0]);
	check("our files", fcntl(0, F_GETFD) != -1 && fcntl(1, F_GETFD) != -1 && fcntl(ends[0], F_GETFD) == -1);
	check("our directory", strcmp(getcwd(where, sizeof(where)), "/") == 0);
	check("our signals", signal(SIGUSR2, SIG_DFL) == SIG_DFL);

	pid = try_child(-1, 1, "none"); /* (exec fails, so it ends) */
	check("no such program", pid > 0 && WEXITSTATUS(status_of(pid)) == 95);

	/* one in another */
	pid = vfork();
	if (pid == 0) {
		const pid_t inside = vfork();
		if (inside == 0)
			execl(ME, "spawning", "status", "21", (char *)NULL);
		_exit(WEXITSTATUS(status_of(inside)) + 1);
	}
	check("one in another", WEXITSTATUS(status_of(pid)) == 22);
	check("exec", WEXITSTATUS(status_of(start("exec", "33", NULL))) == 33);
	check("there are no more", waitpid(-1, NULL, 0) == -1 && errno == ECHILD);
}

static void try_exec(void)
{
	int ends[2], status;
	char text[20];
	check("pipe", pipe2(ends, O_CLOEXEC) == 0);
	check("what exec's program has", (status = status_of(start_two("hand", "0", "", 0, ends[1]))) == 0);
	if (status != 0)
		printf("(it said %d)\n", WEXITSTATUS(status));
	check("it could write", next_line(ends[0], "handed\n"));
	int fd = open(HANDED, O_RDONLY);
	check("the file", read_all(fd, text, sizeof(text)) == 6 && strcmp(text, "abcdef") == 0);
	lseek(fd, 0, SEEK_SET);
	check("a file of ours", status_of(start_two("read", "3", "", fd, ends[1])) == 0 && lseek(fd, 0, SEEK_CUR) == 6);
	check("what they read", read(ends[0], text, 6) == 6 && memcmp(text, "abcdef", 6) == 0);
	close(fd);
	unlink(HANDED);

	/* (at different times, as each takes a while) */
	for (int i = 0; i < 6; i++) {
		const pid_t pid = start_two("relay", "4", "4", 0, ends[1]);
		check("the first", next_line(ends[0], "ready\n"));
		usleep(i * 13000);
		check("a signal on the way", kill(pid, SIGUSR1) == 0 && status_of(pid) == 0);
	}
	static const int kinds[] = { SIGTERM, SIGKILL };
	for (int i = 0; i < 8; i++) {
		const pid_t pid = start_two("waiting", "", "", 0, ends[1]);
		if (i < 2)
			check("it's waiting", next_line(ends[0], "ready\n"));
		else
			usleep(i * 7000);
		check("ending it", kill(pid, kinds[i % 2]) == 0);
		status = status_of(pid);
		check("what ended it", WIFSIGNALED(status) && WTERMSIG(status) == kinds[i % 2]);
		fcntl(ends[0], F_SETFL, O_NONBLOCK);
		while (read(ends[0], text, sizeof(text)) > 0) ;
		fcntl(ends[0], F_SETFL, 0);
	}
	for (int i = 0; i < 8; i++) {
		sprintf(text, "%d", i * 15);
		status = status_of(start_two("leave", text, "", 0, ends[1]));
		check("what it had started, and pipes", status == 0);
		if (status != 0)
			printf("(it said %d, signal %d)\n", WEXITSTATUS(status), WTERMSIG(status));
	}
	check("one that has a socket", WEXITSTATUS(status_of(start_two("stay", "44", "", 0, ends[1]))) == 44);

	fd = open("/mem/7", O_WRONLY | O_CREAT | O_TRUNC, 0755);
	check("not a program", write(fd, "nothing", 7) == 7 && close(fd) == 0);
	const pid_t pid = start_two("fail", "", "", 0, ends[1]);
	check("it can't", next_line(ends[0], "ready\n") && kill(pid, SIGUSR1) == 0 && next_line(ends[0], "caught\n"));
	check("it's still there", WEXITSTATUS(status_of(pid)) == 14);
	unlink("/mem/7");
	close(ends[0]);
	close(ends[1]);
}

/* What waits for one pipe doesn't stop anything else */
static void try_waiting(void)
{
	int in[2], out[2];
	char text[10];
	posix_spawn_file_actions_t actions;
	check("pipes", pipe2(in, O_CLOEXEC) == 0 && pipe2(out, O_CLOEXEC | O_NONBLOCK) == 0);
	check("there's nothing in it", read(out[0], text, sizeof(text)) == -1 && errno == EAGAIN);
	posix_spawn_file_actions_init(&actions);
	posix_spawn_file_actions_adddup2(&actions, in[0], 0);
	posix_spawn_file_actions_adddup2(&actions, out[1], 1);
	const pid_t pid = start("both", "", &actions);
	posix_spawn_file_actions_destroy(&actions);
	close(in[0]);
	ssize_t got = -1;
	for (int i = 0; i < 200 && got == -1; i++) { /* (it can't be waited for, in case it never comes) */
		usleep(10000);
		got = read(out[0], text, sizeof(text));
	}
	check("one thread writes while another waits", got == 6 && memcmp(text, "ready\n", 6) == 0);
	check("waiting now", fcntl(out[0], F_SETFL, 0) == 0 && fcntl(out[1], F_SETFL, 0) == 0 && close(out[1]) == 0);
	check("then that one reads", write(in[1], "four\n", 5) == 5 && next_line(out[0], "four\n"));
	check("both did", WEXITSTATUS(status_of(pid)) == 13);
	close(in[1]);
	close(out[0]);

	/* one that's full */
	static char lots[1000];
	size_t all = 0;
	check("another", pipe2(in, O_NONBLOCK) == 0);
	while ((got = write(in[1], lots, sizeof(lots))) > 0 && all < 1000000)
		all += got;
	check("it's full", got == -1 && errno == EAGAIN && all > 4096);
	check("and then it isn't", read(in[0], lots, sizeof(lots)) == sizeof(lots) && write(in[1], lots, sizeof(lots)) == sizeof(lots));
	close(in[0]);
	close(in[1]);
}

/* A script that asks for a program that isn't there gets one with that name from PATH */
static void try_script(void)
{
	static const char lines[] = "#! /none/spawning  say \n(this is never read)\n";
	char name[] = "it", *arguments[] = { name, NULL };
	pid_t pid;
	char text[100];
	posix_spawn_file_actions_t actions;
	int fd = open("/mem/7", O_WRONLY | O_CREAT | O_TRUNC, 0755);
	check("a script", fd >= 0 && write(fd, lines, sizeof(lines) - 1) == sizeof(lines) - 1 && close(fd) == 0);
	posix_spawn_file_actions_init(&actions);
	posix_spawn_file_actions_addopen(&actions, 1, "/mem/out.txt", O_WRONLY | O_CREAT | O_TRUNC, 0644);
	check("it runs", posix_spawn(&pid, "/mem/7", &actions, NULL, arguments, NULL) == 0 && status_of(pid) == 0);
	posix_spawn_file_actions_destroy(&actions);
	fd = open("/mem/out.txt", O_RDONLY);
	read_all(fd, text, sizeof(text));
	close(fd);
	check("what it was given", strcmp(text, "3 /mem/7 blue /\n") == 0);
	unlink("/mem/out.txt");
	unlink("/mem/7");
}

static void try_signals(void)
{
	pid_t pid;
	int status = 0;
	int fd = start_to_pipe("catch", "", &pid);
	check("it's ready", next_line(fd, "ready\n"));
	check("it hasn't ended", waitpid(pid, &status, WNOHANG) == 0);
	check("kill", kill(pid, 0) == 0 && kill(pid, SIGUSR1) == 0);
	check("it caught it", next_line(fd, "caught\n"));
	check("and ended", WEXITSTATUS(status_of(pid)) == 12);
	close(fd);
	check("nobody's called that", kill(pid, SIGUSR1) == -1 && errno == ESRCH);

	static const int ends[] = { SIGTERM, SIGKILL, SIGINT };
	for (size_t i = 0; i < sizeof(ends) / sizeof(ends[0]); i++) {
		fd = start_to_pipe("wait", "", &pid);
		next_line(fd, "ready\n");
		kill(pid, ends[i]);
		status = status_of(pid);
		check("what ended it", WIFSIGNALED(status) && WTERMSIG(status) == ends[i]);
		close(fd);
	}

	/* Once the first is gone, so is what it started: then nothing has the pipe */
	char text[20];
	fd = start_to_pipe("parent", "", &pid);
	check("a grandchild", next_line(fd, "ready\n"));
	kill(pid, SIGKILL);
	check("it ends too", read_all(fd, text, sizeof(text)) == 0);
	status_of(pid);
	close(fd);

	/* Ours */
	sigset_t set, old;
	sigemptyset(&set);
	sigaddset(&set, SIGUSR1);
	signal(SIGUSR1, on_child);
	children = 0;
	sigprocmask(SIG_BLOCK, &set, &old);
	raise(SIGUSR1);
	check("blocked", children == 0 && sigpending(&set) == 0 && sigismember(&set, SIGUSR1));
	sigprocmask(SIG_SETMASK, &old, NULL);
	check("and then not", children == 1);
	signal(SIGALRM, on_child);
	alarm(1);
	pause();
	check("alarm", children == 2 && alarm(0) == 0);
}

int main(int argc, char **argv)
{
	set_description("spawning");
	if (!auth_init_connect())
		return 97;
	vfs_files_for_libc();
	if (argc > 1)
		return be(argc, argv);
	try_starting();
	try_long();
	try_files();
	try_vfork();
	try_exec();
	try_script();
	try_waiting();
	try_signals();
	printf("%d things tried, %d wrong\n", tests, wrong);
	printf("spawning: %s\n", wrong ? "some are WRONG" : "all right");
	return wrong;
}
