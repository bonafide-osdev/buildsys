/* What process_move does. Only NPM has it: MM says so. (scripts/programs.py looks at the last line)
 *
 * On one machine, a program that's moved is taken apart and put together again, which is most of it. So here
 * that's done a lot of times to a program whose threads are doing something different each: to this one, which asks for
 * it itself, and to another one that this starts.
 *
 * "movetest to PAGES MACHINE..." moves another one that has that much memory to each of those machines (0: this one), whether it's
 * here or on one of them. "wait" waits for a minute. "movetest lose" is the same, but one of the
 * machines can be lost. Then it has to end, and we have to hear about that. "movetest long" gives it a lot of arguments, and starts it on
 * the first of them. "movetest swap MACHINE" moves one that uses exec, before that and after it, and that has started another.
 * (scripts/two-machines.py does it) */

#include <pthread.h>
#include <spawn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

#include "auth/auth.h"
#include "vfs/file.h"
#include "extra/threads.h"
#include "loader/start.h"
#include "net/cluster.h"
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
static u32 longest = 200; /* how long a short sleep can take, in 100ths of a second (as it's stopped while it's moved) */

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
		check("sleeping", after >= before + 15 && after < before + longest);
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

/* moves: how many times to move ourselves. (0: someone else does, for 5 seconds, or until this says) */
static void run_threads(int moves, void (*until)(void))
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
	if (moves == 0 && until == NULL)
		thread_sleep(5000);
	else if (moves == 0)
		until();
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

/* ---- To another machine ---- */

/* What they say to each other. Each sends every number once, in order, so nothing can be lost or come twice */
typedef struct said_s {
	u32 magic, number;
} said;

#define MAGIC 0x3057E57
#define THE_END 0xFFFFFFFF
#define CAP_EVERY 8 /* some have a cap, that the same number is to be said to */

static cap_id connection;
static volatile bool over;
static volatile bool can_lose, lost; /* a machine can be lost, and then so is the other one */

static void *count_out(void *p)
{
	const bool with_caps = (p != NULL);
	for (u32 i = 0;; i++) {
		cap_id pair[2] = { { 0 }, { 0 } };
		const bool last = over, has_cap = with_caps && !last && i % CAP_EVERY == 0;
		said m = { MAGIC, last ? THE_END : i };
		check("a pair", !has_cap || create_cap(US, pair));
		while (!ipc_reply(connection, &m, sizeof(m), &pair[1], has_cap ? 1 : 0)) {
			if (lost)
				return NULL;
			thread_sleep(10);
		}
		if (last)
			return NULL;
		if (has_cap) {
			cap_id from = pair[0];
			const bool heard = ipc_recv(&from, &m, sizeof(m), NULL, 0, true) == sizeof(m);
			check("what a cap that went says", heard ? m.number == i : can_lose);
			cap_destroy(pair[0]);
		}
		thread_sleep(i % 5 * 10);
	}
}

/* Returns how many there were */
static u32 count_in(void)
{
	said m;
	cap_id cap;
	for (u32 i = 0;; i++) {
		cap_id from = connection;
		if (ipc_recv(&from, &m, sizeof(m), &cap, 1, true) != sizeof(m)) {
			check("the connection", can_lose);
			lost = true;
			return i;
		}
		if (m.number == THE_END)
			return i;
		check("the next number", m.number == i);
		if (cap.id != 0) {
			check("saying it to a cap", ipc_reply(cap, &m, sizeof(m), NULL, 0));
			cap_destroy(cap);
		}
	}
}

/* Memory that's written, freed and allocated again all the time, as most of it's copied while we're running. What's there has to be what
 * was written last, or 0s if it's new */
#define BLOCKS 64
#define BLOCK_PAGES 4
#define WORDS (PAGE / sizeof(u32))

static void *change_memory(void *p)
{
	static u32 *block[BLOCKS], number[BLOCKS];
	(void)p;
	for (u32 i = 1; !over; i++) {
		const u32 which = i * 7 % BLOCKS;
		u32 *is = block[which];
		for (u32 page = 0; is != NULL && page < BLOCK_PAGES; page++) {
			const u32 want = (page == number[which] % BLOCK_PAGES) ? 0 : number[which] + page;
			check("memory that was written", is[page * WORDS] == want && is[page * WORDS + WORDS - 1] == want);
		}
		if (is != NULL && i % 3 == 0) {
			bunalloc((pointer)is, BLOCK_PAGES * PAGE);
			is = NULL;
		}
		if (is == NULL) {
			is = block[which] = balloc(BLOCK_PAGES * PAGE);
			check("allocating some", is != NULL);
			for (u32 page = 0; is != NULL && page < BLOCK_PAGES; page++)
				check("memory that's new", is[page * WORDS] == 0 && is[page * WORDS + WORDS - 1] == 0);
		}
		number[which] = i;
		for (u32 page = 0; is != NULL && page < BLOCK_PAGES; page++) /* (one of them is all 0 again) */
			is[page * WORDS] = is[page * WORDS + WORDS - 1] = (page == i % BLOCK_PAGES) ? 0 : i + page;
		if (i % 8 == 0)
			thread_sleep(10);
	}
	return NULL;
}

