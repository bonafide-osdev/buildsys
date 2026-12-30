// SPDX-FileCopyrightText: 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

/* What BusyBox needs that BFOS's C library doesn't have. (compat/ has the headers) */
//kbuild:lib-y += bfos.o

#include "libbb.h"
#include <sys/utsname.h>

/* The console is this big, and that's all that there is to ask or tell a terminal */
int ioctl(int fd, unsigned long request, ...)
{
	struct winsize *w;
	va_list list;

	if (request != TIOCGWINSZ || !isatty(fd)) {
		errno = ENOTTY;
		return -1;
	}
	va_start(list, request);
	w = va_arg(list, struct winsize *);
	va_end(list);
	memset(w, 0, sizeof(*w));
	w->ws_row = 25;
	w->ws_col = 80;
	return 0;
}

int tcgetattr(int fd UNUSED_PARAM, struct termios *t UNUSED_PARAM)
{
	errno = ENOTTY;
	return -1;
}

int tcsetattr(int fd UNUSED_PARAM, int when UNUSED_PARAM, const struct termios *t UNUSED_PARAM)
{
	errno = ENOTTY;
	return -1;
}

int tcflush(int fd UNUSED_PARAM, int what UNUSED_PARAM)
{
	errno = ENOTTY;
	return -1;
}

int uname(struct utsname *u)
{
	memset(u, 0, sizeof(*u));
	strcpy(u->sysname, "BFOS");
	strcpy(u->nodename, "bfos");
	strcpy(u->release, "0.5");
	strcpy(u->version, "1");
	strcpy(u->machine, "i686");
	return 0;
}

int getrlimit(int what UNUSED_PARAM, struct rlimit *r)
{
	r->rlim_cur = r->rlim_max = RLIM_INFINITY;
	return 0;
}

int setrlimit(int what UNUSED_PARAM, const struct rlimit *r UNUSED_PARAM)
{
	errno = EINVAL;
	return -1;
}

/* (a signal that comes between the first two isn't noticed until the next thing happens. So it looks
 * again now and then) */
int ppoll(struct pollfd *p, nfds_t count, const struct timespec *t, const sigset_t *mask)
{
	sigset_t was;
	int n, e;
	int left = t ? t->tv_sec * 1000 + t->tv_nsec / 1000000 : INT_MAX;

	sigprocmask(SIG_SETMASK, mask, &was);
	do {
		n = poll(p, count, MIN(left, 100));
		e = errno;
		if (t)
			left -= MIN(left, 100);
	} while (n == 0 && left > 0 && !bb_got_signal);
	if (n == 0 && bb_got_signal) {
		n = -1;
		e = EINTR;
	}
	sigprocmask(SIG_SETMASK, &was, NULL);
	errno = e;
	return n;
}

int sched_getaffinity(int pid UNUSED_PARAM, size_t size UNUSED_PARAM, void *set UNUSED_PARAM)
{
	errno = ENOSYS;
	return -1;
}

/* Memory, or a copy of a file */
void *mmap(void *at UNUSED_PARAM, size_t size, int prot UNUSED_PARAM, int flags, int fd, off_t offset)
{
	char *p = NULL;

	if (!(flags & MAP_SHARED))
		p = calloc(1, size);
	if (p && !(flags & MAP_ANONYMOUS) && pread(fd, p, size, offset) < 0) {
		free(p);
		p = NULL;
	}
	return p ? p : MAP_FAILED;
}

int munmap(void *at, size_t size UNUSED_PARAM)
{
	free(at);
	return 0;
}
