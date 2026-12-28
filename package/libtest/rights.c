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
#include "extra/io.h"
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
	check("changing flags", flags_stay());
	for (size_t i = 0; i < sizeof(ends) / sizeof(*ends); i++)
		check_ends(ends[i]);
	if (wrong)
		printf("rights: %d WRONG\n", wrong);
	else
		printf("rights: all right\n");
	return wrong != 0;
}