static void until_told(void)
{
	pthread_t counter, changer;
	check("a thread", pthread_create(&changer, NULL, change_memory, NULL) == 0);
	check("a thread", pthread_create(&counter, NULL, count_out, NULL) == 0);
	check("how far it got", count_in() > 0);
	over = true;
	pthread_join(counter, NULL);
	pthread_join(changer, NULL);
}

/* What the one that's moved does */
static int be_moved(size_t pages)
{
	said m;
	do
		connection.id = 0;
	while (ipc_recv(&connection, &m, sizeof(m), NULL, 0, true) != sizeof(m) || m.magic != MAGIC);
	u32 *memory = (pages > 0) ? balloc(pages * PAGE) : NULL;
	for (size_t i = 0; i < pages * (PAGE / sizeof(u32)); i++)
		memory[i] = i * 2654435761u + 1;
	check("saying that it's ready", ipc_reply(connection, &m, sizeof(m), NULL, 0));
	longest = 30000;
	run_threads(0, until_told);
	bool right = true;
	for (size_t i = 0; i < pages * (PAGE / sizeof(u32)); i++)
		right = right && memory[i] == i * 2654435761u + 1;
	check("the rest of its memory", right);
	return wrong;
}

static void *hear(void *count)
{
	*(u32 *)count = count_in();
	return NULL;
}

#define LONG_COUNT 2000
#define LONG_ONE 100 /* (how long each is) */

static bool long_right(int argc, char **argv)
{
	bool right = (argc == LONG_COUNT);
	for (int i = 3; i < argc && right; i++)
		right = strlen(argv[i]) == LONG_ONE && atoi(argv[i]) == i;
	return right;
}

static void make_long(char *arguments[LONG_COUNT])
{
	static char text[LONG_COUNT][LONG_ONE + 1];
	for (int i = 3; i < LONG_COUNT; i++) {
		sprintf(text[i], "%0*d", LONG_ONE, i);
		arguments[i] = text[i];
	}
}

/* What do we call the machine with this id, to start a program there ? */
static u32 host_of(const char *id)
{
	const u32 wanted = strtoul(id, NULL, 16);
	cap_id cluster = auth_get_service("cluster");
	cluster_answer a = { .ok = 1 };
	for (u32 i = 0; wanted != 0 && a.ok; i++) {
		cluster_ask ask = { .header = { CLUSTER_MACHINE, sizeof(ask) - sizeof(net_packet) }, .which = i };
		cap_id from = cluster;
		if (!ipc_reply(cluster, &ask, sizeof(ask), NULL, 0) || ipc_recv(&from, &a, sizeof(a), NULL, 0, true) != sizeof(a))
			break;
		if (a.ok && a.machine.id == wanted)
			return a.machine.host;
	}
	check("finding that machine", wanted == 0);
	return 0;
}

