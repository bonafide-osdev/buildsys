/* What process_move does. Only NPM has it: MM says so. (scripts/programs.py looks at the last line) */

#include <stdio.h>

#include "extra/threads.h"
#include "sys/os.h"

#define US ((cap_id){ 0 })
#define NOBODY 0xFFFFFFF0 /* (no machine has this number) */
#define PAGE 4096
#define NOT_RAM 0xC0000000 /* (nor is there anything there) */
#define PORT 0x300 /* (nothing's there either) */
#define IRQ 3 /* (or uses this) */

static int wrong;
static u32 expected; /* what we've used so far */
static char space[PAGE * 2];

static void check(const char *what, bool ok)
{
	if (!ok) {
		printf("movetest: %s is wrong\n", what);
		wrong++;
	}
}

/* We've used something that belongs to this machine, so we have to stay here from now on */
static void check_tied(const char *what, bool used, u32 why)
{
	check(what, used);
	expected |= why;
	const u32 got = process_move(US, NOBODY);
	check(what, MOVE_RESULT(got) == MOVE_TIED && MOVE_WHY(got) == expected);
}

static void wait_for_irq(void *unused)
{
	(void)unused;
	wait_irq(IRQ);
}

static void check_all_tied(void)
{
	cap_id caps[2];
	char *page = &space[PAGE - (pointer)space % PAGE];
	check("asking for no machine", process_move(US, NOBODY) == MOVE_NO_MACHINE);
	/* (these don't work, so they don't matter) */
	palloc(1, PAGE);
	grab_ioports(PORT, 0);
	wait_irq(0);
	map_module(1000, page, PAGE);
	check("using nothing", process_move(US, NOBODY) == MOVE_NO_MACHINE);
	check_tied("palloc", palloc(NOT_RAM, PAGE) != NULL, MOVE_TIED_MEMORY);
	check_tied("grab_ioports", grab_ioports(PORT, 1), MOVE_TIED_PORTS);
	check("a thread", create_thread(wait_for_irq, NULL, PAGE).id != 0);
	thread_sleep(100);
	check_tied("wait_irq", true, MOVE_TIED_IRQ);
	check_tied("map_module", map_module(0, page, PAGE), MOVE_TIED_MODULE);
	check_tied("ipmm_create", ipmm_create(US, caps, PAGE), MOVE_TIED_SHARED);
	if (net_connect().id != 0) /* (or cluster has it) */
		check_tied("net_connect", true, MOVE_TIED_NET);
}

int main(void)
{
	if (process_move(US, NOBODY) == MOVE_FAILED) {
		printf("movetest: this kernel can't move programs\n");
		return 0;
	}
	check_all_tied();
	if (wrong == 0)
		printf("movetest: all right\n");
	return wrong;
}
