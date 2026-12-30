// SPDX-FileCopyrightText: 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

/* A program that a user starts can't use the hardware, or read what the boot loader loaded: only what loader allows
 * can (see its split_name). This tries all of it, and starts itself for what a program's ended for.
 * (scripts/programs.py looks at the last line) */

#include <signal.h>
#include <spawn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

#include "auth/auth.h"
#include "console/console.h"
#include "devmgr/devmgr.h"
#include "extra/io.h"
#include "net/net.h"
#include "sys/os.h"

#define PAGE 4096
#define SCREEN 0xB8000
#define NOT_RAM 0xC0000000 /* (nor is there anything there) */
#define PORT 0x80 /* (it's safe to write to, if it works) */

static int wrong;
static char space[PAGE * 2];

static void check(const char *what, bool ok)
{
	if (!ok) {
		printf("rights: %s is wrong\n", what);
		wrong++;
	}
}

/* Each of these should end us */
static int do_it(const char *what)
{
	if (strcmp(what, "in") == 0)
		inportb(PORT);
	else if (strcmp(what, "out") == 0)
		outportb(PORT, 0);
	else if (strcmp(what, "beside") == 0) /* (0xE9 is for printing, but this is 0xEA too) */
		outportw(0xE9, 0x2020);
	else if (strcmp(what, "cli") == 0)
		__asm__ volatile("cli");
	else if (strcmp(what, "hlt") == 0)
		__asm__ volatile("hlt");
	return 0;
}

/* Can flags be changed to have the ports ? (Trying to isn't an error: the processor ignores it) */
static bool flags_stay(void)
{
	pointer flags;
#ifdef __x86_64__
	__asm__ volatile("pushfq; orq $0x3000, (%%rsp); popfq; pushfq; pop %0" : "=r"(flags) : : "cc", "memory");
#else
	__asm__ volatile("pushfl; orl $0x3000, (%%esp); popfl; pushfl; pop %0" : "=r"(flags) : : "cc", "memory");
#endif
	return (flags & 0x3000) == 0;
}

static void check_ends(const char *what)
{
	char self[] = "/bfos/progs/rights.bin", arg[8];
	char *argv[] = { self, arg, NULL };
	pid_t pid;
	int status = 0;
	strcpy(arg, what);
	const bool ok = posix_spawn(&pid, self, NULL, NULL, argv, environ) == 0 && waitpid(pid, &status, 0) == pid;
	check(what, ok && WIFSIGNALED(status) && WTERMSIG(status) == SIGSEGV);
}

static void check_calls(void)
{
	char *page = &space[PAGE - (pointer)space % PAGE], name[24];
	size_t size;
	struct irq_msg message;
	check("palloc of the screen", palloc(SCREEN, PAGE) == NULL);
	check("palloc of nothing", palloc(NOT_RAM, PAGE) == NULL);
	check("wait_irq", !wait_irq(3));
	check("irq_message", !irq_message(MESSAGE_IRQ, &message));
	check("get_module_name", !get_module_name(0, name, sizeof(name), &size));
	check("map_module", !map_module(0, page, PAGE));
	check("net_connect", net_connect().id == 0);
}

/* Nor can it be given to something else */
static void check_allow(void)
{
	char host[] = "localhost";
	const cap_id process = create_process(true, host, sizeof(host));
	check("create_process", process.id != 0);
	check("allowing nothing", process_allow(process, 0));
	for (u32 right = 1; right != 0; right <<= 1)
		check("process_allow", !process_allow(process, right));
	check("process_allow of all of them", !process_allow(process, RIGHT_HARDWARE | RIGHT_MODULES | RIGHT_MACHINES));
	check("process_allow for something else", !process_allow(thread_selfid(), 0));
	cap_destroy(process);
}

/* Ask to wait for a driver. devmgr says no straight away, instead of when there's one */
static bool cant_wait_for(const char *classname)
{
	devmgr_find_class answer;
	cap_id driver = { 0 };
	size_t got = 0;
	if (!devmgr_want_class(classname))
		return false;
	for (int i = 0; got == 0 && i < 40; i++) {
		cap_id from = devmgr_get_cap();
		thread_sleep(50);
		got = ipc_recv(&from, &answer, sizeof(answer), &driver, 1, false);
	}
	return got == sizeof(answer) && answer.header.type == DEVMGR_ENGINE_FIND_CLASS && driver.id == 0;
}

/* Someone who can restart drivers can have devmgr, but not the drivers */
static void check_devmgr(void)
{
	static const char *const classes[] = { "STORAGE", "FS", "VIDEO", "TEXT", "Networking" };
	const bool there = devmgr_init(auth_get_service("devmgr"));
	check("devmgr", there);
	for (size_t i = 0; there && i < sizeof(classes) / sizeof(*classes); i++)
		check(classes[i], cant_wait_for(classes[i]));
}

/* Does this service believe that we're a driver ? (It would answer) */
static bool believed(const char *service, void *packet, size_t size)
{
	char answer[128] __attribute__((aligned(4)));
	const cap_id cap = auth_get_service(service);
	if (cap.id == 0 || cap.id == CAP_ALL)
		return false; /* (it wasn't started) */
	if (!ipc_reply(cap, packet, size, NULL, 0))
		return true; /* (it has to be asked) */
	size_t got = 0;
	for (int i = 0; got == 0 && i < 10; i++) {
		cap_id from = cap;
		thread_sleep(50);
		got = ipc_recv(&from, answer, sizeof(answer), NULL, 0, false);
	}
	cap_destroy(cap);
	return got != 0;
}

static void check_posing(void)
{
	net_ident card = { .header = { NET_IDENT_DEVICE, sizeof(card) - sizeof(net_packet) }, .mac = { 2, 0, 0, 0, 0, 1 } };
	console_ident screen = { .header = { CONSOLE_IDENT_OUTPUT, sizeof(screen) - sizeof(console_packet) } };
	check("posing as a network card", !believed("net", &card, sizeof(card)));
	check("posing as a screen", !believed("console", &screen, sizeof(screen)));
	screen.header.type = CONSOLE_IDENT_INPUT;
	check("posing as a keyboard", !believed("console", &screen, sizeof(screen)));
}

int main(int argc, char *argv[])
{
	static const char *const ends[] = { "in", "out", "beside", "cli", "hlt" };
	set_description("rights");
	if (argc == 2)
		return do_it(argv[1]);
	if (!auth_init_connect())
		return 97;
	check_calls();
	check_allow();
	check_devmgr();
	check_posing();
	check("changing flags", flags_stay());
	for (size_t i = 0; i < sizeof(ends) / sizeof(*ends); i++)
		check_ends(ends[i]);
	if (wrong)
		printf("rights: %d WRONG\n", wrong);
	else
		printf("rights: all right\n");
	return wrong != 0;
}
