//              ---- libbeside.c ----
// this source code (making up part of the shared library test)
// is copyright 2008 ScottNZ LTD, ALL RIGHTS RESERVED
// this code is covered by the BGL (BFOS Global License)

#include "libtest.h"

int beside_found = 0;
static char zeros[20000]; // (more than a page)

static void __attribute__((constructor)) start(void){
	beside_found = inlib_number; // (so libinlib's has to be first)
}

int beside_call(int (*function)(int), int n){
	return function(inlib_twice(n));
}

int (*beside_twice(void))(int){
	return inlib_twice;
}

int beside_zeros(void){
	int bad = 0;
	for(unsigned i = 0; i < sizeof(zeros); i++){
		bad += (zeros[i] != 0);
		zeros[i] = 1; // (nobody else should get this)
	}
	return bad;
}
