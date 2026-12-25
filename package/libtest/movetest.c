/* What process_move does. Only NPM has it: MM says so. (scripts/programs.py looks at the last line)
 *
 * On one machine, a program that's moved is taken apart and put together again, which is most of it. So here
 * that's done a lot of times to a program whose threads are doing something different each: to this one, which asks for
 * it itself, and to another one that this starts */

#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "auth/auth.h"
#include "extra/threads.h"
#include "loader/start.h"
#include "sys/os.h"

#define US ((cap_id){ 0 })
#define HERE 0 /* (take it apart, and put it together on this machine) */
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

/* ---- Threads that don't notice ---- */

#define MOVES 1000
#define BIG 200 /* pages */
#define MESSAGE 600

static volatile bool stop;
static volatile u32 turns[6]; /* how many times each of them has done what it does */
static cap_id echo[2], numbers[2];
static volatile u32 paused_count;

/* Something for the FPU, which only comes out right if its registers are kept */
static volatile int terms = 20000; /* (so that it's worked out each time) */

static __attribute__((noinline)) double add_up(void)
{
	double sum = 0;
	for (int i = 1, last = terms; i < last; i++)
		sum += 1.0 / i * (i % 2 ? 1 : -1);
	return sum;
}

static void *calculate(void *unused)
{
	(void)unused;
	const volatile double first = add_up(); /* (volatile: the FPU's own numbers have more digits) */
	while (!stop) {
		const volatile double next = add_up();
		check("the FPU", next == first);
		turns[0]++;
	}
	return NULL;
}

static void *nap(void *unused)
{
	(void)unused;
	while (!stop) {
		u64 before, after;
		get_time(&before);
		thread_sleep(150);
		get_time(&after);
		check("sleeping", after >= before + 15 && after < before + 200);
		turns[1]++;
	}
	return NULL;
}

/* Send back what comes, with the cap that came with it */
static void *answer(void *unused)
{
	(void)unused;
	u32 number;
	cap_id cap, from = echo[1];
	while (ipc_recv(&from, &number, sizeof(number), &cap, 1, true) == sizeof(number)) {
		number++;
		check("answering", ipc_reply(echo[1], &number, sizeof(number), &cap, 1));
	}
	return NULL;
}

static void *ask(void *unused)
{
	(void)unused;
	for (u32 i = 0; !stop; i += 2) {
		cap_id pair[2], back;
		u32 number = i;
		check("a pair", create_cap((cap_id){ 0 }, pair));
		back = pair[1];
		check("asking", ipc_send(echo[0], &number, sizeof(number), &back, 1) == sizeof(number) && number == i + 1);
		/* (the cap that came back is the other end of pair[0]) */
		check("the cap that came back", ipc_reply(back, &number, sizeof(number), NULL, 0));
		cap_id from = pair[0];
		check("what it says", ipc_recv(&from, &number, sizeof(number), NULL, 0, true) == sizeof(number) && number == i + 1);
		cap_destroy(back);
		check("it going", ipc_recv(&from, &number, sizeof(number), NULL, 0, true) == 0);
		cap_destroy(pair[0]);
		turns[2]++;
	}
	cap_destroy(echo[0]);
	return NULL;
}

/* Lots of messages, of which some are always waiting, received in parts */
static void *send_numbers(void *unused)
{
	(void)unused;
	u8 m[MESSAGE];
	for (u32 i = 0; !stop; i++) {
		memset(m, i, sizeof(m));
		while (!ipc_reply(numbers[0], m, sizeof(m), NULL, 0))
			thread_sleep(10);
		if (i % 20 == 19)
			thread_sleep(10);
		turns[3]++;
	}
	cap_destroy(numbers[0]);
	return NULL;
}

static void *receive_numbers(void *unused)
{
	(void)unused;
	u8 m[MESSAGE];
	cap_id from = numbers[1];
	for (u32 i = 0;; i++) {
		if (ipc_recv(&from, m, 100, NULL, 0, true) != 100)
			break;
		yield();
		check("the rest of a message", ipc_recv(&from, &m[100], sizeof(m), NULL, 0, true) == MESSAGE - 100);
		for (size_t j = 0; j < MESSAGE; j++)
			if (m[j] != (u8)i) {
				check("a message", false);
				break;
			}
		turns[4]++;
	}
	return NULL;
}

static void count_when_resumed(void *unused)
{
	(void)unused;
	while (!stop)
		paused_count++;
}

/* Memory that's been written to, and some that hasn't */
static u32 *fill_memory(void)
{
	u32 *memory = balloc(BIG * PAGE);
	for (size_t i = 0; memory != NULL && i < BIG * PAGE / sizeof(u32); i++)
		if (i / (PAGE / sizeof(u32)) % 3 != 1)
			memory[i] = i * 2654435761u;
	return memory;
}

