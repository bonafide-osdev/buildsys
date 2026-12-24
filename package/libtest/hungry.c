//              ---- hungry.c ----
// this source code (making up part of the shared library test)
// is copyright 2008 ScottNZ LTD, ALL RIGHTS RESERVED
// this code is covered by the BGL (BFOS Global License)

// Take all of the memory, and then start programs as it's given back a bit at a time. Each one has to
// start, or be refused: nothing should stop because there's none left
#include "stdio.h"
#include "sys/os.h"
#include "extra/diag.h"
#include "auth/auth.h"
#include "loader/start.h"

#define PAGE 4096
#define MAX 100000
#define PROGRAM "/bfos/progs/nothing.bin"
static char *pages[MAX];

int main(void){
	set_description("HUNGRY");
	if(!auth_init_connect() || !program_start(PROGRAM, 0)){
		printf("HUNGRY: no loader\n");
		return 1;
	}
	// (a machine that this is tried on has less than this)
	if(balloc((size_t)1 << 30) != NULL){
		printf("HUNGRY: WRONG, there isn't that much\n");
	}
	int n = 0;
	while(n < MAX && (pages[n] = balloc(PAGE)) != NULL){
		n++;
	}
	for(int i = 0; i < n; i++){
		pages[i][0] = 1; // (they were promised, so they have to be there)
	}
	printf("HUNGRY: has all %d pages\n", n);
	int started = 0, refused = 0, first = -1;
	for(int given = 0; n > 0 && started < 50; given += 4){
		if(program_start(PROGRAM, 0)){
			started++;
			if(first < 0) first = given;
		}else{
			refused++;
		}
		thread_sleep(20); // (it's ended by then)
		for(int i = 0; i < 4 && n > 0; i++){
			bunalloc((pointer)pages[--n], PAGE);
		}
	}
	while(n > 0){
		bunalloc((pointer)pages[--n], PAGE);
	}
	thread_sleep(200);
	printf("HUNGRY: %d refused, then the first started with %d pages, and %d did\n", refused, first, started);
	printf("HUNGRY: %s\n", program_start(PROGRAM, 0) ? "finished" : "WRONG, nothing starts now");
	return 0;
}
