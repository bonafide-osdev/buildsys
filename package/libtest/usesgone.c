//              ---- usesgone.c ----
// this source code (making up part of the shared library test)
// is copyright 2008 ScottNZ LTD, ALL RIGHTS RESERVED
// this code is covered by the BGL (BFOS Global License)

#include "stdio.h"

int gone(void);

int main(void){
	printf("LIBTEST: WRONG: it started without a library\n");
	return gone();
}