/* is_long: see make_long. Then the first machine is where it starts */
static int move_to(char *pages, bool is_long, int count, char **where)
{
	static char name[] = "movetest", what[] = "far";
	static char *arguments[LONG_COUNT] = { name, what };
	program p;
	pthread_t waiter, speaker, listener;
	cap_id pair[2];
	said m = { MAGIC, 0 };
	u32 heard = 0, got = MOVE_FAILED;
	arguments[2] = pages;
	if (is_long)
		make_long(arguments);
	if (!auth_init_connect() || !program_run_on(is_long ? host_of(where[0]) : 0, "/bfos/progs/movetest.bin", is_long ? LONG_COUNT : 3, arguments, 0, &p)
	    || !create_cap(p.process, pair)) {
		printf("movetest: couldn't start one\n");
		return 1;
	}
	connection = pair[0];
	const cap_id process = p.process; /* (program_wait destroys it) */
	check("a thread", pthread_create(&waiter, NULL, wait_for, &p) == 0);
	cap_id from = connection;
	check("telling it", ipc_reply(connection, &m, sizeof(m), NULL, 0) && ipc_recv(&from, &m, sizeof(m), NULL, 0, true) == sizeof(m));
	check("a thread", pthread_create(&speaker, NULL, count_out, &m) == 0);
	check("a thread", pthread_create(&listener, NULL, hear, &heard) == 0);
	for (int i = is_long ? 1 : 0; i < count; i++) {
		u64 before, after;
		thread_sleep(1000);
		if (strcmp(where[i], "wait") == 0) {
			printf("movetest: waiting\n");
			thread_sleep(60000);
			continue;
		}
		get_time(&before);
		got = process_move(process, strtoul(where[i], NULL, 16));
		get_time(&after);
		printf("movetest: moving it said %u, after %u ms\n", (unsigned)got, (unsigned)(after - before) * 10);
	}
	thread_sleep(3000);
	over = true;
	pthread_join(listener, NULL); /* (it says that it's ending, or it's gone) */
	pthread_join(speaker, NULL);
	pthread_join(waiter, NULL);
	if (lost) {
		check("how it ended", its_result != 0);
		if (wrong == 0)
			printf("movetest: all right without it\n");
		return wrong;
	}
	check("how much was heard", heard > 20);
	check("the other one", its_result == 0);
	if (wrong == 0)
		printf("movetest: %s\n", (got == MOVE_DONE) ? "all right there" : "all right here");
	return wrong;
}

/* ---- One that uses exec ---- */

#define SWAPS 2 /* (how many times it does) */

static char itself[] = "/bfos/progs/movetest.bin";

/* What it started stays where it was, and every one of them can use it */
#define TO_CHILD 10
#define FROM_CHILD 11
#define ITS_STATUS 5

static int repeat(void)
{
	char text[20];
	ssize_t got;
	while ((got = read(0, text, sizeof(text))) > 0 && write(1, text, got) == got) ;
	return ITS_STATUS;
}

static bool start_child(void)
{
	static char what[] = "repeat";
	char *arguments[] = { itself, what, NULL };
	int to[2], from[2];
	if (pipe(to) != 0 || pipe(from) != 0)
		return false;
	posix_spawn_file_actions_t actions;
	posix_spawn_file_actions_init(&actions);
	posix_spawn_file_actions_adddup2(&actions, to[0], 0);
	posix_spawn_file_actions_adddup2(&actions, from[1], 1);
	for (int i = 0; i < 2; i++) {
		posix_spawn_file_actions_addclose(&actions, to[i]);
		posix_spawn_file_actions_addclose(&actions, from[i]);
	}
	const bool ok = posix_spawn(NULL, itself, &actions, NULL, arguments, NULL) == 0;
	posix_spawn_file_actions_destroy(&actions);
	return dup2(to[1], TO_CHILD) == TO_CHILD && dup2(from[0], FROM_CHILD) == FROM_CHILD
		&& close(to[0]) == 0 && close(to[1]) == 0 && close(from[0]) == 0 && close(from[1]) == 0 && ok;
}

static bool ask_child(char number)
{
	char got = 0;
	return write(TO_CHILD, &number, 1) == 1 && read(FROM_CHILD, &got, 1) == 1 && got == number;
}

static bool end_child(void)
{
	char got;
	int status;
	return close(TO_CHILD) == 0 && read(FROM_CHILD, &got, 1) == 0 && wait(&status) > 0
		&& WIFEXITED(status) && WEXITSTATUS(status) == ITS_STATUS;
}

/* (each has the same pid) */
static int swap(char *count, char *pid)
{
	static char what[] = "swapping";
	char number[20], own[20];
	const u32 so_far = strtoul(count, NULL, 10);
	sprintf(number, "%u", (unsigned)so_far + 1);
	sprintf(own, "%d", (int)getpid());
	const bool ready = auth_init_connect();
	vfs_files_for_libc();
	if (so_far == 0)
		check("a child", ready && start_child());
	check("the child, before it's moved", ask_child('a' + so_far));
	thread_sleep(8000);
	check("the child, after that", ask_child('A' + so_far));
	if (so_far > 0)
		check("its pid", strcmp(pid, own) == 0);
	char *const arguments[] = { itself, what, number, own, NULL };
	if (so_far < SWAPS && ready)
		execv(itself, arguments);
	else
		check("how the child ended", end_child());
	check("exec", so_far == SWAPS);
	return wrong;
}

