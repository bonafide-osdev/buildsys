// SPDX-FileCopyrightText: 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

/* This is before everything else in each of git's files */
#ifndef BFOS_H
#define BFOS_H
#define _GNU_SOURCE /* (for strcasestr) */
#include <arpa/inet.h>
#include <netdb.h>
#include <signal.h>
#include <string.h>
#include <sys/socket.h>

/* Handlers run in a thread of their own, so nothing is ever interrupted by one */
#define SA_RESTART 0

/* There are no such addresses, and nothing says what a name is short for */
#define AF_INET6 10
#define AI_CANONNAME 0

/* (it only asks for the number, to print) */
enum { NI_NUMERICHOST = 1, NI_NUMERICSERV = 2 };
static inline int getnameinfo(const struct sockaddr *a, socklen_t size, char *host, socklen_t host_size, char *service, socklen_t service_size, int flags)
{
	(void)size;
	(void)service;
	(void)service_size;
	(void)flags;
	return inet_ntop(AF_INET, &((const struct sockaddr_in *)a)->sin_addr, host, host_size) ? 0 : EAI_FAIL;
}

/* There are no groups of programs, so nothing's in the background */
static inline pid_t tcgetpgrp(int fd) { (void)fd; return -1; }
static inline pid_t getpgid(pid_t pid) { return pid; }

/* Nothing can stop what's typed from being seen, so git can't ask for a password */
static inline char *getpass(const char *what) { (void)what; return NULL; }

static inline int gethostname(char *name, size_t size)
{
	strlcpy(name, "bfos", size);
	return 0;
}

/* (git says these again) */
#undef _GNU_SOURCE
#undef _XOPEN_SOURCE
#endif