static bool memory_is_right(const u32 *memory)
{
	for (size_t i = 0; i < BIG * PAGE / sizeof(u32); i++)
		if (memory[i] != (i / (PAGE / sizeof(u32)) % 3 != 1 ? i * 2654435761u : 0))
			return false;
	return true;
}

/* moves: how many times to move ourselves. (0: someone else does, for 5 seconds) */
static void run_threads(int moves)
{
	void *(*const what[])(void *) = { calculate, nap, answer, ask, send_numbers, receive_numbers };
	pthread_t threads[6];
	u32 *memory = fill_memory();
	check("memory", memory != NULL && create_cap(US, echo) && create_cap(US, numbers));
	for (int i = 0; i < 6; i++)
		check("a thread", pthread_create(&threads[i], NULL, what[i], NULL) == 0);
	const cap_id us = thread_selfid(), paused = create_thread(count_when_resumed, NULL, PAGE);
	thread_pause(paused);
	const u32 before = paused_count;
	for (int i = 0; i < moves; i++) {
		const u32 got = process_move(US, HERE);
		if (got != MOVE_DONE) {
			printf("movetest: move %d said %u\n", i, (unsigned)got);
			wrong++;
			break;
		}
		if (i % 10 == 0)
			thread_sleep(10);
	}
	if (moves == 0)
		thread_sleep(5000);
	check("which thread this is", thread_selfid().id == us.id);
	check("a paused thread", paused_count == before);
	thread_resume(paused);
	thread_sleep(100);
	check("a resumed thread", paused_count != before);
	stop = true;
	for (int i = 0; i < 6; i++)
		pthread_join(threads[i], NULL);
	check("what was in memory", memory_is_right(memory));
	bunalloc((pointer)memory, BIG * PAGE);
	printf("movetest: they did %u, %u, %u, %u and %u things\n", (unsigned)turns[0], (unsigned)turns[1], (unsigned)turns[2],
		(unsigned)turns[3], (unsigned)turns[4]);
	for (int i = 0; i < 5; i++)
		check("a thread that did nothing", turns[i] != 0);
}

/* One that there isn't room for another of stays as it is */
static void outgrow(void)
{
	const size_t step = 2000 * PAGE, most = 30; /* (a machine with a lot of memory has room for it all) */
	u32 got = MOVE_DONE;
	size_t count = 0;
	u8 *memory[30];
	while (count < most && got == MOVE_DONE) {
		memory[count] = balloc(step);
		for (size_t i = 0; i < step; i += PAGE)
			memory[count][i] = count + 1;
		count++;
		got = process_move(US, HERE);
	}
	check("one that's too big", got == MOVE_NO_MEMORY || count == most);
	printf("movetest: there was no room at %u pages\n", (unsigned)(count * step / PAGE));
	while (count-- > 0) {
		bool right = true;
		for (size_t i = 0; i < step; i += PAGE)
			right = right && memory[count][i] == count + 1;
		check("its memory", right);
		bunalloc((pointer)memory[count], step);
	}
	check("one that's smaller again", process_move(US, HERE) == MOVE_DONE);
}

/* ---- Moving another program ---- */

static volatile bool ended;
static int its_result;

static void *wait_for(void *p)
{
	its_result = program_wait(p);
	ended = true;
	return NULL;
}

static void move_another(void)
{
	static char name[] = "movetest", what[] = "moved";
	char *arguments[] = { name, what };
	program p;
	pthread_t waiter;
	int times = 0;
	if (!auth_init_connect() || !program_run("/bfos/progs/movetest.bin", 2, arguments, 0, &p)) {
		check("starting another", false);
		return;
	}
	const cap_id process = p.process; /* (program_wait destroys it) */
	check("a thread", pthread_create(&waiter, NULL, wait_for, &p) == 0);
	while (!ended) {
		if (process_move(process, HERE) == MOVE_DONE)
			times++;
		thread_sleep(10);
	}
	pthread_join(waiter, NULL);
	printf("movetest: another one was moved %d times\n", times);
	check("the one that was moved", times > 20 && its_result == 0);
	check("moving one that's gone", process_move(process, HERE) == MOVE_FAILED);
}

int main(int argc, char **argv)
{
	(void)argv;
	if (argc > 1) { /* (someone else is moving us, or nobody is, to see that the threads are right) */
		run_threads(0);
		return wrong;
	}
	if (process_move(US, NOBODY) == MOVE_FAILED) {
		printf("movetest: this kernel can't move programs\n");
		return 0;
	}
	run_threads(MOVES);
	outgrow();
	move_another();
	check_all_tied();
	if (wrong == 0)
		printf("movetest: all right\n");
	return wrong;
}