static int move_swapping(const char *machine)
{
	static char name[] = "movetest", what[] = "swapping", none[] = "0";
	char *arguments[] = { name, what, none, none };
	program p;
	pthread_t waiter;
	cap_id last = { 0 };
	if (!auth_init_connect() || !program_run_on(0, "/bfos/progs/movetest.bin", 4, arguments, 0, &p)) {
		printf("movetest: couldn't start one\n");
		return 1;
	}
	check("a thread", pthread_create(&waiter, NULL, wait_for, &p) == 0);
	for (int i = 0; i <= SWAPS; i++) {
		cap_id now = last;
		for (int tries = 0; tries < 400 && now.id == last.id; tries++) { /* (it has another process when it's used exec) */
			thread_sleep(50);
			now.id = __atomic_load_n(&p.process.id, __ATOMIC_ACQUIRE);
		}
		check("another process", now.id != last.id);
		last = now;
		thread_sleep(1000);
		const u32 got = process_move(now, strtoul(machine, NULL, 16));
		printf("movetest: moving it said %u\n", (unsigned)got);
		check("moving it", got == MOVE_DONE);
	}
	pthread_join(waiter, NULL);
	check("how it ended", its_result == 0);
	if (wrong == 0)
		printf("movetest: all right there\n");
	return wrong;
}

/* Files, while whatever writes them is moved: "movetest write FILE SECONDS" writes numbers for that long, and "movetest check FILE"
 * sees whether they're all there, once each */
static bool use_files(void)
{
	const bool ok = auth_init_connect();
	if (ok)
		vfs_files_for_libc();
	return ok;
}

static int write_numbers(const char *name, u32 seconds)
{
	u64 start, now;
	u32 number = 0;
	FILE *file = use_files() ? fopen(name, "w") : NULL;
	bool ok = (file != NULL);
	get_time(&start);
	do {
		for (int i = 0; ok && i < 100; i++, number++)
			ok = fwrite(&number, sizeof(number), 1, file) == 1;
		ok = ok && fflush(file) == 0;
		thread_sleep(10);
		get_time(&now);
	} while (ok && now - start < seconds * 100);
	ok = ok && fclose(file) == 0;
	return ok ? 0 : 1;
}

static int check_numbers(const char *name)
{
	u32 number, count = 0;
	FILE *file = use_files() ? fopen(name, "r") : NULL;
	while (file != NULL && fread(&number, sizeof(number), 1, file) == 1 && number == count)
		count++;
	const bool ok = (file != NULL && feof(file) && count > 0);
	printf(ok ? "movetest: %u numbers, all right\n" : "movetest: it's wrong after %u numbers\n", (unsigned)count);
	return ok ? 0 : 1;
}

int main(int argc, char **argv)
{
	if (argc == 4 && strcmp(argv[1], "write") == 0)
		return write_numbers(argv[2], strtoul(argv[3], NULL, 10));
	if (argc == 3 && strcmp(argv[1], "check") == 0)
		return check_numbers(argv[2]);
	if (argc == 4 && strcmp(argv[1], "exec") == 0) { /* (the same as "write", 12 seconds later) */
		char what[] = "write";
		char *const arguments[] = { argv[0], what, argv[2], argv[3], NULL };
		thread_sleep(12000);
		if (use_files())
			execv(itself, arguments);
		return 1;
	}
	if (argc == 2 && strcmp(argv[1], "repeat") == 0)
		return repeat();
	if (argc == 4 && strcmp(argv[1], "swapping") == 0)
		return swap(argv[2], argv[3]);
	if (argc == 3 && strcmp(argv[1], "swap") == 0)
		return move_swapping(argv[2]);
	const bool is_long = argc >= 4 && strcmp(argv[1], "long") == 0;
	can_lose = argc >= 4 && strcmp(argv[1], "lose") == 0;
	if (can_lose || is_long || (argc >= 4 && strcmp(argv[1], "to") == 0))
		return move_to(argv[2], is_long, argc - 3, &argv[3]);
	if (argc >= 3) {
		check("its arguments", argc == 3 || long_right(argc, argv));
		be_moved(strtoul(argv[2], NULL, 10));
		check("its arguments, after that", argc == 3 || long_right(argc, argv));
		return wrong;
	}
	if (argc > 1) { /* (someone else is moving us, or nobody is, to see that the threads are right) */
		run_threads(0, NULL);
		return wrong;
	}
	if (process_move(US, NOBODY) == MOVE_FAILED) {
		printf("movetest: this kernel can't move programs\n");
		return 0;
	}
	run_threads(MOVES, NULL);
	outgrow();
	move_another();
	check_all_tied();
	if (wrong == 0)
		printf("movetest: all right\n");
	return wrong;
}
