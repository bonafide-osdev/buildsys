//              ---- libinlib.c ----
// this source code (making up part of the shared library test)
// is copyright 2008 ScottNZ LTD, ALL RIGHTS RESERVED
// this code is covered by the BGL (BFOS Global License)

#include "stdio.h"

#include "libtest.h"

int inlib_number = 1;
const char *const inlib_names[2] = { "one", "two" };

static void __attribute__((constructor)) start(void){
	inlib_number = INLIB_NUMBER;
}

static void __attribute__((destructor)) stop(void){
	printf("LIBTEST: libinlib is finished with\n");
}

int inlib_get_number(void){
	return inlib_number;
}

int inlib_twice(int n){
	return n * 2;
}
