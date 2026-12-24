//              ---- manyruns.c ----
// this source code (making up part of the shared library test)
// is copyright 2008 ScottNZ LTD, ALL RIGHTS RESERVED
// this code is covered by the BGL (BFOS Global License)

// Start programs lots of times: ones that work, and ones that can't. It has to be right each time. (And
// the memory has to come back: the kernel says how much is free whenever a program ends)

#include "stdio.h"
#include "sys/os.h"
#include "extra/diag.h"
#include "auth/auth.h"
#include "loader/start.h"

#define TIMES 1000

static const struct {
	const char *name;
	bool works;
} programs[] = {
	{ "/bfos/progs/nothing.bin", true },
	{ "/bfos/progs/uselibs.bin", true },
	{ "/bfos/progs/usesgone.bin", false }, // it needs a library that isn't there
	{ "/bfos/progs/libbeside.so", false }, // it isn't a program
	{ "/bfos/progs/missing.bin", false },
};
#define PROGRAMS (sizeof(programs) / sizeof(programs[0]))

int main(void){
	set_description("MANYRUNS");
	if(!auth_init_connect()){
		printf("LIBTEST: WRONG: there's no auth\n");
		return 1;
	}
	int wrong = 0;
	for(int i = 0; i < TIMES; i++){
		const bool works = programs[i % PROGRAMS].works;
		if(program_start(programs[i % PROGRAMS].name, 0) != works){
			wrong++;
			printf("LIBTEST: WRONG: %s %s\n", programs[i % PROGRAMS].name, works ? "didn't start" : "started");
		}
	}
	thread_sleep(1000); // (the last could still be running)
	printf("LIBTEST: started %d programs, and %d were wrong\n", TIMES, wrong);
	return wrong;
}
