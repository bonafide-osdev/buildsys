// SPDX-FileCopyrightText: 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

/* This is before everything else in each of BusyBox's files */
#if !defined(BFOS_H) && !defined(__ASSEMBLER__) /* (a few are in assembly) */
#define BFOS_H
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/resource.h>
#include <sys/socket.h>

/* (newlib has these, with other parameters) */
#define itoa bb_itoa
#define utoa bb_utoa
#define getline __getline

/* There are no such sockets here, but BusyBox has the names in a list */
#define SOCK_RAW 3
#define SOCK_RDM 4
#define SOCK_SEQPACKET 5
#define AF_INET6 10
#define h_errno 0
#define hstrerror(E) "unknown host"
/* (nothing that uses the network is built, but what it would share is) */
#define AI_CANONNAME 0
enum { NI_NUMERICHOST = 1, NI_NUMERICSERV = 2, NI_NAMEREQD = 4 };
#define getnameinfo(...) (-1)

/* Handlers run in a thread of their own, so nothing is ever interrupted by one */
#define SA_RESTART 0
#define sigisemptyset(S) (*(S) == 0)

typedef unsigned long rlim_t;
struct rlimit { rlim_t rlim_cur, rlim_max; };
#define RLIM_INFINITY (~0UL)
enum { RLIMIT_CPU, RLIMIT_FSIZE, RLIMIT_DATA, RLIMIT_STACK, RLIMIT_CORE, RLIMIT_NOFILE };
int getrlimit(int what, struct rlimit *r);
int setrlimit(int what, const struct rlimit *r);
int ppoll(struct pollfd *p, nfds_t count, const struct timespec *t, const sigset_t *mask);
int sched_getaffinity(int pid, size_t size, void *set);
#endif
