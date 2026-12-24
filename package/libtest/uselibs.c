//              ---- uselibs.c ----
// this source code (making up part of the shared library test)
// is copyright 2008 ScottNZ LTD, ALL RIGHTS RESERVED
// this code is covered by the BGL (BFOS Global License)

#include "stdio.h"
#include "string.h"
#include "extra/diag.h"

#include "libtest.h"

static int bad = 0;

static void check(bool ok, const char *what){
	if(!ok){
		bad++;
		printf("LIBTEST: WRONG: %s\n", what);
	}
}

static int add_one(int n){
	return n + 1;
}

int main(void){
	set_description("USELIBS");
	check(inlib_number == INLIB_NUMBER, "libinlib's constructor wasn't called");
	check(beside_found == INLIB_NUMBER, "libbeside's constructor was called first");
	inlib_number = 7;
	check(inlib_get_number() == 7, "there are two of a variable");
	check(strcmp(inlib_names[1], "two") == 0, "an address in a library's data");
	check(beside_call(add_one, 5) == 11, "a library calling the program");
	check(beside_twice() == inlib_twice, "a function has two addresses");
	check(beside_zeros() == 0, "a library's data that should be 0s");
	printf("LIBTEST: %s\n", bad ? "it's WRONG" : "both libraries work");
	return bad;
}
